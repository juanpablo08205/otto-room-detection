"""Línea base SIN memoria: declara cambio de sala cada vez que el frame actual se parece
poco al anterior. Sirve para mostrar qué aportan la galería, la histéresis y el filtro
de movimiento. Cada segmento recibe un id nuevo (no reconoce revisitas)."""
from __future__ import annotations

import numpy as np


def run_baseline(t, emb, cam_valid, tau: float):
    rows, events = [], []
    room, prev = None, None
    for i in range(len(t)):
        if not cam_valid[i]:
            rows.append({"t": float(t[i]), "room_id": room, "uncertain": True, "pending_change": False})
            continue
        e = emb[i]
        if room is None:
            room = 1
            events.append({"t": float(t[i]), "from": None, "to": 1, "kind": "inicio"})
        elif float(prev @ e) < tau:
            events.append({"t": float(t[i]), "from": room, "to": room + 1, "kind": "nueva"})
            room += 1
        prev = e
        rows.append({"t": float(t[i]), "room_id": room, "uncertain": False, "pending_change": False})
    return rows, events
