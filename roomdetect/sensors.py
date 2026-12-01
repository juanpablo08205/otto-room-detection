"""Lectura de sensores del iPhone y señales derivadas (movimiento, altitud, campo magnético).

Formato esperado: CSVs como los que exporta la app "Sensor Logger" (⚠️ verifica los
nombres exactos de archivos/columnas en tu exportación y ajústalos en SENSOR_FILES):
  Accelerometer.csv  -> seconds_elapsed, x, y, z     (m/s^2)
  Barometer.csv      -> seconds_elapsed, pressure [, relativeAltitude]
  Magnetometer.csv   -> seconds_elapsed, x, y, z     (µT)
Si no existe `seconds_elapsed` se usa `time` (nanosegundos epoch) relativo al primer dato.

Todas las series se llevan al reloj del VIDEO: t_video = t_sensor - offset.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SENSOR_FILES = {
    "acc": ["Accelerometer.csv", "TotalAcceleration.csv", "accelerometer.csv"],
    "baro": ["Barometer.csv", "barometer.csv"],
    "mag": ["Magnetometer.csv", "MagnetometerUncalibrated.csv", "magnetometer.csv"],
}


def _read_one(folder: Path, names: list[str]) -> pd.DataFrame | None:
    for n in names:
        p = folder / n
        if p.exists():
            df = pd.read_csv(p)
            if "seconds_elapsed" in df.columns:
                df["t"] = df["seconds_elapsed"].astype(float)
            elif "time" in df.columns:
                df["t"] = (df["time"] - df["time"].iloc[0]) / 1e9
            else:
                raise ValueError(f"{p}: no encuentro columna de tiempo (seconds_elapsed / time)")
            return df.sort_values("t").reset_index(drop=True)
    return None


def load_sensors(walk: Path) -> dict[str, pd.DataFrame]:
    folder = Path(walk) / "sensors"
    out = {}
    if not folder.exists():
        return out
    for key, names in SENSOR_FILES.items():
        df = _read_one(folder, names)
        if df is not None:
            out[key] = df
    return out


def detect_shake(acc: pd.DataFrame, search_s: float = 30.0) -> float:
    """Instante (reloj del sensor) de la sacudida inicial: el pico de |a| en los primeros segundos."""
    a = acc[acc["t"] <= acc["t"].iloc[0] + search_s]
    mag = np.sqrt(a["x"] ** 2 + a["y"] ** 2 + a["z"] ** 2).to_numpy()
    dev = np.abs(mag - np.median(mag))
    fs = 1.0 / np.median(np.diff(a["t"].to_numpy()))
    w = max(1, int(0.5 * fs))
    energy = np.convolve(dev, np.ones(w) / w, mode="same")  # centro de la ráfaga, no un pico aislado
    return float(a["t"].iloc[int(np.argmax(energy))])


def sensor_offset(sensors: dict, meta: dict) -> float:
    """offset tal que t_video = t_sensor - offset.
    meta.yaml puede traer `sensor_offset_s` directo, o `video_shake_t` (segundo del video en
    que sacudiste el teléfono) para calcularlo detectando la sacudida en el acelerómetro."""
    if "sensor_offset_s" in meta:
        return float(meta["sensor_offset_s"])
    if "video_shake_t" in meta and "acc" in sensors:
        return detect_shake(sensors["acc"]) - float(meta["video_shake_t"])
    return 0.0


def _interp(df: pd.DataFrame, col: str, t_grid: np.ndarray, offset: float) -> np.ndarray:
    return np.interp(t_grid, df["t"].to_numpy() - offset, df[col].to_numpy(), left=np.nan, right=np.nan)


def motion_on_grid(acc: pd.DataFrame, t_grid: np.ndarray, offset: float, window_s: float, thr: float):
    """Caminar produce oscilación de |a|. Medimos su desviación estándar en una ventana
    centrada en cada t. Es invariante a la orientación del teléfono (mano o bolsillo)."""
    t = acc["t"].to_numpy() - offset
    mag = np.sqrt(acc["x"] ** 2 + acc["y"] ** 2 + acc["z"] ** 2).to_numpy()
    std = np.full(len(t_grid), np.nan)
    lo = np.searchsorted(t, t_grid - window_s / 2)
    hi = np.searchsorted(t, t_grid + window_s / 2)
    for i, (a, b) in enumerate(zip(lo, hi)):
        if b - a >= 5:
            std[i] = mag[a:b].std()
    moving = np.nan_to_num(std, nan=0.0) > thr
    return moving, std


def altitude_on_grid(baro: pd.DataFrame, t_grid: np.ndarray, offset: float) -> np.ndarray:
    """Altitud relativa en metros. Si no viene relativeAltitude, se deriva de la presión:
    Δh ≈ -8434 m · ln(p/p0)  (independiente de si la presión está en hPa o kPa)."""
    if "relativeAltitude" in baro.columns:
        return _interp(baro, "relativeAltitude", t_grid, offset)
    p = baro["pressure"].to_numpy()
    df = baro.assign(alt=-8434.0 * np.log(p / p[0]))
    return _interp(df, "alt", t_grid, offset)


def magnetic_magnitude(mag: pd.DataFrame, offset: float) -> tuple[np.ndarray, np.ndarray]:
    """|B| en el reloj del video, a la frecuencia original del sensor (invariante a orientación)."""
    t = mag["t"].to_numpy() - offset
    m = np.sqrt(mag["x"] ** 2 + mag["y"] ** 2 + mag["z"] ** 2).to_numpy()
    return t, m
