"""Lectura/escritura de los archivos de un recorrido (walk).

Estructura de una carpeta de recorrido:

    data/<walk>/
      video.mov            # video grabado con el iPhone (opcional si ya hay features)
      sensors/             # CSVs exportados por la app de sensores (Accelerometer.csv, ...)
      labels.csv           # verdad de referencia: t_start,room  (segundos del video)
      meta.yaml            # sincronización y notas (ver docs/protocolo_grabacion.md)
      frames/frames.csv    # generado por extract_frames.py
      features.npz         # generado por extract_features.py (t, emb, cam_valid)
      ocr.jsonl            # generado por extract_features.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


def load_config(path: str | Path = "config.yaml") -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_meta(walk: Path) -> dict:
    p = Path(walk) / "meta.yaml"
    if not p.exists():
        return {}
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def save_features(walk: Path, t: np.ndarray, emb: np.ndarray, cam_valid: np.ndarray | None = None) -> None:
    if cam_valid is None:
        cam_valid = np.ones(len(t), dtype=bool)
    np.savez_compressed(Path(walk) / "features.npz", t=t, emb=emb.astype(np.float32), cam_valid=cam_valid)


def load_features(walk: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    d = np.load(Path(walk) / "features.npz")
    t, emb = d["t"].astype(float), d["emb"].astype(np.float32)
    cam_valid = d["cam_valid"].astype(bool) if "cam_valid" in d else np.ones(len(t), dtype=bool)
    # L2-normalizar para que el producto punto sea similitud coseno
    norms = np.linalg.norm(emb, axis=1, keepdims=True)
    emb = emb / np.clip(norms, 1e-9, None)
    return t, emb, cam_valid


def save_ocr(walk: Path, per_frame: list[list[dict]]) -> None:
    with open(Path(walk) / "ocr.jsonl", "w", encoding="utf-8") as f:
        for texts in per_frame:
            f.write(json.dumps(texts, ensure_ascii=False) + "\n")


def load_ocr(walk: Path, n: int) -> list[list[dict]]:
    p = Path(walk) / "ocr.jsonl"
    if not p.exists():
        return [[] for _ in range(n)]
    with open(p, "r", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    if len(rows) != n:
        raise ValueError(f"ocr.jsonl tiene {len(rows)} filas pero features.npz tiene {n}")
    return rows


def load_labels(walk: Path) -> pd.DataFrame | None:
    """labels.csv: columnas t_start,room. Cada fila marca el inicio de un tramo en esa sala."""
    p = Path(walk) / "labels.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p)
    df = df.sort_values("t_start").reset_index(drop=True)
    df["room"] = df["room"].astype(str)
    return df


def labels_at(labels: pd.DataFrame, t: np.ndarray) -> np.ndarray:
    """Sala real para cada instante t."""
    idx = np.searchsorted(labels["t_start"].to_numpy(), t, side="right") - 1
    idx = np.clip(idx, 0, len(labels) - 1)
    out = labels["room"].to_numpy()[idx].astype(object)
    out[t < labels["t_start"].iloc[0]] = None
    return out


def parse_intervals(spec: str | list | None) -> list[tuple[float, float]]:
    """'30-60,90-110' o [[30,60],[90,110]] -> [(30,60),(90,110)]"""
    if not spec:
        return []
    if isinstance(spec, str):
        out = []
        for part in spec.split(","):
            a, b = part.split("-")
            out.append((float(a), float(b)))
        return out
    return [(float(a), float(b)) for a, b in spec]
