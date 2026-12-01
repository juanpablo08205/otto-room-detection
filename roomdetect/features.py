"""Extracción de características por fotograma.

Backends:
- "vision": framework Vision de Apple vía pyobjc (solo macOS). Usa las MISMAS APIs
  que usaría la app en iOS: VNGenerateImageFeaturePrintRequest (embedding de escena)
  y VNRecognizeTextRequest (OCR, en el dispositivo).
  ⚠️ Escrito contra la documentación de pyobjc/Vision pero no probado en este entorno:
  verifícalo en tu Mac con `python scripts/extract_features.py --selftest`.
- "hist": respaldo multiplataforma sin dependencias pesadas (histograma HSV + miniatura).
  Es MUCHO más débil que Vision; sirve para probar el pipeline, no para sacar conclusiones.
"""
from __future__ import annotations

import platform
from pathlib import Path

import cv2
import numpy as np


# ---------------------------------------------------------------- backend "hist"
def hist_embedding(img_bgr: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    h = cv2.calcHist([hsv], [0, 1, 2], None, [8, 8, 4], [0, 180, 0, 256, 0, 256]).flatten()
    h = h / max(h.sum(), 1e-9)
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    thumb = cv2.resize(gray, (16, 12), interpolation=cv2.INTER_AREA).astype(np.float32).flatten()
    thumb = (thumb - thumb.mean()) / (thumb.std() + 1e-6)
    v = np.concatenate([np.sqrt(h) * 4.0, thumb / np.sqrt(len(thumb))])
    return (v / (np.linalg.norm(v) + 1e-9)).astype(np.float32)


# ---------------------------------------------------------------- backend "vision"
class VisionBackend:
    def __init__(self, ocr_languages=("es-ES", "en-US", "fr-FR", "de-DE")):
        import Vision  # noqa: F401  (pyobjc-framework-Vision)
        from Foundation import NSURL  # noqa: F401
        self.Vision = Vision
        self.NSURL = NSURL
        self.langs = list(ocr_languages)

    def run(self, path: Path, do_ocr: bool = True) -> tuple[np.ndarray, list[dict]]:
        V = self.Vision
        url = self.NSURL.fileURLWithPath_(str(path))
        handler = V.VNImageRequestHandler.alloc().initWithURL_options_(url, {})
        fp_req = V.VNGenerateImageFeaturePrintRequest.alloc().init()
        reqs = [fp_req]
        ocr_req = None
        if do_ocr:
            ocr_req = V.VNRecognizeTextRequest.alloc().init()
            ocr_req.setRecognitionLevel_(V.VNRequestTextRecognitionLevelAccurate)
            ocr_req.setRecognitionLanguages_(self.langs)
            ocr_req.setUsesLanguageCorrection_(True)
            reqs.append(ocr_req)
        ok, err = handler.performRequests_error_(reqs, None)
        if not ok:
            raise RuntimeError(f"Vision falló en {path}: {err}")

        obs = fp_req.results()[0]
        dtype = np.float32 if obs.elementType() == V.VNElementTypeFloat else np.float64
        vec = np.frombuffer(bytes(obs.data()), dtype=dtype).astype(np.float32)

        texts: list[dict] = []
        if ocr_req is not None:
            for o in ocr_req.results() or []:
                cands = o.topCandidates_(1)
                if not cands:
                    continue
                c = cands[0]
                texts.append({
                    "text": str(c.string()),
                    "conf": float(c.confidence()),
                    "h": float(o.boundingBox().size.height),  # alto relativo (0-1): letrero cercano = más grande
                })
        return vec, texts


def get_backend(name: str):
    if name == "auto":
        name = "vision" if platform.system() == "Darwin" else "hist"
    if name == "vision":
        return "vision", VisionBackend()
    if name == "hist":
        return "hist", None
    raise ValueError(f"backend desconocido: {name}")


def extract(frame_paths: list[Path], backend: str = "auto", do_ocr: bool = True, progress=True):
    """Devuelve (emb [N,D], ocr: list[list[dict]], nombre_backend)."""
    name, vb = get_backend(backend)
    embs, ocr = [], []
    for i, p in enumerate(frame_paths):
        if name == "vision":
            v, texts = vb.run(p, do_ocr)
        else:
            img = cv2.imread(str(p))
            if img is None:
                raise FileNotFoundError(p)
            v, texts = hist_embedding(img), []
        embs.append(v)
        ocr.append(texts)
        if progress and (i % 50 == 0 or i == len(frame_paths) - 1):
            print(f"  [{name}] {i + 1}/{len(frame_paths)}")
    return np.vstack(embs), ocr, name
