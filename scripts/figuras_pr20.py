#!/usr/bin/env python3
"""Grafo e gráfico da repetição do S11 no RIC real (pré-registro 20).

Os atrasos vêm dos JSON das análises registradas (pré-registros 20 e 13, parte B); pedidos e decisões, do
``raw/closed_loop_log.jsonl`` de cada execução. O roteiro para se os dados deixarem de sustentar o que a figura diz.

    python3 scripts/figuras_pr20.py [pasta das execuções]
"""
import json
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from figuras_ablacao_conhecimento import (
    BLUE,
    GRAY,
    MUTED,
    ORANGE,
    PALE_BLUE,
    PALE_ORANGE,
    YELLOW,
    arrow,
    box,
    br,
    plt,
    save,
)

REPEATED = ROOT / "reports/avaliacao/rdl_n1_pr20_resultado_20261224.json"
PART_B = ROOT / "reports/avaliacao/ablacao_conhecimento_ric_real_20261223.json"
SEEDS = range(18001, 18006)
MARKS = (("pr13b_S11_B3C", "s", GRAY, "sem as regras entre células, 23/12"), ("pr13b_S11_B3", "D", ORANGE, "RDL-N1, 23/12"),
         ("pr20r1_S11_B3", "o", "#8fbbe8", "RDL-N1, repetição 1, 24/12"), ("pr20r2_S11_B3", "o", BLUE, "RDL-N1, repetição 2, 24/12"))


def delays():
    rows = [r for f in (REPEATED, PART_B) for r in json.loads(f.read_text(encoding="utf-8"))["execucoes"]]
    by_run = {r["execucao"]: r["delay_conflict_ms"] for r in rows}
    return {g: [by_run[f"{g}_seed{s}"] for s in SEEDS] for g, *_ in MARKS}


def draw_delay(values):
    fig, ax = plt.subplots(figsize=(15, 7.6))
    lanes = [*map(str, SEEDS), "média"]
    for i, name in enumerate(lanes):
        y = len(lanes) - 1 - i - (0.25 if name == "média" else 0)
        found = [mean(values[g]) if name == "média" else values[g][i] for g, *_ in MARKS]
        ax.plot([min(found), max(found)], [y, y], color="#efefef", lw=34, solid_capstyle="round", zorder=1)
        same = found[2] == found[3]
        for (_, marker, color, _), v, dy in zip(MARKS, found, (0.27, 0.09, -0.09, -0.27)):
            ax.scatter(v, y + dy, marker=marker, s=170, color=color, edgecolor="white", lw=1.6, zorder=3)
        note = "repetições idênticas" if same else f"repetições: {br(abs(found[3] - found[2]), 1)} ms de diferença"
        ax.text(21.0, y, note, va="center", fontsize=13.5, color=MUTED)
        ax.text(6.3, y, name, va="center", ha="right", fontsize=16, fontweight="bold")
    ax.axhline(0.4, color="#bbbbbb", lw=1)
    ax.set(xlim=(6.4, 25.6), ylim=(-0.8, len(lanes) - 0.4), xticks=range(8, 21, 2), yticks=[])
    ax.set_xlabel("atraso médio de 15 a 25 s (ms); menos é melhor", fontsize=14)
    ax.tick_params(labelsize=13)
    for side in ("top", "left", "right"):
        ax.spines[side].set_visible(False)
    fig.legend(handles=[plt.Line2D([], [], marker=m, color=c, ls="", ms=12, label=n) for _, m, c, n in MARKS],
               loc="upper center", ncol=2, frameon=False, fontsize=13.5)
    fig.subplots_adjust(left=0.09, right=0.99, top=0.86, bottom=0.1)
    save(fig, "pr20_atraso_repeticao")


def decisions(runs):
    asked, accepted, stopped = {}, 0, 0
    for s in SEEDS:
        for r in (1, 2):
            for line in (runs / f"pr20r{r}_S11_B3_seed{s}/raw/closed_loop_log.jsonl").read_text(encoding="utf-8").splitlines():
                w = json.loads(line)
                if w["type"] != "window":
                    continue
                for p in w["proposals"]:
                    asked[p["xapp_id"], p["parameter"]] = asked.get((p["xapp_id"], p["parameter"]), 0) + 1
                accepted += len(w["decision"].get("selected") or [])
                stopped += sum(len(w["decision"].get(k) or []) for k in ("resolutions", "rejections"))
    return asked, accepted, stopped


def draw_decisions(asked, accepted, stopped, different):
    if set(asked) != {("traffic_steering", "HANDOVER"), ("load_balancer", "HANDOVER")} or stopped or accepted != sum(asked.values()):
        raise SystemExit("houve conflito, recusa ou outro tipo de pedido: a figura não vale")
    fig, ax = plt.subplots(figsize=(17, 5))
    box(ax, (1.9, 3.1), f"Traffic Steering\n{asked['traffic_steering', 'HANDOVER']} pedidos de handover", PALE_ORANGE, ORANGE, 14, width=3.4)
    box(ax, (1.9, 0.9), f"Load Balancer\n{asked['load_balancer', 'HANDOVER']} pedidos de handover", PALE_BLUE, BLUE, 14, width=3.4)
    box(ax, (6.3, 2.0), "nenhum conflito\nnas 10 execuções", "white", "#777777", 14, True, width=3.0)
    box(ax, (10.4, 2.0), f"RDL-N1 aceita\n{accepted} de {accepted}; nenhuma\nregra entre células age", YELLOW, "#8a6d00", 14, True, width=3.5)
    box(ax, (14.8, 2.0), f"mesmo assim, a rede\nmuda entre repetições\nem {different} de 5 sementes", PALE_ORANGE, ORANGE, 14, True, width=3.4)
    for a, b in (((3.65, 2.8), (4.75, 2.3)), ((3.65, 1.2), (4.75, 1.7)), ((7.85, 2.0), (8.6, 2.0)), ((12.2, 2.0), (13.05, 2.0))):
        arrow(ax, a, b, MUTED, 2.4)
    ax.set(xlim=(0, 16.7), ylim=(0.1, 3.9))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr20_conflitos_s11")


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/runs"
    result = json.loads(REPEATED.read_text(encoding="utf-8"))
    if len(result["execucoes"]) != 15 or result["fora"]:
        raise SystemExit("a análise não tem as 10 execuções válidas e as 5 da parte B")
    v = delays()
    draw_delay(v)
    draw_decisions(*decisions(folder), result["criterio"]["pares_nao_identicos"])
    print({g: round(mean(x), 3) for g, x in v.items()})
