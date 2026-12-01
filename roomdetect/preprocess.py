"""Pre-procesamiento CAUSAL de embeddings (solo usa frames pasados, como en el teléfono).

- smooth_frames: promedio de los últimos k frames con cámara (reduce desenfoque al caminar).
  Diagnóstico en recorrido1 (casa): AUC misma/distinta 0.63 -> 0.67 con k=3.
- center: restar la media de los frames anteriores. Diagnóstico en recorrido1: EMPEORA
  (AUC 0.63 -> 0.60), por eso está desactivado. Se deja para probarlo en otros edificios.
"""
from __future__ import annotations

import numpy as np


def _nrm(x):
    return x / np.clip(np.linalg.norm(x, axis=1, keepdims=True), 1e-9, None)


def preprocess(emb: np.ndarray, cam_valid: np.ndarray, cfg: dict) -> np.ndarray:
    c = cfg.get("features", {}) or {}
    E = emb.astype(np.float64).copy()
    idx = np.where(cam_valid)[0]
    if c.get("center", False) and len(idx):
        X = E[idx]
        cs = np.cumsum(X, axis=0) / np.arange(1, len(X) + 1)[:, None]
        prev = np.vstack([cs[:1], cs[:-1]])
        E[idx] = _nrm(X - prev)
    k = int(c.get("smooth_frames", 1))
    if k > 1 and len(idx):
        X = E[idx]
        out = np.empty_like(X)
        for j in range(len(X)):
            out[j] = X[max(0, j - k + 1): j + 1].mean(0)
        E[idx] = _nrm(out)
    return E.astype(np.float32)
