import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from roomdetect import evaluate as ev  # noqa: E402
from roomdetect.io import load_config  # noqa: E402
from roomdetect.segmenter import OnlineRoomSegmenter  # noqa: E402
from roomdetect.sensors import altitude_on_grid, detect_shake  # noqa: E402


def test_match_events_tolerance_and_latency():
    m = ev.match_events([10.5, 30.0, 50.0], [10.0, 40.0], tol=3.0, confirmed=[13.0, 31.0, 52.0])
    assert (m["tp"], m["fp"], m["fn"]) == (1, 2, 1)
    assert m["latency_median_s"] == 3.0


def test_hungarian_penalizes_oversegmentation():
    true = ["A"] * 4 + ["B"] * 4
    pred = [1, 1, 2, 2, 3, 3, 3, 3]          # A partida en dos ids
    a = ev.matched_accuracy(pred, [False] * 8, true)
    assert a["accuracy_when_answered"] == 0.75


def test_pressure_to_altitude_unit_free():
    t = np.arange(0, 10, 0.1)
    for p0 in (1013.25, 101.325):           # hPa o kPa
        p = p0 * np.exp(-np.linspace(0, 4, len(t)) / 8434.0)
        df = pd.DataFrame({"t": t, "pressure": p})
        alt = altitude_on_grid(df, np.array([0.0, 9.9]), 0.0)
        assert abs(alt[1] - 4.0) < 0.05


def test_shake_detection():
    t = np.arange(0, 20, 0.02)
    x = np.random.default_rng(0).normal(scale=0.05, size=len(t))
    burst = np.abs(t - 7.0) < 0.25
    x[burst] += 12 * np.sin(2 * np.pi * 8 * t[burst])
    df = pd.DataFrame({"t": t, "x": x, "y": 0 * t, "z": 0 * t})
    assert abs(detect_shake(df) - 7.0) < 0.2


def _unit(v):
    return v / np.linalg.norm(v)


def test_stationary_turn_is_not_a_room_change():
    cfg = load_config(ROOT / "config.yaml")
    rng = np.random.default_rng(1)
    wall_a, wall_b = _unit(rng.normal(size=32)), _unit(rng.normal(size=32))
    seg = OnlineRoomSegmenter(cfg)
    for i in range(40):                     # quieto, gira de pared A a pared B
        e = wall_a if i < 20 else wall_b
        seg.step(i * 0.5, _unit(e + rng.normal(scale=0.03, size=32)), moving=False)
    assert len(seg.rooms) == 1


def test_walking_into_different_room_is_detected():
    cfg = load_config(ROOT / "config.yaml")
    rng = np.random.default_rng(2)
    room1, room2 = _unit(rng.normal(size=32)), _unit(rng.normal(size=32))
    seg = OnlineRoomSegmenter(cfg)
    for i in range(60):
        e = room1 if i < 30 else room2
        seg.step(i * 0.5, _unit(e + rng.normal(scale=0.03, size=32)), moving=True)
    kinds = [e["kind"] for e in seg.events]
    assert kinds == ["inicio", "nueva"]


def test_end_to_end_synthetic(tmp_path):
    walk = tmp_path / "sint"
    subprocess.run([sys.executable, "scripts/make_synthetic.py", str(walk)], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "scripts/run_pipeline.py", str(walk), "--out", str(tmp_path / "res")],
                   cwd=ROOT, check=True)
    import json
    m = json.load(open(tmp_path / "res" / "sint" / "metrics.json"))
    # la propuesta debe ser mejor que la línea base sin memoria
    assert m["segmentador"]["accuracy_when_answered"] > m["base_sin_memoria"]["accuracy_when_answered"]
    assert m["segmentador"]["fp"] < m["base_sin_memoria"]["fp"]
