"""Corre el pipeline y las variantes de comparación sobre uno o varios recorridos.

Uso:
  python scripts/run_pipeline.py data/recorrido1 [data/recorrido2 ...] [--mask 40-55,120-140]

Variantes que se evalúan en cada recorrido:
  base_sin_memoria       cambio cada vez que un frame se parece poco al anterior
  segmentador            galería + histéresis + filtro de movimiento + barómetro (propuesta)
  sin_filtro_movimiento  ablación: igual pero sin usar el acelerómetro
  con_/sin_magnetometro  la opción contraria a magnetic.use_evidence (el magnetómetro siempre se reporta)
  bolsillo_simulado      propuesta, apagando la cámara en tramos extra (--mask o automático)

Salidas en results/<recorrido>/ y un resumen en results/summary.md
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roomdetect import evaluate as ev  # noqa: E402
from roomdetect.baseline import run_baseline  # noqa: E402
from roomdetect.io import (labels_at, load_config, load_features, load_labels,  # noqa: E402
                           load_meta, load_ocr, parse_intervals)
from roomdetect.magnetic import door_candidates  # noqa: E402
from roomdetect.preprocess import preprocess  # noqa: E402
from roomdetect.segmenter import run_segmenter  # noqa: E402
from roomdetect.sensors import (altitude_on_grid, load_sensors, magnetic_magnitude,  # noqa: E402
                                motion_on_grid, sensor_offset)
from roomdetect.viz import plot_timeline  # noqa: E402


def auto_mask(true_changes, every=3, half=6.0):
    """Apaga la cámara ±half s alrededor de 1 de cada `every` cambios reales."""
    return [(tt - half, tt + half) for tt in true_changes[1::every]]


def apply_mask(t, cam_valid, intervals):
    cv = cam_valid.copy()
    for a, b in intervals:
        cv[(t >= a) & (t <= b)] = False
    return cv


def fmt(x, nd=2):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def process(walk: Path, cfg: dict, mask_cli, outroot: Path):
    name = walk.name
    out = outroot / name
    out.mkdir(parents=True, exist_ok=True)
    meta = load_meta(walk)
    t, emb, cam_valid = load_features(walk)
    cam_valid = apply_mask(t, cam_valid, parse_intervals(meta.get("pocket_real")))  # bolsillo real
    emb = preprocess(emb, cam_valid, cfg)
    ocr = load_ocr(walk, len(t))
    labels = load_labels(walk)
    true_rooms = labels_at(labels, t) if labels is not None else np.array([None] * len(t), dtype=object)
    tol = cfg["evaluation"]["tolerance_s"]

    sensors = load_sensors(walk)
    off = sensor_offset(sensors, meta)
    if "acc" in sensors:
        moving, _ = motion_on_grid(sensors["acc"], t, off, cfg["motion"]["window_s"], cfg["motion"]["std_threshold"])
    else:
        print(f"  [{name}] sin acelerómetro: se asume movimiento siempre (sin filtro)")
        moving = np.ones(len(t), bool)
    alt = altitude_on_grid(sensors["baro"], t, off) if "baro" in sensors else None

    tt = ev.true_transitions(true_rooms, t)
    mask = parse_intervals(mask_cli) or parse_intervals(meta.get("pocket_sim")) or auto_mask(tt)

    # --- experimento magnético: candidatos a cruce de puerta (mientras camina)
    door_t, mag_plot, door_grid = None, None, None
    if "mag" in sensors:
        tm, mm = magnetic_magnitude(sensors["mag"], off)
        keep = (tm >= t[0]) & (tm <= t[-1])
        tm, mm = tm[keep], mm[keep]
        mov_at = lambda x: bool(moving[min(np.searchsorted(t, x), len(t) - 1)])
        door_t, anom = door_candidates(tm, mm, cfg, only_when=mov_at)
        mag_plot = (tm, anom)
        win = cfg["magnetic"].get("evidence_window_s", 2.0)
        door_grid = np.array([np.any(np.abs(door_t - x) <= win) for x in t]) if len(door_t) else np.zeros(len(t), bool)

    use_mag = bool(cfg["magnetic"].get("use_evidence", False)) and door_grid is not None
    main_door = door_grid if use_mag else None
    variants = {}
    rows, events = run_baseline(t, emb, cam_valid, cfg.get("baseline", {}).get("tau", cfg["segmenter"]["tau_same"]))
    variants["base_sin_memoria"] = (rows, events, {})
    variants["segmentador"] = run_segmenter(cfg, t, emb, cam_valid, moving, alt, ocr, door=main_door)
    variants["sin_filtro_movimiento"] = run_segmenter(cfg, t, emb, cam_valid, moving, alt, ocr,
                                                      use_motion_gate=False, door=main_door)
    if door_grid is not None:   # la otra opción del magnetómetro siempre se reporta
        if use_mag:
            variants["sin_magnetometro"] = run_segmenter(cfg, t, emb, cam_valid, moving, alt, ocr)
        else:
            variants["con_magnetometro"] = run_segmenter(cfg, t, emb, cam_valid, moving, alt, ocr, door=door_grid)
    cv_mask = apply_mask(t, cam_valid, mask)
    variants["bolsillo_simulado"] = run_segmenter(cfg, t, emb, cv_mask, moving, alt, ocr, door=main_door)

    metrics = {"walk": name, "sensor_offset_s": round(off, 3), "mask_bolsillo_simulado": mask,
               "camara_disponible_%": round(100 * cam_valid.mean(), 1)}
    for vname, (rows, events, names) in variants.items():
        pd.DataFrame(rows).to_csv(out / f"predictions_{vname}.csv", index=False)
        pd.DataFrame(events).to_csv(out / f"events_{vname}.csv", index=False)
        if labels is not None:
            m = ev.evaluate_run(rows, events, t, true_rooms, tol)
            m["room_names_ocr"] = {int(k): v for k, v in names.items()} if names else {}
            metrics[vname] = m

    if labels is not None:
        metrics["similarity_report"] = ev.similarity_report(emb, cam_valid, true_rooms)

    if door_t is not None and labels is not None:
        no_cam = lambda x: not cam_valid[min(np.searchsorted(t, x), len(t) - 1)]
        tt_blind = [x for x in tt if no_cam(x)]
        metrics["magnetico"] = {
            "todos_los_cambios": ev.match_events(list(door_t), tt, tol),
            "solo_tramos_sin_camara": ev.match_events([x for x in door_t if no_cam(x)], tt_blind, tol)
            if tt_blind else "no hay cambios reales sin cámara en este recorrido",
        }

    if labels is not None:
        rows, events, _ = variants["segmentador"]
        plot_timeline(out / "timeline.png", t, list(true_rooms), rows, events,
                      metrics["segmentador"]["mapping"], moving=moving, cam_valid=cam_valid,
                      mag=mag_plot, door_times=door_t, true_changes=tt,
                      title=f"{name} — segmentador (rayado = incierto; -- cambio detectado; : cambio real)")
        rows, events, _ = variants["bolsillo_simulado"]
        plot_timeline(out / "timeline_bolsillo_simulado.png", t, list(true_rooms), rows, events,
                      metrics["bolsillo_simulado"]["mapping"], moving=moving, cam_valid=cv_mask,
                      title=f"{name} — bolsillo simulado (cámara apagada en zonas grises)")

    with open(out / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2, default=str)
    return metrics


def summary_md(all_metrics) -> str:
    lines = ["# Resultados", "",
             "| recorrido | variante | precisión (cuando responde) | cobertura | cambios reales | "
             "cambios detectados | P cambios | R cambios | falsos cambios | latencia hasta anunciar (s, mediana) | salas pred/reales |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in all_metrics:
        for v in ("base_sin_memoria", "segmentador", "sin_filtro_movimiento", "sin_magnetometro",
                  "con_magnetometro", "bolsillo_simulado"):
            if v not in m:
                continue
            x = m[v]
            lines.append(f"| {m['walk']} | {v} | {fmt(x['accuracy_when_answered'])} | {fmt(x['coverage'])} | "
                         f"{x['n_true_changes']} | {x['n_pred_changes']} | {fmt(x['precision'])} | {fmt(x['recall'])} | "
                         f"{x['fp']} | {fmt(x['latency_median_s'], 1)} | {x.get('n_pred_rooms', '—')}/{x.get('n_true_rooms', '—')} |")
    lines += ["", "## Experimento magnético (candidatos a cruce de puerta mientras camina)", "",
              "| recorrido | conjunto | TP | FP | FN | P | R |", "|---|---|---|---|---|---|---|"]
    for m in all_metrics:
        mg = m.get("magnetico")
        if not mg:
            continue
        for k, x in mg.items():
            if isinstance(x, dict):
                lines.append(f"| {m['walk']} | {k} | {x['tp']} | {x['fp']} | {x['fn']} | {fmt(x['precision'])} | {fmt(x['recall'])} |")
            else:
                lines.append(f"| {m['walk']} | {k} | {x} | | | | |")
    lines += ["", "## Nombres asignados por OCR (segmentador)", ""]
    for m in all_metrics:
        if "segmentador" in m:
            mp = m["segmentador"]["mapping"]
            nm = m["segmentador"].get("room_names_ocr", {})
            lines.append(f"- **{m['walk']}**: " + ", ".join(
                f"#{k} → OCR '{nm.get(k)}' (real: {mp.get(k, 'sin emparejar')})" for k in sorted(nm)))
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("walks", nargs="+")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--mask", default=None, help="tramos sin cámara para 'bolsillo_simulado', p.ej. 40-55,120-140")
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    cfg = load_config(a.config)
    outroot = Path(a.out)
    allm = []
    for w in a.walks:
        print(f"== {w}")
        m = process(Path(w), cfg, a.mask, outroot)
        allm.append(m)
        if "segmentador" in m:
            s = m["segmentador"]
            print(f"  segmentador: precisión={fmt(s['accuracy_when_answered'])} cobertura={fmt(s['coverage'])} "
                  f"P={fmt(s['precision'])} R={fmt(s['recall'])} falsos={s['fp']}")
            print(f"  similitud (p50) misma sala={m['similarity_report'].get('misma_sala', {}).get('p50')} "
                  f"distinta={m['similarity_report'].get('distinta_sala', {}).get('p50')}")
    md = summary_md(allm)
    (outroot / "summary.md").write_text(md, encoding="utf-8")
    print(f"\nResumen -> {outroot / 'summary.md'}")


if __name__ == "__main__":
    main()
