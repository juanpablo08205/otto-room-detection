"""Video de demostración: reproduce el recorrido con la sala estimada vs la real.

Uso: python scripts/make_demo_video.py data/recorrido1 [--variant segmentador] [--speed 4]
Salida: results/<recorrido>/demo_<variante>.mp4

Si hay fotogramas (frames/) se muestran; en el recorrido sintético se muestra un panel vacío.
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roomdetect.io import labels_at, load_features, load_labels  # noqa: E402

W, H_IMG, H_BAR = 960, 540, 170
PALETTE = [(31, 119, 180), (255, 127, 14), (44, 160, 44), (214, 39, 40), (148, 103, 189),
           (140, 86, 75), (227, 119, 194), (127, 127, 127), (188, 189, 34), (23, 190, 207)]


def color(i):
    r, g, b = PALETTE[i % len(PALETTE)]
    return (b, g, r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("walk")
    ap.add_argument("--variant", default="segmentador")
    ap.add_argument("--results", default="results")
    ap.add_argument("--speed", type=float, default=4.0, help="velocidad de reproducción (x)")
    a = ap.parse_args()

    walk = Path(a.walk)
    res = Path(a.results) / walk.name
    pred = pd.read_csv(res / f"predictions_{a.variant}.csv")
    metrics = json.load(open(res / "metrics.json", encoding="utf-8"))
    mvar = metrics.get(a.variant, {})
    mapping = {int(k): v for k, v in mvar.get("mapping", {}).items()}
    names = {int(k): v for k, v in mvar.get("room_names_ocr", {}).items()}
    t, _, cam_valid = load_features(walk)
    labels = load_labels(walk)
    true_rooms = labels_at(labels, t) if labels is not None else [None] * len(t)
    frames_csv = walk / "frames" / "frames.csv"
    frame_files = pd.read_csv(frames_csv)["file"].tolist() if frames_csv.exists() else None

    real_names = sorted({r for r in true_rooms if r is not None})
    rcol = {n: color(i) for i, n in enumerate(real_names)}

    def pred_color(rid):
        if rid is None or (isinstance(rid, float) and np.isnan(rid)):
            return (60, 60, 60)
        rid = int(rid)
        return rcol.get(mapping.get(rid), color(len(real_names) + rid))

    # barra de línea de tiempo (estática)
    bar = np.full((H_BAR, W, 3), 255, np.uint8)
    T0, T1 = t[0], t[-1]
    x_of = lambda x: int(20 + (x - T0) / (T1 - T0 + 1e-9) * (W - 40))
    for i in range(len(t) - 1):
        x0, x1 = x_of(t[i]), max(x_of(t[i + 1]), x_of(t[i]) + 1)
        if true_rooms[i] is not None:
            cv2.rectangle(bar, (x0, 30), (x1, 70), rcol[true_rooms[i]], -1)
        c = pred_color(pred["room_id"].iloc[i])
        cv2.rectangle(bar, (x0, 95), (x1, 135), c, -1)
        if pred["uncertain"].iloc[i]:
            for y in range(95, 135, 6):
                cv2.line(bar, (x0, y), (x1, y), (255, 255, 255), 1)
        if not cam_valid[i]:
            cv2.rectangle(bar, (x0, 140), (x1, 150), (150, 150, 150), -1)
    cv2.putText(bar, "real", (22, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)
    cv2.putText(bar, "estimada (rayado = incierta; gris = sin camara)", (22, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)

    out_path = res / f"demo_{a.variant}.mp4"
    fps_out = 2.0 * a.speed
    vw = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps_out, (W, H_IMG + H_BAR))
    for i in range(len(t)):
        if frame_files is not None:
            img = cv2.imread(str(walk / "frames" / frame_files[i]))
            img = cv2.resize(img, (W, H_IMG)) if img is not None else np.zeros((H_IMG, W, 3), np.uint8)
        else:
            img = np.full((H_IMG, W, 3), 30, np.uint8)
            cv2.putText(img, "(recorrido sintetico: sin video)", (250, 300), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (120, 120, 120), 2)
        if not cam_valid[i]:
            img = (img * 0.25).astype(np.uint8)
            cv2.putText(img, "TELEFONO EN EL BOLSILLO (sin camara)", (180, 280), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (200, 200, 200), 2)
        rid = pred["room_id"].iloc[i]
        rid = None if pd.isna(rid) else int(rid)
        label = "—" if rid is None else f"#{rid}" + (f" ({names[rid]})" if names.get(rid) else "")
        status = "INCIERTA" if pred["uncertain"].iloc[i] else "segura"
        if pred["pending_change"].iloc[i]:
            status = "posible cambio..."
        cv2.rectangle(img, (0, 0), (W, 70), (0, 0, 0), -1)
        cv2.putText(img, f"t={t[i]:6.1f}s  estimada: sala {label}  [{status}]", (15, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)
        cv2.putText(img, f"real: {true_rooms[i]}", (15, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (180, 220, 255), 1)
        b = bar.copy()
        cv2.line(b, (x_of(t[i]), 25), (x_of(t[i]), 155), (0, 0, 0), 2)
        vw.write(np.vstack([img, b]))
    vw.release()
    print(f"video -> {out_path}")


if __name__ == "__main__":
    main()
