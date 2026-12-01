"""Extrae fotogramas del video a `fps` cuadros por segundo.

Uso:  python scripts/extract_frames.py data/recorrido1 [--video video.mov] [--fps 2]
Salida: data/recorrido1/frames/000000.jpg ... + frames.csv (t,file)
"""
import argparse
import sys
from pathlib import Path

import cv2
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roomdetect.io import load_config  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("walk")
    ap.add_argument("--video", default=None, help="por defecto el primer .mov/.mp4 de la carpeta")
    ap.add_argument("--fps", type=float, default=None)
    ap.add_argument("--width", type=int, default=640, help="ancho de salida (reduce tamaño)")
    ap.add_argument("--config", default="config.yaml")
    a = ap.parse_args()

    walk = Path(a.walk)
    fps = a.fps or load_config(a.config)["fps"]
    video = Path(a.video) if a.video else next(
        (p for p in sorted(walk.iterdir()) if p.suffix.lower() in (".mov", ".mp4", ".m4v")), None)
    if video is None:
        sys.exit(f"No encontré video en {walk}")

    out = walk / "frames"
    out.mkdir(exist_ok=True)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        sys.exit(f"OpenCV no pudo abrir {video}. Si es HEVC, conviértelo: "
                 f"ffmpeg -i {video.name} -c:v libx264 video.mp4")
    rows, next_t, i = [], 0.0, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
        if t + 1e-6 >= next_t:
            h, w = frame.shape[:2]
            if w > a.width:
                frame = cv2.resize(frame, (a.width, int(h * a.width / w)), interpolation=cv2.INTER_AREA)
            name = f"{i:06d}.jpg"
            cv2.imwrite(str(out / name), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            rows.append({"t": round(t, 3), "file": name})
            i += 1
            next_t += 1.0 / fps
    cap.release()
    pd.DataFrame(rows).to_csv(out / "frames.csv", index=False)
    print(f"{len(rows)} fotogramas -> {out}")


if __name__ == "__main__":
    main()
