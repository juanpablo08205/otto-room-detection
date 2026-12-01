"""Calcula embeddings de escena + OCR para cada fotograma.

Uso:
  python scripts/extract_features.py data/recorrido1 [--backend auto|vision|hist] [--no-ocr]
  python scripts/extract_features.py --selftest     # verifica que Vision funciona en tu Mac

En macOS, `auto` usa el framework Vision de Apple (mismas APIs que en iOS).
Requiere: pip install pyobjc-framework-Vision
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roomdetect.features import extract  # noqa: E402
from roomdetect.io import save_features, save_ocr  # noqa: E402


def selftest():
    import tempfile

    import cv2
    img = np.full((480, 640, 3), 235, np.uint8)
    cv2.putText(img, "SALA 12", (120, 260), cv2.FONT_HERSHEY_SIMPLEX, 3, (20, 20, 20), 8)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "test.jpg"
        cv2.imwrite(str(p), img)
        emb, ocr, name = extract([p, p], backend="auto", progress=False)
    print(f"backend={name}  dim={emb.shape[1]}  cos(self)={float(emb[0] @ emb[1] / (np.linalg.norm(emb[0]) * np.linalg.norm(emb[1]))):.3f}")
    print(f"OCR: {ocr[0]}")
    if name == "vision" and not any("12" in x["text"] for x in ocr[0]):
        print("⚠️ Vision corrió pero el OCR no leyó 'SALA 12': revisa idiomas/nivel de reconocimiento.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("walk", nargs="?")
    ap.add_argument("--backend", default="auto")
    ap.add_argument("--no-ocr", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dark-threshold", type=float, default=18.0, help="brillo medio (0-255) bajo el cual el frame cuenta como sin cámara")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.walk:
        ap.error("falta la carpeta del recorrido")

    walk = Path(a.walk)
    frames = pd.read_csv(walk / "frames" / "frames.csv")
    paths = [walk / "frames" / f for f in frames["file"]]
    emb, ocr, name = extract(paths, backend=a.backend, do_ocr=not a.no_ocr)
    # frames casi negros (teléfono en el bolsillo / tapado) = sin cámara
    import cv2
    bright = np.array([cv2.imread(str(p), cv2.IMREAD_GRAYSCALE).mean() for p in paths])
    cam_valid = bright >= a.dark_threshold
    save_features(walk, frames["t"].to_numpy(float), emb, cam_valid=cam_valid)
    print(f"frames oscuros (sin cámara): {(~cam_valid).sum()}")
    save_ocr(walk, ocr)
    n_txt = sum(1 for x in ocr if x)
    print(f"backend={name}  {emb.shape[0]} frames  dim={emb.shape[1]}  frames con texto={n_txt}")


if __name__ == "__main__":
    main()
