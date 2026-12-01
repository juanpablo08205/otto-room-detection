"""Segmentador de salas EN LÍNEA y SIN MAPA PREVIO.

Idea: cada sala que el usuario visita se representa como una "galería" de embeddings
(las vistas que ya vimos de ella). En cada instante:

1. Si el frame se parece a la galería de la sala actual -> seguimos en ella (y, si el
   usuario está quieto o el parecido es muy alto, la vista se agrega a la galería).
2. Si NO se parece pero el usuario está quieto -> probablemente giró y ve una pared
   nueva de la misma sala: la añadimos a la galería, con retraso (commit_lag_s), para
   poder descartarla si resulta que sí cambió de sala.
3. Si no se parece y hubo movimiento -> abrimos un CANDIDATO a cambio. Solo se acepta si
   la evidencia se sostiene `confirm_seconds` (histéresis temporal). Al aceptarlo:
     - si se sigue pareciendo lo suficiente a la sala actual (tau_stay) -> sin cambio
       (caminó dentro de la sala y vio paredes nuevas)
     - si se parece a una sala ya visitada -> "revisita" (sala k)
     - si no -> "sala nueva" (se numera)
4. Sin cámara (teléfono en el bolsillo): se conserva la sala, pero si el usuario camina
   más de `uncertain_after_moving_s` la salida pasa a "incierta". Al volver la cámara se
   re-adquiere con una confirmación más corta.
5. El barómetro (cambio de piso) fuerza a re-evaluar aunque el frame se parezca.
6. Si hay un pico magnético (candidato a puerta) durante el candidato, el prior de
   "quedarse" se vuelve exigente: ayuda a separar salas parecidas.

Nombres: el OCR vota por un nombre para la sala (patrón "Sala 12" o vocabulario de nombres
oficiales). Los votos pesan más si el texto es grande (letrero cercano) y menos si el
usuario va caminando (los letreros de la puerta suelen ser de la sala SIGUIENTE). Los
textos vistos durante un candidato a cambio votan por la sala en la que termina.
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Room:
    id: int
    gallery: list = field(default_factory=list)
    name_votes: Counter = field(default_factory=Counter)
    altitude: float | None = None

    def sim(self, e: np.ndarray, k: int) -> float:
        if not self.gallery:
            return -1.0
        g = np.asarray(self.gallery)
        s = g @ e
        k = min(k, len(s))
        return float(np.sort(s)[-k:].mean())

    def add(self, e: np.ndarray, max_size: int) -> None:
        self.gallery.append(e)
        if len(self.gallery) > max_size:  # conservar diversidad: quitar la vista más redundante
            g = np.asarray(self.gallery)
            sims = g @ g.T
            np.fill_diagonal(sims, -1)
            self.gallery.pop(int(np.argmax(sims.max(axis=1))))


def _norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s.lower()).strip()


class OnlineRoomSegmenter:
    def __init__(self, cfg: dict, use_motion_gate: bool = True):
        c = cfg["segmenter"]
        self.k = c["gallery_topk"]
        self.tau_same = c["tau_same"]
        self.tau_revisit = c["tau_revisit"]
        self.tau_add = c.get("tau_add_moving", 0.9)
        self.tau_stay = c.get("tau_stay", 0.5)
        self.stay_margin = c.get("stay_margin", 0.05)
        self.commit_lag = c.get("commit_lag_s", c["confirm_seconds"])
        self.confirm_s = c["confirm_seconds"]
        self.motion_win = c["motion_window_s"]
        self.uncertain_after = c["uncertain_after_moving_s"]
        self.floor_m = c["floor_change_m"]
        self.max_gallery = c["max_gallery"]
        self.min_votes = c["min_name_votes"]
        self.use_motion_gate = use_motion_gate
        o = cfg.get("ocr", {})
        self.room_re = re.compile(o.get("room_regex", r"\bsala\s*([0-9]+)\b"), re.I)
        self.vocab = [_norm_text(v) for v in o.get("vocabulary", []) or []]
        self.vocab_raw = list(o.get("vocabulary", []) or [])
        self.vocab_cutoff = o.get("vocab_cutoff", 0.8)

        self.rooms: list[Room] = []
        self.current: Room | None = None
        self.candidate: list[tuple[float, np.ndarray]] = []
        self.cand_texts: list[list[dict]] = []
        self.pending_adds: list[tuple[float, np.ndarray]] = []
        self.cand_door = False
        self.last_motion_t = -np.inf
        self.blind_motion_s = 0.0
        self.reacquire = False
        self.prev_t: float | None = None
        self.events: list[dict] = []

    # ------------------------------------------------------------------ helpers
    def _new_room(self, embs, alt) -> Room:
        r = Room(id=len(self.rooms) + 1, altitude=alt)
        for e in embs:
            r.add(e, self.max_gallery)
        self.rooms.append(r)
        return r

    def _commit_pending(self, t: float) -> None:
        if self.candidate:
            return
        keep = []
        for tp, e in self.pending_adds:
            if t - tp >= self.commit_lag:
                self.current.add(e, self.max_gallery)
            else:
                keep.append((tp, e))
        self.pending_adds = keep

    def room_name(self, r: Room | None) -> str | None:
        if r is None or not r.name_votes:
            return None
        name, votes = r.name_votes.most_common(1)[0]
        return name if votes >= self.min_votes else None

    def _ocr_vote(self, texts: list[dict], room: Room | None = None, scale: float = 1.0) -> None:
        room = room or self.current
        if room is None:
            return
        for tx in texts:
            raw = tx.get("text", "")
            w = scale * tx.get("conf", 1.0) * (1.0 + 10.0 * tx.get("h", 0.05))
            norm = _norm_text(raw)
            if self.vocab:
                m = difflib.get_close_matches(norm, self.vocab, n=1, cutoff=self.vocab_cutoff)
                if m:
                    room.name_votes[self.vocab_raw[self.vocab.index(m[0])]] += w
                    continue
            mm = self.room_re.search(norm)
            if mm:
                room.name_votes[f"Sala {mm.group(mm.lastindex)}"] += w

    # ------------------------------------------------------------------ main step
    def step(self, t: float, emb: np.ndarray | None, moving: bool, alt: float | None = None,
             texts: list[dict] | None = None, door: bool = False) -> dict:
        dt = 0.0 if self.prev_t is None else t - self.prev_t
        self.prev_t = t
        if moving or not self.use_motion_gate:
            self.last_motion_t = t
        recently_moving = (t - self.last_motion_t) <= self.motion_win

        # --- primer frame con cámara: crear sala 1
        if self.current is None:
            if emb is None:
                return self._out(t, uncertain=True)
            self.current = self._new_room([emb], alt)
            self.events.append({"t": t, "from": None, "to": 1, "kind": "inicio"})
            return self._out(t)

        floor_changed = (alt is not None and self.current.altitude is not None
                         and abs(alt - self.current.altitude) > self.floor_m)

        # --- sin cámara (bolsillo)
        if emb is None:
            if moving:
                self.blind_motion_s += dt
            if self.blind_motion_s >= self.uncertain_after or floor_changed:
                self.reacquire = True
            self.candidate.clear()
            self.cand_texts.clear()
            self.cand_door = False
            return self._out(t, uncertain=self.reacquire)

        self.blind_motion_s = 0.0
        sim_cur = self.current.sim(emb, self.k)

        if sim_cur >= self.tau_same and not floor_changed:
            # Anti-deriva: caminando, las vistas nuevas entran a la galería CON RETRASO
            # (commit_lag_s). Si se agregaran de inmediato, la galería "se arrastra" por la
            # puerta (cada frame mezclado se parece al anterior) y la sala siguiente acaba
            # pareciendo la misma. Con retraso, si en ese lapso se confirma un cambio de sala,
            # esas vistas se descartan.
            if (moving and self.use_motion_gate) and sim_cur < self.tau_add:
                self.pending_adds.append((t, emb))
            else:
                self.current.add(emb, self.max_gallery)
            self._commit_pending(t)
            self.candidate.clear()
            self.cand_texts.clear()
            self.cand_door = False
            self.reacquire = False
            if texts:
                self._ocr_vote(texts, scale=0.3 if (moving and self.use_motion_gate) else 1.0)
            return self._out(t)

        if not recently_moving and not floor_changed and not self.reacquire:
            # quieto + vista distinta = probablemente giró dentro de la misma sala.
            # La vista entra a la galería CON RETRASO (igual que caminando): si el detector
            # de movimiento no vio unos pocos pasos y en realidad cambió de cuarto, la vista
            # se descarta al confirmarse el cambio, en vez de fusionar las dos salas.
            self.pending_adds.append((t, emb))
            self._commit_pending(t)
            self.candidate.clear()
            self.cand_texts.clear()
            self.cand_door = False
            if texts:
                self._ocr_vote(texts)
            return self._out(t)

        # --- candidato a cambio de sala
        self.candidate.append((t, emb))
        self.cand_texts.append(texts or [])
        self.cand_door = self.cand_door or door
        need = self.confirm_s * (0.5 if self.reacquire else 1.0)
        if self.candidate[-1][0] - self.candidate[0][0] < need:
            return self._out(t, uncertain=True, pending=True)

        cand = [e for _, e in self.candidate]
        t0 = self.candidate[0][0]
        prev = self.current
        scores = {r.id: float(np.mean([r.sim(e, self.k) for e in cand])) for r in self.rooms}
        best = max(self.rooms, key=lambda r: scores[r.id])
        best_s = scores[best.id]
        s_prev = scores[prev.id]
        # Prior "quedarse": mientras caminas dentro de una sala ves paredes nuevas que se
        # parecen poco a la galería, pero más a esta sala que a cualquier otra. Si la sala
        # actual es (casi) la mejor y supera tau_stay, no hay cambio.
        # Evidencia de puerta (pico magnético durante el candidato): el prior de "quedarse"
        # se vuelve exigente (tau_same). Esto separa "pared nueva de la misma sala" de
        # "sala parecida al otro lado de una puerta", que por apariencia se confunden.
        tau_stay = self.tau_same if self.cand_door else self.tau_stay
        if (not floor_changed and s_prev >= tau_stay and s_prev >= best_s - self.stay_margin):
            target, kind = prev, "misma"
            self._commit_pending(np.inf)
            for e in cand:
                target.add(e, self.max_gallery)
        elif best is not prev and best_s >= self.tau_revisit:
            target, kind = best, "revisita"
            for e in cand:
                target.add(e, self.max_gallery)
        else:
            target, kind = self._new_room(cand, alt), "nueva"
        if target is not prev:
            self.pending_adds.clear()   # eran vistas de la puerta / transición
            self.events.append({"t": t0, "from": prev.id, "to": target.id, "kind": kind,
                                "confirmed_at": t})
        if alt is not None:
            target.altitude = alt if target.altitude is None else target.altitude
        self.current = target
        for tx in self.cand_texts:
            if tx:
                self._ocr_vote(tx, room=target)
        self.candidate.clear()
        self.cand_texts.clear()
        self.cand_door = False
        self.reacquire = False
        return self._out(t)

    def _out(self, t, uncertain=False, pending=False) -> dict:
        return {
            "t": t,
            "room_id": None if self.current is None else self.current.id,
            "uncertain": bool(uncertain),
            "pending_change": bool(pending),
        }

    def final_names(self) -> dict[int, str | None]:
        return {r.id: self.room_name(r) for r in self.rooms}


def run_segmenter(cfg, t, emb, cam_valid, moving, alt=None, ocr=None, use_motion_gate=True, door=None):
    seg = OnlineRoomSegmenter(cfg, use_motion_gate=use_motion_gate)
    rows = []
    for i in range(len(t)):
        e = emb[i] if cam_valid[i] else None
        a = None if alt is None or np.isnan(alt[i]) else float(alt[i])
        tx = ocr[i] if (ocr is not None and cam_valid[i]) else None
        d = bool(door[i]) if door is not None else False
        rows.append(seg.step(float(t[i]), e, bool(moving[i]), a, tx, d))
    return rows, seg.events, seg.final_names()
