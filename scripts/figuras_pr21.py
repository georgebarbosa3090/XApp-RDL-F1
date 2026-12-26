#!/usr/bin/env python3
"""Grafos e gráficos das dependências medidas para o B3L (pré-registro 21), só com os dois JSON das análises.

    python3 scripts/figuras_pr21.py
"""
import json
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from figuras_ablacao_conhecimento import (
    BLUE,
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

from src.core.perception import Perception

MEASURED = json.loads((ROOT / "reports/avaliacao/rdl_n1_pr21_dependencias_20261224.json").read_text(encoding="utf-8"))
DECISIONS = json.loads((ROOT / "reports/avaliacao/rdl_n1_pr21_decisoes_20261224.json").read_text(encoding="utf-8"))
KPIS = (("vazao", "DRB.UEThpDl", "vazão"), ("prb", "RRU.PrbUsedDl", "uso de PRB"), ("atraso", "DRB.RlcSduDelayDl", "atraso"),
        ("sinr", "L1M.DL-sinr", "SINR"))
PARAMETERS = (("PRB_QUOTA", "cota de PRB\n(156 controles)"), ("TX_POWER", "potência\n(61 controles)"),
              ("HANDOVER", "handover\n(50 controles)"))
LOADS = (("S8", "S8: as duas\nfatias cheias"), ("S8Dx04", "S8D: 3 UEs eMBB\nseparados"), ("S8Cx04", "S8C: 3 UEs eMBB\nno mesmo ponto"), ("S8Bx04", "S8B: URLLC a\n1/3 da carga"))


def passed(parameter, kpi, neighbour=False):
    return [k for k, d in MEASURED["dependencias"].items() if d["resultado"] == "passa" and k.startswith(f"{parameter} | ")
            and k.endswith(f" | {kpi}") and (" | vizinha | " in k) == neighbour]


def draw_graph():
    fixed = Perception().kpi_dependency_graph
    fig, ax = plt.subplots(figsize=(15, 8.4))
    py = {p: y for (p, _), y in zip(PARAMETERS, (5.6, 3.3, 1.0))}
    ky = {k: y for (k, *_), y in zip(KPIS, (6.0, 4.3, 2.6, 0.9))}
    for p, _ in PARAMETERS:
        for k, name, _ in KPIS:
            table, data = name in fixed[p], bool(passed(p, k))
            if not (table or data):
                continue
            color, style, width = (BLUE, "-", 4) if table and data else (ORANGE, "-", 4) if data else ("#a8a8a8", (0, (4, 3)), 2.4)
            ax.plot([4.2, 9.8], [py[p], ky[k]], color=color, ls=style, lw=width, zorder=1, solid_capstyle="round")
    for p, label in PARAMETERS:
        box(ax, (2.6, py[p]), label, PALE_BLUE, BLUE, 15, True, width=3.2)
    for k, _, label in KPIS:
        box(ax, (11.2, ky[k]), label, YELLOW, "#8a6d00", 15, True, width=2.8)
    if [p for p, _ in PARAMETERS for k, *_ in KPIS if passed(p, k, True)] != ["HANDOVER"]:
        raise SystemExit("a dependência na vizinha não é só a do handover")
    ax.text(7.0, -0.55, "O handover também muda o SINR de quem já estava na célula vizinha: +21 dB no S11, +13 dB no G2 (medianas).",
            ha="center", fontsize=14)
    ax.legend(handles=[plt.Line2D([], [], color=BLUE, lw=4, label="estava na tabela e a medida confirma"),
                       plt.Line2D([], [], color=ORANGE, lw=4, label="a medida acrescenta"),
                       plt.Line2D([], [], color="#a8a8a8", lw=2.4, ls=(0, (4, 3)), label="estava na tabela e a medida não confirma")],
              loc="upper center", bbox_to_anchor=(0.5, 1.09), ncol=3, frameon=False, fontsize=13.5)
    ax.set(xlim=(0.6, 13.0), ylim=(-0.9, 6.9))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr21_dependencias")


def draw_loads():
    fig, axes = plt.subplots(1, 2, figsize=(15, 6), sharey=True)
    for ax, group, title in zip(axes, ("fatia_1", "fatia_2"), ("eMBB (a fatia do teto)", "URLLC (a outra fatia)")):
        for i, (s, label) in enumerate(LOADS):
            v = [m["sinal"] * m["delta"] for m in MEASURED["medidas"]
                 if (m["parametro"], m["grupo"], m["kpi"], m["cenario"]) == ("PRB_QUOTA", group, "vazao", s)]
            y, m = len(LOADS) - 1 - i, median(v)
            color = BLUE if m > 0.5 else ORANGE if m < -0.5 else "#b5b5b5"
            ax.barh(y, m, height=0.55, color=color, zorder=2)
            text = br(m, 1) if abs(m) > 0.5 else "não muda"
            ax.text(m + (1.5 if m >= -0.5 else -1.5), y, text, va="center", ha="left" if m >= -0.5 else "right", fontsize=15, fontweight="bold")
            if ax is axes[0]:
                ax.text(-52, y, label, va="center", ha="right", fontsize=14)
        ax.axvline(0, color="#888888", lw=1.2)
        ax.set(xlim=(-50, 72), yticks=[])
        ax.set_title(title, fontsize=16, fontweight="bold")
        ax.set_xlabel("mudança na vazão quando o teto da eMBB sobe (Mb/s, mediana)", fontsize=12.5)
        for side in ("top", "left", "right"):
            ax.spines[side].set_visible(False)
    fig.subplots_adjust(left=0.13, right=0.99, top=0.92, bottom=0.12, wspace=0.05)
    save(fig, "pr21_cota_por_carga")


def draw_decisions():
    rows = DECISIONS["execucoes"]
    if DECISIONS["resumo"]["nao_repetem"] or any(r["janelas_com_outra_decisao"] for r in rows):
        raise SystemExit("alguma execução não repete o gravado, ou alguma decisão mudou")
    old, new, windows = (sum(r[k] for r in rows) for k in ("conflitos_b3", "conflitos_b3l", "janelas_com_proposta"))
    fig, ax = plt.subplots(figsize=(17, 5.2))
    box(ax, (2.1, 2.0), f"{len(rows)} execuções da RDL-N1\n{windows} janelas com pedido", "white", "#777777", 14, True, width=3.7)
    box(ax, (7.2, 3.2), f"tabela fixa (B3)\n{old} conflitos detectados", PALE_BLUE, BLUE, 14, width=3.9)
    box(ax, (7.2, 0.8), f"tabela medida (B3L)\n{new} conflitos detectados", PALE_ORANGE, ORANGE, 14, width=3.9)
    box(ax, (12.9, 2.0), "mesma decisão\nem todas as janelas", YELLOW, "#8a6d00", 15, True, width=3.9)
    for a, b in (((4.0, 2.3), (5.2, 2.9)), ((4.0, 1.7), (5.2, 1.1)), ((9.2, 2.9), (10.9, 2.3)), ((9.2, 1.1), (10.9, 1.7))):
        arrow(ax, a, b, MUTED, 2.4)
    ax.set(xlim=(0, 15.1), ylim=(-0.1, 4.1))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr21_decisoes")
    print("conflitos", old, new, "janelas", windows)


if __name__ == "__main__":
    draw_graph()
    draw_loads()
    draw_decisions()
