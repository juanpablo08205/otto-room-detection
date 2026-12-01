"""EXPERIMENTO: ¿el campo magnético delata los cruces de puerta con el teléfono en el bolsillo?

Hipótesis: marcos metálicos, estructura y instalaciones deforman el campo cerca de las
puertas. Usamos |B| (invariante a la orientación del teléfono), le restamos el "fondo"
con una mediana móvil y buscamos picos de anomalía. Los picos son CANDIDATOS a cruce
de puerta, que se comparan con los cambios reales de sala.

⚠️ Hipótesis no verificada: depende mucho del edificio (en casas de concreto/madera la
señal puede ser débil; vitrinas y elevadores generan picos que no son puertas).
"""
from __future__ import annotations

import numpy as np
from scipy.signal import find_peaks


def door_candidates(t: np.ndarray, mag: np.ndarray, cfg: dict, only_when=None):
    """Devuelve (tiempos_candidatos, anomalía[t]). `only_when(t)->bool` permite limitar
    la búsqueda a ciertos tramos (p. ej. solo cuando el usuario camina)."""
    c = cfg["magnetic"]
    if len(t) < 10:
        return np.array([]), np.zeros_like(mag)
    fs = 1.0 / np.median(np.diff(t))
    w = max(3, int(c["detrend_window_s"] * fs) | 1)
    # mediana móvil por bloques (rápida y suficiente)
    pad = w // 2
    padded = np.pad(mag, pad, mode="edge")
    from numpy.lib.stride_tricks import sliding_window_view
    bg = np.median(sliding_window_view(padded, w), axis=1)
    anom = np.abs(mag - bg)
    # suavizar 0.5 s
    s = max(1, int(0.5 * fs))
    anom_s = np.convolve(anom, np.ones(s) / s, mode="same")
    mad = np.median(np.abs(anom_s - np.median(anom_s))) + 1e-9
    peaks, _ = find_peaks(anom_s, height=np.median(anom_s) + c["peak_k_mad"] * mad,
                          distance=max(1, int(c["min_gap_s"] * fs)))
    times = t[peaks]
    if only_when is not None:
        times = np.array([x for x in times if only_when(x)])
    return times, anom_s
