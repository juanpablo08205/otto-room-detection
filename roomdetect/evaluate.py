"""Métricas.

Como el sistema NO tiene mapa, sus salas se llaman 1, 2, 3... y las reales "cocina",
"sala"... Para medir precisión primero emparejamos ids predichos con salas reales usando
el algoritmo húngaro (máximo traslape). Si el sistema parte una sala real en dos ids,
solo uno se empareja y el otro cuenta como error: así se penaliza la sobre-segmentación.
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment


def true_transitions(true_rooms: np.ndarray, t: np.ndarray) -> list[float]:
    out = []
    for i in range(1, len(t)):
        if true_rooms[i] is not None and true_rooms[i - 1] is not None and true_rooms[i] != true_rooms[i - 1]:
            out.append(float(t[i]))
    return out


def match_events(pred: list[float], true: list[float], tol: float, confirmed: list[float] | None = None) -> dict:
    """Empareja cada cambio real con el cambio predicho más cercano dentro de ±tol.
    `pred` = instante estimado del cruce; `confirmed` = instante en que el sistema lo
    anunció (con histéresis). La latencia que vive el usuario es confirmed - real."""
    order = np.argsort(pred)
    pred = [pred[i] for i in order]
    conf = [confirmed[i] for i in order] if confirmed is not None else pred
    used = set()
    lat, lat_c = [], []
    tp = 0
    for tt in true:
        best, bd = None, None
        for j, pt in enumerate(pred):
            if j in used:
                continue
            d = abs(pt - tt)
            if d <= tol and (bd is None or d < bd):
                best, bd = j, d
        if best is not None:
            used.add(best)
            tp += 1
            lat.append(pred[best] - tt)
            lat_c.append(conf[best] - tt)
    fp = len(pred) - len(used)
    fn = len(true) - tp
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    return {"tp": tp, "fp": fp, "fn": fn, "precision": prec, "recall": rec,
            "error_tiempo_cruce_mediana_s": float(np.median(lat)) if lat else float("nan"),
            "latency_median_s": float(np.median(lat_c)) if lat_c else float("nan")}


def matched_accuracy(pred_ids, uncertain, true_rooms) -> dict:
    pred_ids = np.asarray(pred_ids, dtype=object)
    uncertain = np.asarray(uncertain, dtype=bool)
    true_rooms = np.asarray(true_rooms, dtype=object)
    valid = np.array([p is not None and r is not None for p, r in zip(pred_ids, true_rooms)])
    answered = valid & ~uncertain
    coverage = answered.sum() / max(valid.sum(), 1)
    if answered.sum() == 0:
        return {"accuracy_when_answered": float("nan"), "coverage": float(coverage), "mapping": {}}
    P = sorted({p for p in pred_ids[answered]})
    R = sorted({r for r in true_rooms[answered]})
    M = np.zeros((len(P), len(R)))
    for p, r in zip(pred_ids[answered], true_rooms[answered]):
        M[P.index(p), R.index(r)] += 1
    rows, cols = linear_sum_assignment(-M)
    mapping = {int(P[i]): R[j] for i, j in zip(rows, cols)}
    correct = M[rows, cols].sum()
    return {
        "accuracy_when_answered": float(correct / answered.sum()),
        "coverage": float(coverage),
        "n_pred_rooms": len(P),
        "n_true_rooms": len(R),
        "mapping": mapping,
    }


def evaluate_run(rows, events, t, true_rooms, tol) -> dict:
    pred_ids = [r["room_id"] for r in rows]
    unc = [r["uncertain"] for r in rows]
    tt = true_transitions(true_rooms, t)
    ch = [e for e in events if e["kind"] != "inicio"]
    pe = [e["t"] for e in ch]
    pc = [e.get("confirmed_at", e["t"]) if e.get("confirmed_at") is not None else e["t"] for e in ch]
    m = match_events(pe, tt, tol, pc)
    a = matched_accuracy(pred_ids, unc, true_rooms)
    return {**{k: v for k, v in a.items() if k != "mapping"}, **m,
            "n_true_changes": len(tt), "n_pred_changes": len(pe), "mapping": a.get("mapping", {})}


def similarity_report(emb, cam_valid, true_rooms, n_pairs=4000, seed=0) -> dict:
    """Distribución de similitud coseno entre frames de la MISMA sala vs salas DISTINTAS.
    Úsalo para elegir tau_same / tau_revisit con tus datos reales."""
    rng = np.random.default_rng(seed)
    idx = np.array([i for i in range(len(emb)) if cam_valid[i] and true_rooms[i] is not None])
    if len(idx) < 4:
        return {}
    a = rng.choice(idx, n_pairs)
    b = rng.choice(idx, n_pairs)
    s = np.einsum("ij,ij->i", emb[a], emb[b])
    same = np.array([true_rooms[i] == true_rooms[j] for i, j in zip(a, b)]) & (a != b)
    diff = np.array([true_rooms[i] != true_rooms[j] for i, j in zip(a, b)])
    q = lambda x: {f"p{p}": round(float(np.percentile(x, p)), 3) for p in (5, 25, 50, 75, 95)} if len(x) else {}
    return {"misma_sala": q(s[same]), "distinta_sala": q(s[diff])}
