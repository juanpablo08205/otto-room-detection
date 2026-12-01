"""Búsqueda en rejilla de umbrales sobre UN recorrido de ajuste (p. ej. recorrido1).

Reglas fijadas ANTES de ver resultados (para no sobreajustar):
  - Solo se ajustan 4 parámetros del segmentador: tau_same, tau_stay, tau_revisit,
    confirm_seconds. El resto (movimiento, suavizado, barómetro) se fija por diagnóstico.
  - Restricciones lógicas: tau_stay <= tau_same; tau_add_moving = max(0.9, tau_same + 0.05).
  - Objetivo: F1 de cambios (±tol) + precisión cuando responde, con cobertura >= 0.60.
    Empates: se prefiere menos falsos cambios.
  - La línea base sin memoria recibe su propio umbral con el mismo objetivo (comparación justa).
  - El magnetómetro NO participa en el ajuste (use_evidence se respeta tal cual en config).

Uso:  python scripts/tune.py data/recorrido1 [--write-config]
Salida: results/tuning/<recorrido>_grid.csv, _best.json y (opcional) actualiza config.yaml.
"""
import argparse
import itertools
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roomdetect import evaluate as ev  # noqa: E402
from roomdetect.baseline import run_baseline  # noqa: E402
from roomdetect.io import (labels_at, load_config, load_features, load_labels,  # noqa: E402
                           load_meta, load_ocr)
from roomdetect.preprocess import preprocess  # noqa: E402
from roomdetect.segmenter import run_segmenter  # noqa: E402
from roomdetect.sensors import altitude_on_grid, load_sensors, motion_on_grid, sensor_offset  # noqa: E402

GRID = {
    "tau_same": [0.70, 0.75, 0.80, 0.85, 0.90],
    # 0.85/0.90 añadidos tras la 1ª corrida: el óptimo quedó en el borde (0.80). Ampliar la
    # rejilla cuando el óptimo cae en el borde es parte del procedimiento, no un ajuste a mano.
    "tau_stay": [0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90],
    "tau_revisit": [0.65, 0.70, 0.75, 0.80, 0.85, 0.90],
    "confirm_seconds": [1.5, 2.0, 3.0],
}
BASELINE_GRID = [0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.93, 0.95, 0.97]
MIN_COVERAGE = 0.60


def score(m):
    p, r = m["precision"], m["recall"]
    f1 = 0.0 if (not p or not r or np.isnan(p) or np.isnan(r) or p + r == 0) else 2 * p * r / (p + r)
    acc = m["accuracy_when_answered"]
    acc = 0.0 if acc is None or np.isnan(acc) else acc
    return f1 + acc, f1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("walk")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--write-config", action="store_true")
    a = ap.parse_args()

    cfg = load_config(a.config)
    walk = Path(a.walk)
    meta = load_meta(walk)
    t, emb, cam_valid = load_features(walk)
    emb = preprocess(emb, cam_valid, cfg)
    ocr = load_ocr(walk, len(t))
    true_rooms = labels_at(load_labels(walk), t)
    s = load_sensors(walk)
    off = sensor_offset(s, meta)
    moving, _ = motion_on_grid(s["acc"], t, off, cfg["motion"]["window_s"], cfg["motion"]["std_threshold"])
    alt = altitude_on_grid(s["baro"], t, off) if "baro" in s else None
    tol = cfg["evaluation"]["tolerance_s"]

    rows = []
    for ts, tst, tr, cs in itertools.product(*GRID.values()):
        if tst > ts:
            continue
        c = json.loads(json.dumps(cfg))
        c["segmenter"].update(tau_same=ts, tau_stay=tst, tau_revisit=tr, confirm_seconds=cs,
                              tau_add_moving=max(0.9, ts + 0.05))
        r, e, _ = run_segmenter(c, t, emb, cam_valid, moving, alt, ocr)
        m = ev.evaluate_run(r, e, t, true_rooms, tol)
        sc, f1 = score(m)
        rows.append({"tau_same": ts, "tau_stay": tst, "tau_revisit": tr, "confirm_seconds": cs,
                     "objetivo": sc, "f1_cambios": f1, "precision": m["accuracy_when_answered"],
                     "cobertura": m["coverage"], "P": m["precision"], "R": m["recall"], "falsos": m["fp"],
                     "salas_pred": m.get("n_pred_rooms")})
    df = pd.DataFrame(rows)
    ok = df[df["cobertura"] >= MIN_COVERAGE].sort_values(["objetivo", "falsos"], ascending=[False, True])
    best = ok.iloc[0].to_dict()

    brow = []
    for tau in BASELINE_GRID:
        r, e = run_baseline(t, emb, cam_valid, tau)
        m = ev.evaluate_run(r, e, t, true_rooms, tol)
        sc, f1 = score(m)
        brow.append({"tau": tau, "objetivo": sc, "f1_cambios": f1, "precision": m["accuracy_when_answered"],
                     "falsos": m["fp"], "R": m["recall"]})
    bdf = pd.DataFrame(brow).sort_values(["objetivo", "falsos"], ascending=[False, True])
    best_base = bdf.iloc[0].to_dict()

    out = Path("results/tuning")
    out.mkdir(parents=True, exist_ok=True)
    df.sort_values("objetivo", ascending=False).to_csv(out / f"{walk.name}_grid.csv", index=False)
    bdf.to_csv(out / f"{walk.name}_baseline_grid.csv", index=False)
    # sensibilidad: ¿qué tan "plano" es el óptimo? (top-10 combinaciones)
    top = ok.head(10)
    summary = {"walk": walk.name, "combinaciones": len(df), "validas_cobertura": len(ok),
               "mejor_segmentador": best, "mejor_base": best_base,
               "top10_rango": {k: [float(top[k].min()), float(top[k].max())] for k in GRID}}
    json.dump(summary, open(out / f"{walk.name}_best.json", "w"), indent=2, default=float)

    pd.set_option("display.width", 200)
    print(f"{len(df)} combinaciones ({len(ok)} con cobertura >= {MIN_COVERAGE})")
    print("\nTop 10 segmentador:")
    print(top.round(3).to_string(index=False))
    print("\nLínea base (mejor arriba):")
    print(bdf.head(5).round(3).to_string(index=False))

    if a.write_config:
        txt = open(a.config, encoding="utf-8").read()
        for k in GRID:
            txt = re.sub(rf"(\n  {k}:\s*)[0-9.]+", lambda mm: f"{mm.group(1)}{best[k]:.2f}", txt, count=1)
        txt = re.sub(r"(\n  tau_add_moving:\s*)[0-9.]+", lambda mm: f"{mm.group(1)}{max(0.9, best['tau_same'] + 0.05):.2f}", txt, count=1)
        if "\nbaseline:" not in txt:
            txt += f"\nbaseline:\n  tau: {best_base['tau']:.2f}         # ajustado en {walk.name} con el mismo objetivo\n"
        else:
            txt = re.sub(r"(\nbaseline:\n  tau:\s*)[0-9.]+", lambda mm: f"{mm.group(1)}{best_base['tau']:.2f}", txt)
        open(a.config, "w", encoding="utf-8").write(txt)
        print(f"\nconfig.yaml actualizado con los mejores valores de {walk.name}")


if __name__ == "__main__":
    main()
