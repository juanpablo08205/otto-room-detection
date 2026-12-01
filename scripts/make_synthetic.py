"""Genera un recorrido SINTÉTICO con el mismo formato que uno real (features.npz, ocr.jsonl,
sensors/*.csv estilo Sensor Logger, labels.csv, meta.yaml).

Sirve para probar la LÓGICA del pipeline de punta a punta antes de grabar datos reales.
Sus números NO dicen nada sobre un museo real: las similitudes, el ruido y las anomalías
magnéticas los inventamos aquí (ver README, sección "Qué representa la simulación").

Casos difíciles incluidos a propósito:
  - girar dentro de una sala (vistas nuevas sin cambiar de sala)
  - caminar dentro de una sala hacia una pared no vista
  - dos salas parecidas (Sala 1 y Sala 2)
  - letrero de la sala vecina visible desde la puerta
  - tramo con el teléfono en el bolsillo cruzando dos puertas
  - cambio de piso por escaleras
  - revisitas
  - anomalías magnéticas que NO son puertas (vitrinas)

Uso: python scripts/make_synthetic.py data/sintetico [--seed 7]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roomdetect.io import save_features, save_ocr  # noqa: E402

D = 64
FS = 50.0           # Hz de los sensores
FPS = 2.0           # fotogramas por segundo
SENSOR_LEAD = 3.0   # los sensores arrancan 3 s antes que el video
SHAKE_T = 1.0       # segundo del video en que se sacude el teléfono

ROOMS = ["Entrada", "Sala 1", "Sala 2", "Sala 3", "Sala 4"]
SIGNS = {"Sala 1": "SALA 1", "Sala 2": "SALA 2", "Sala 3": "SALA 3", "Sala 4": "SALA 4",
         "Entrada": "Bienvenidos"}
FLOOR = {"Entrada": 0.0, "Sala 1": 0.0, "Sala 2": 0.0, "Sala 3": 0.0, "Sala 4": 4.2}


def unit(v):
    return v / np.linalg.norm(v)


def build_world(rng):
    base = {r: unit(rng.normal(size=D)) for r in ROOMS}
    base["Sala 2"] = unit(0.8 * base["Sala 1"] + 0.6 * unit(rng.normal(size=D)))  # salas parecidas
    walls = {r: [unit(base[r] + 0.85 * unit(rng.normal(size=D))) for _ in range(4)] for r in ROOMS}
    return walls


# Guion del recorrido: (tipo, sala(s), duración_s, paredes, cámara)
SCRIPT = [
    ("stay", "Entrada", 6, [0], True),
    ("walk", "Entrada", 8, [0, 1, 2], True),
    ("stay", "Entrada", 8, [2, 3], True),
    ("door", ("Entrada", "Sala 1"), 2.5, None, True),
    ("walk", "Sala 1", 6, [0, 1], True),
    ("stay", "Sala 1", 14, [1, 2, 3, 0], True),          # gira 360° quieto
    ("door", ("Sala 1", "Sala 2"), 2.5, None, True),
    ("walk", "Sala 2", 6, [0, 1], True),
    ("stay", "Sala 2", 6, [1], True),
    ("threshold", ("Sala 2", "Sala 1"), 8, None, True),  # parado en la puerta viendo la Sala 1
    ("walk", "Sala 2", 5, [2, 3], True),                 # camina hacia pared no vista
    ("door", ("Sala 2", "Sala 3"), 2.5, None, True),
    ("walk", "Sala 3", 8, [0, 1, 2], True),
    ("stay", "Sala 3", 6, [2], True),
    # --- bolsillo: guarda el teléfono y cruza dos puertas sin cámara
    ("walk", "Sala 3", 4, [2], False),
    ("door", ("Sala 3", "Sala 2"), 2.5, None, False),
    ("walk", "Sala 2", 8, [1], False),
    ("door", ("Sala 2", "Sala 1"), 2.5, None, False),
    ("walk", "Sala 1", 3, [0], False),
    # --- saca el teléfono en la Sala 1 (revisita)
    ("stay", "Sala 1", 8, [0, 1], True),
    ("door", ("Sala 1", "Sala 2"), 2.5, None, True),
    ("walk", "Sala 2", 5, [0], True),
    ("door", ("Sala 2", "Sala 3"), 2.5, None, True),
    ("walk", "Sala 3", 5, [1], True),
    ("stairs", ("Sala 3", "Sala 4"), 10, None, True),    # sube un piso
    ("walk", "Sala 4", 8, [0, 1], True),
    ("stay", "Sala 4", 10, [1, 2, 3], True),
    ("stairs", ("Sala 4", "Sala 3"), 10, None, True),
    ("stay", "Sala 3", 8, [0, 1], True),
]


def simulate(seed=7):
    rng = np.random.default_rng(seed)
    walls = build_world(rng)
    stair_view = unit(rng.normal(size=D))
    dt = 1.0 / FS
    rec = []  # por muestra: t, room(label), moving, view(vec), cam, alt, door_bump, sign_texts
    t = 0.0
    alt = 0.0
    for kind, rm, dur, wl, cam in SCRIPT:
        n = int(round(dur * FS))
        for i in range(n):
            f = i / max(n - 1, 1)
            texts = []
            if kind in ("stay", "walk"):
                if kind == "walk":   # caminando: la vista cambia de forma continua
                    pos = f * (len(wl) - 1) if len(wl) > 1 else 0.0
                    a, b = int(np.floor(pos)), min(int(np.floor(pos)) + 1, len(wl) - 1)
                    w = pos - a
                else:                # quieto: giros rápidos (a 2 fps se ven como saltos)
                    a = b = min(int(f * len(wl)), len(wl) - 1)
                    w = 0.0
                view = unit((1 - w) * walls[rm][wl[a]] + w * walls[rm][wl[b]])
                label, moving = rm, kind == "walk"
                if wl[a] == 0 and w < 0.5:
                    texts = [{"text": SIGNS[rm], "conf": 0.9, "h": 0.08}]
                alt_target = FLOOR[rm]
            elif kind == "door":
                src, dst = rm
                view = unit((1 - f) * walls[src][1] + f * walls[dst][0])
                label, moving = (src if f < 0.5 else dst), True
                if f > 0.4:
                    texts = [{"text": SIGNS[dst], "conf": 0.85, "h": 0.05}]
                alt_target = FLOOR[dst]
            elif kind == "threshold":
                here, other = rm
                # oscila entre ver la sala vecina y la propia, sin cruzar
                w = 0.5 + 0.5 * np.sin(2 * np.pi * f * 2)
                view = unit(w * walls[other][2] + (1 - w) * walls[here][1])
                label, moving = here, False
                if w > 0.6:
                    texts = [{"text": SIGNS[other], "conf": 0.7, "h": 0.03}]  # letrero lejano
                alt_target = FLOOR[here]
            elif kind == "stairs":
                src, dst = rm
                if f < 0.15:
                    view = unit((1 - f / 0.15) * walls[src][1] + (f / 0.15) * stair_view)
                elif f > 0.85:
                    g = (f - 0.85) / 0.15
                    view = unit((1 - g) * stair_view + g * walls[dst][0])
                else:
                    view = stair_view
                label, moving = (src if f < 0.5 else dst), True
                alt_target = FLOOR[src] + (FLOOR[dst] - FLOOR[src]) * np.clip((f - 0.15) / 0.7, 0, 1)
            alt = alt_target if kind == "stairs" else alt + (alt_target - alt) * 0.05
            door_bump = kind == "door" and abs(f - 0.5) < 0.25
            rec.append((t, label, moving, view, cam, alt, door_bump, texts))
            t += dt
    return rec, rng


def write(walk: Path, seed: int):
    rec, rng = simulate(seed)
    walk.mkdir(parents=True, exist_ok=True)
    T = np.array([r[0] for r in rec])
    labels = [r[1] for r in rec]
    moving = np.array([r[2] for r in rec])
    cam = np.array([r[4] for r in rec])
    alt = np.array([r[5] for r in rec])
    bump = np.array([r[6] for r in rec])

    # --- labels.csv (inicio de cada tramo)
    rows = [{"t_start": round(T[0], 2), "room": labels[0]}]
    for i in range(1, len(T)):
        if labels[i] != labels[i - 1]:
            rows.append({"t_start": round(T[i], 2), "room": labels[i]})
    pd.DataFrame(rows).to_csv(walk / "labels.csv", index=False)

    # --- features a 2 fps
    idx = np.arange(0, len(T), int(FS / FPS))
    emb = np.vstack([unit(rec[i][3] + rng.normal(scale=0.045, size=D)) for i in idx])
    ocr = []
    for i in idx:
        tx = [dict(x) for x in rec[i][7] if rng.random() < 0.6]  # el OCR no siempre lee
        if rng.random() < 0.03:
            tx.append({"text": "SALIDA", "conf": 0.8, "h": 0.04})
        ocr.append(tx if cam[i] else [])
    save_features(walk, T[idx], emb, cam_valid=cam[idx])
    save_ocr(walk, ocr)

    # --- sensores estilo Sensor Logger (reloj del sensor = video + SENSOR_LEAD)
    sens = walk / "sensors"
    sens.mkdir(exist_ok=True)
    pre = np.arange(0, SENSOR_LEAD, 1 / FS)
    ts = np.concatenate([pre, T + SENSOR_LEAD])
    mv = np.concatenate([np.zeros(len(pre), bool), moving])
    n = len(ts)
    step = 1.6 * np.sin(2 * np.pi * 1.9 * ts) * mv
    noise = rng.normal(scale=np.where(mv, 0.25, 0.04), size=(3, n))
    ax, ay, az = noise[0], noise[1] + 0.3 * step, noise[2] + step
    shake = np.abs(ts - (SHAKE_T + SENSOR_LEAD)) < 0.25
    ax[shake] += 14 * np.sin(2 * np.pi * 8 * ts[shake])
    t_ns = (1_700_000_000 + ts) * 1e9
    pd.DataFrame({"time": t_ns.astype(np.int64), "seconds_elapsed": ts, "z": az, "y": ay, "x": ax}) \
        .to_csv(sens / "Accelerometer.csv", index=False)

    alt_full = np.concatenate([np.zeros(len(pre)), alt]) + rng.normal(scale=0.08, size=n)
    p = 1013.2 * np.exp(-alt_full / 8434.0)
    bidx = np.arange(0, n, 5)  # 10 Hz
    pd.DataFrame({"time": t_ns[bidx].astype(np.int64), "seconds_elapsed": ts[bidx],
                  "relativeAltitude": alt_full[bidx], "pressure": p[bidx]}) \
        .to_csv(sens / "Barometer.csv", index=False)

    # campo magnético: fondo + desfase por sala + picos en puertas + picos "vitrina" + ruido
    room_off = {r: rng.normal(scale=2.0) for r in ROOMS}
    lab_full = [labels[0]] * len(pre) + labels
    magn = 45 + np.array([room_off[r] for r in lab_full]) + 1.5 * np.sin(ts / 40)
    bump_full = np.concatenate([np.zeros(len(pre), bool), bump])
    door_sig = np.convolve(bump_full.astype(float), np.hanning(int(0.8 * FS)), mode="same")
    magn += 9.0 * door_sig / max(door_sig.max(), 1e-9)
    for c in rng.uniform(15, T[-1], size=5):  # vitrinas/estructuras: picos que NO son puertas
        magn += 7.0 * np.exp(-0.5 * ((ts - SENSOR_LEAD - c) / 0.35) ** 2)
    magn += rng.normal(scale=0.7, size=n)
    # repartir |B| en x,y,z con orientación que cambia (|B| se conserva)
    th = np.cumsum(rng.normal(scale=0.01, size=n))
    mx, my, mz = magn * np.cos(th) * 0.5, magn * np.sin(th) * 0.5, -magn * np.sqrt(0.75)
    pd.DataFrame({"time": t_ns.astype(np.int64), "seconds_elapsed": ts, "z": mz, "y": my, "x": mx}) \
        .to_csv(sens / "Magnetometer.csv", index=False)

    pocket = []
    for i in range(1, len(T)):
        if cam[i - 1] and not cam[i]:
            start = T[i]
        if not cam[i - 1] and cam[i]:
            pocket.append([round(float(start), 2), round(float(T[i]), 2)])
    meta = {"synthetic": True, "seed": seed, "video_shake_t": SHAKE_T,
            "pocket_real": pocket, "notes": "Recorrido sintético generado por make_synthetic.py"}
    with open(walk / "meta.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump(meta, f, allow_unicode=True, sort_keys=False)
    print(f"Sintético: {T[-1]:.0f} s, {len(rows) - 1} cambios de sala, {len(idx)} frames -> {walk}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("walk", nargs="?", default="data/sintetico")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    write(Path(a.walk), a.seed)
