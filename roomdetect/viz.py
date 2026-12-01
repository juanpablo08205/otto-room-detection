"""Gráfica de línea de tiempo: sala real vs estimada, eventos, movimiento y campo magnético."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def _bands(ax, t, labels, y, palette, uncertain=None):
    keys = [k for k in dict.fromkeys(labels) if k is not None]
    for i in range(len(t) - 1):
        k = labels[i]
        if k is None:
            continue
        hatch = "///" if uncertain is not None and uncertain[i] else None
        ax.barh(y, t[i + 1] - t[i], left=t[i], height=0.8, color=palette.get(k, "#ccc"),
                edgecolor="white" if hatch else None, hatch=hatch, linewidth=0)
    return keys


def plot_timeline(path, t, true_rooms, pred_rows, events, mapping, moving=None,
                  cam_valid=None, mag=None, door_times=None, true_changes=None, title=""):
    pred_named = []
    for r in pred_rows:
        rid = r["room_id"]
        pred_named.append(None if rid is None else mapping.get(rid, f"nueva #{rid}"))
    names = [k for k in dict.fromkeys(list(true_rooms) + pred_named) if k is not None]
    cmap = plt.get_cmap("tab20")
    palette = {n: cmap(i % 20) for i, n in enumerate(names)}

    nrows = 2 + (mag is not None)
    fig, axes = plt.subplots(nrows, 1, figsize=(13, 2.2 * nrows + 0.6), sharex=True,
                             gridspec_kw={"height_ratios": [2, 1] + ([1.4] if mag is not None else [])})
    ax = axes[0]
    _bands(ax, t, list(true_rooms), 1, palette)
    _bands(ax, t, pred_named, 0, palette, uncertain=[r["uncertain"] for r in pred_rows])
    for e in events:
        if e["kind"] != "inicio":
            ax.axvline(e["t"], color="k", lw=0.8, ls="--")
    ax.set_yticks([0, 1], ["estimada", "real"])
    handles = [plt.Rectangle((0, 0), 1, 1, color=palette[n]) for n in names]
    nrow_leg = int(np.ceil(len(names) / 10))
    ax.legend(handles, names, ncol=min(len(names), 10), fontsize=7, loc="lower center",
              bbox_to_anchor=(0.5, 1.02), frameon=False)
    ax.set_title(title, fontsize=10, pad=12 + 13 * nrow_leg)

    ax = axes[1]
    if moving is not None:
        ax.fill_between(t, 0, np.asarray(moving, float), step="post", alpha=0.4, label="caminando")
    if cam_valid is not None:
        ax.fill_between(t, 0, 1 - np.asarray(cam_valid, float), step="post", alpha=0.4,
                        color="gray", label="sin cámara")
    ax.set_yticks([])
    ax.legend(fontsize=7, loc="upper right")

    if mag is not None:
        ax = axes[2]
        tm, anom = mag
        ax.plot(tm, anom, lw=0.6, color="tab:purple", label="anomalía |B|")
        if door_times is not None:
            for x in door_times:
                ax.axvline(x, color="tab:purple", lw=1, alpha=0.7)
        if true_changes is not None:
            for x in true_changes:
                ax.axvline(x, color="k", lw=1, ls=":")
        ax.legend(fontsize=7, loc="upper right")
        ax.set_ylabel("µT", fontsize=8)
    axes[-1].set_xlabel("tiempo del video (s)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
