#!/usr/bin/env python3
"""Grafos e gráficos da ablação das regras entre células no RIC real (pré-registro 13, parte B).

Vazão e atraso vêm do JSON da análise registrada; conflitos, do grafo de conhecimento que cada execução deixou no SDL
(``ric/kg.json``); a linha do tempo, de ``raw/rdl_kpi_timeseries.csv``. O roteiro para se os dados deixarem de
sustentar o que a figura diz.

    python3 scripts/figuras_ablacao_ric_real.py [pasta das execuções]
"""
import collections
import csv
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import figuras_ablacao_conhecimento as base
from figuras_ablacao_conhecimento import (
    BLUE,
    GRAY,
    INK,
    MUTED,
    ORANGE,
    PALE_BLUE,
    PALE_ORANGE,
    YELLOW,
    arrow,
    box,
    br,
    cell,
    percent,
    plt,
    save,
)

ANALYSIS = ROOT / "reports/avaliacao/ablacao_conhecimento_ric_real_20261223.json"
SCENARIOS, SEEDS = ("G2", "S13", "S11"), range(18001, 18006)
WORD = {**base.WORD, "0": ("=", "igual", MUTED)}
STEP_S = 0.1


def outcome(rows, scenario, key, higher_is_better):
    """(sementes, média B3, média B3C, variação %, sinal): melhorou ou piorou só se as cinco sementes concordam."""
    v = {a: [r[key] for r in sorted(rows, key=lambda r: r["semente"]) if (r["cenario"], r["braco"]) == (scenario, a)] for a in ("B3", "B3C")}
    if any(len(x) != 5 for x in v.values()):
        raise SystemExit(f"{scenario}: faltam sementes na análise")
    signs = {(a > b) - (a < b) for a, b in zip(v["B3"], v["B3C"])}
    sign = "0" if signs == {0} else "=" if len(signs) > 1 else ("+" if (signs == {1}) == higher_is_better else "-")
    a, b = statistics.mean(v["B3"]), statistics.mean(v["B3C"])
    return v, a, b, 100 * (a - b) / b, sign


def series(runs, scenario, arm, seed):
    """Vazão somada das células em cada intervalo de 0,1 s; intervalo sem pacote vale zero."""
    out = collections.defaultdict(float)
    with open(runs / f"pr13b_{scenario}_{arm}_seed{seed}/raw/rdl_kpi_timeseries.csv", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out[round(float(row["t_end_s"]) / STEP_S)] += float(row["throughput_mbps"])
    return out


def rule_counts(runs, scenario):
    """Conflitos entre células gravados no grafo de conhecimento do B3, por regra e semente."""
    out = collections.defaultdict(dict)
    for seed in SEEDS:
        graph = json.loads((runs / f"pr13b_{scenario}_B3_seed{seed}/ric/kg.json").read_text(encoding="utf-8"))
        for node in graph["nodes"]:
            found = re.search(r"Inter-cell conflict (\w+)", node.get("description") or "")
            if found:
                out[found[1]][seed] = out[found[1]].get(seed, 0) + 1
    return dict(out)


def first_difference(runs, rows, seed):
    """(instante em que a rede difere entre os braços, instante da primeira decisão diferente), no S11."""
    files = [list(csv.reader((runs / f"pr13b_S11_{a}_seed{seed}/raw/rdl_kpi_timeseries.csv").read_text(encoding="utf-8").splitlines())) for a in ("B3", "B3C")]
    network = next(float(a[0]) for a, b in zip(*files) if a != b)
    with_rules, without = ({int(t): v for t, v in r["decisoes"].items() if v} for a in ("B3", "B3C") for r in rows
                           if (r["cenario"], r["braco"], r["semente"]) == ("S11", a, seed))
    windows = sorted(set(with_rules) | set(without))
    return network, next(t for t in windows if with_rules.get(t) != without.get(t)) / 1000, windows[0] / 1000


def draw_results(results):
    fig, axes = plt.subplots(1, 2, figsize=(17, 5.9))
    for k, (ax, name, unit) in enumerate(zip(axes, ("Vazão: maior é melhor", "Atraso: menor é melhor"), ("Mb/s", "ms"))):
        for i, s in enumerate(SCENARIOS):
            y = (len(SCENARIOS) - 1 - i) * 1.5
            seeds, on, off, pct, sign = results[s][k]
            top = max(seeds["B3"] + seeds["B3C"])
            mark, word, color = WORD[sign]
            for dy, value, values, fill in ((0.27, off, seeds["B3C"], GRAY), (-0.27, on, seeds["B3"], BLUE)):
                ax.barh(y + dy, value / top, height=0.48, color=fill, zorder=2)
                ax.plot([min(values) / top, max(values) / top], [y + dy] * 2, color=INK, lw=1.6, zorder=3)
                ax.text(1.04, y + dy, f"{br(value)} {unit}", va="center", fontsize=13, color=INK if dy < 0 else MUTED,
                        fontweight="bold" if dy < 0 else "normal")
            ax.text(1.36, y + 0.2, f"{mark} {word}", va="center", fontsize=14, fontweight="bold", color=color)
            ax.text(1.36, y - 0.24, "0,0 %" if sign == "0" else percent(pct), va="center", fontsize=13, color=color)
            if k == 0:
                ax.text(-0.04, y, s, ha="right", va="center", fontsize=17, fontweight="bold")
            if i:
                ax.plot([0, 1.68], [y + 0.75] * 2, color="#e6e6e6", lw=1)
        ax.set(xlim=(-0.02, 1.7), ylim=(-0.75, (len(SCENARIOS) - 1) * 1.5 + 0.75))
        ax.set_title(name, fontsize=17, fontweight="bold", loc="left", pad=12)
        ax.axis("off")
    fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, fc=GRAY, label="sem a regra"), plt.Rectangle((0, 0), 1, 1, fc=BLUE, label="com a regra"),
                        plt.Line2D([], [], color=INK, lw=1.6, label="menor e maior das 5 sementes")],
               loc="lower center", ncol=3, frameon=False, fontsize=13)
    fig.subplots_adjust(left=0.05, right=0.99, top=0.9, bottom=0.11, wspace=0.05)
    save(fig, "ablacao_ric_real_resultados")


def draw_conflict(runs, seeds):
    """G2: os dois pedidos, a decisão sem e com a regra, e o que a rede fez em seguida."""
    fig = plt.figure(figsize=(17, 11.5))
    grid = fig.add_gridspec(2, 3, height_ratios=(1, 1.15), left=0.05, right=0.985, top=0.9, bottom=0.08, hspace=0.2, wspace=0.06)
    scenes = [("1. Os dois pedidos", ("on", "on"), (0, 3), "", INK), ("2. Sem a regra", ("off", "on"), (3, 0), "os dois passam: os usuários\nvão para a célula desligada", ORANGE),
              ("3. Com a regra", ("on", "on"), (0, 3), "os dois são recusados:\nos usuários ficam onde estão", BLUE)]
    for i, (title, states, users, note, color) in enumerate(scenes):
        ax = fig.add_subplot(grid[0, i])
        for x, name, state, n in ((0, "célula A", states[0], users[0]), (2.4, "célula B", states[1], users[1])):
            cell(ax, x, name, state, n)
        if i == 0:
            box(ax, (0.02, 1.12), "EnergySaver pede:\ndesligar a célula A", PALE_ORANGE, ORANGE, 11.5)
            box(ax, (2.38, 1.12), "Traffic Steering pede:\ndevolver os usuários", PALE_BLUE, BLUE, 11.5)
        if i < 2:
            arrow(ax, (1.82, 0.0), (0.58, 0.0), ORANGE if i else BLUE, 2.6)
        ax.text(1.2, -1.4, note, ha="center", va="center", fontsize=13, color=color, fontweight="bold", linespacing=1.3)
        ax.set(xlim=(-0.95, 3.35), ylim=(-1.75, 1.75), aspect="equal")
        ax.axis("off")
        p = ax.get_position()
        fig.text((p.x0 + p.x1) / 2, 0.95, title, ha="center", fontsize=17, fontweight="bold", color="white",
                 bbox={"boxstyle": "round,pad=0.4", "fc": "#3d3d3d", "ec": "none"})
    ax = fig.add_subplot(grid[1, :])
    ticks = range(45, 101)
    for arm, color in (("B3C", ORANGE), ("B3", BLUE)):
        data = [series(runs, "G2", arm, s) for s in seeds]
        # Média móvel de 0,2 s: os pacotes chegam em grupos alternados de 20 e 24 por intervalo de 0,1 s
        mean = [statistics.mean((d.get(t, 0) + d.get(t - 1, 0)) / 2 for d in data) for t in ticks]
        ax.plot([t * STEP_S for t in ticks], mean, color=color, lw=3)
        if arm == "B3C" and min(mean) > 0.5:
            raise SystemExit("G2: a vazão sem a regra não cai mais como a figura diz")
    ax.axvline(5.4, color=MUTED, lw=1.4, ls="--")
    ax.text(5.36, 0.55, "conflito\naos 5,4 s", ha="right", fontsize=13, color=MUTED, linespacing=1.3)
    ax.text(6.6, 1.9, "com a regra", fontsize=15, fontweight="bold", color=BLUE)
    ax.text(6.9, 0.55, "sem a regra", fontsize=15, fontweight="bold", color=ORANGE)
    ax.set(xlim=(4.5, 10), ylim=(0, 2.1), xlabel="tempo de simulação (s)", ylabel="vazão da rede (Mb/s)")
    ax.set_yticks([0, 0.5, 1, 1.5, 2])
    ax.yaxis.set_major_formatter(lambda v, _: br(v))
    ax.tick_params(labelsize=13)
    ax.xaxis.label.set_size(14)
    ax.yaxis.label.set_size(14)
    ax.set_title("O que a rede fez depois", fontsize=17, fontweight="bold", loc="left", pad=10)
    ax.grid(axis="y", color="#e6e6e6")
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    save(fig, "ablacao_ric_real_conflito_g2")


def draw_knowledge(counts):
    lanes = [("HANDOVER_INTO_REDUCED_CELL", "para onde vão os usuários\n+\nqual célula vai ser desligada", "Não desligar a célula\nque recebe os usuários", "recusa desligar"),
             ("HANDOVER_PING_PONG", "para onde foram os usuários\n+\nquem quer levá-los de volta", "Não desfazer a mudança\nde outra xApp", "recusa a volta")]
    if set().union(*counts.values()) != {rule for rule, *_ in lanes} or counts["S13"] or counts["S11"]:
        raise SystemExit(f"regras diferentes das da figura: {counts}")
    fig, ax = plt.subplots(figsize=(17, 5.6))
    xs, widths = (1.75, 5.75, 9.6, 13.4), (3.1, 3.1, 2.8, 3.3)
    for x, text in zip(xs, ("A RDL sabe", "Regra", "Decisão", "Onde agiu")):
        box(ax, (x, 4.65), text, "#3d3d3d", "#3d3d3d", 16, True, "white")
    for y, (rule, knows, says, decides) in zip((3.1, 1.0), lanes):
        by_seed = counts["G2"][rule]
        where = f"G2, em {len(by_seed)} de 5 execuções\n{sum(by_seed.values())} conflitos no total"
        for i, (x, w, text) in enumerate(zip(xs, widths, (knows, says, decides, where))):
            box(ax, (x, y), text, (PALE_BLUE, YELLOW, PALE_BLUE, "white")[i], (BLUE, "#8a6d00", BLUE, "#777777")[i], 13.5, i == 1, INK, w, 1.45)
            if i:
                arrow(ax, (xs[i - 1] + widths[i - 1] / 2 + 0.06, y), (x - w / 2 - 0.06, y), MUTED, 2.4)
    ax.set(xlim=(0, 15.4), ylim=(0.1, 5.1))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "ablacao_ric_real_conhecimento_usado")


def draw_divergence(points):
    """S11: a rede já difere entre os braços antes da primeira decisão diferente."""
    fig, ax = plt.subplots(figsize=(17, 5.6))
    for i, (seed, (network, decision, _)) in enumerate(points.items()):
        y = len(points) - 1 - i
        ax.plot([0, 30], [y, y], color="#e6e6e6", lw=2, zorder=1)
        ax.plot([network, decision], [y, y], color=GRAY, lw=6, zorder=2, solid_capstyle="round")
        for x, color, marker, side, dy in ((network, INK, "o", "right", 0), (decision, ORANGE, "D", "left", 0)):
            ax.scatter(x, y, s=170, color=color, marker=marker, zorder=3, edgecolor="white", lw=2)
            ax.text(x + (0.45 if side == "left" else -0.45), y + dy, f"{br(x)} s", ha=side, va="center", fontsize=13, color=color if color != INK else INK, fontweight="bold")
        ax.text(-1.9, y, str(seed), ha="right", va="center", fontsize=15, fontweight="bold")
    ax.set(xlim=(-2, 30), ylim=(-0.6, len(points) - 0.4), xlabel="tempo de simulação (s)")
    ax.xaxis.label.set_size(14)
    ax.tick_params(labelsize=13)
    ax.set_yticks([])
    ax.set_xticks(range(0, 31, 5))
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    fig.legend(handles=[plt.Line2D([], [], color=INK, marker="o", ls="", ms=12, label="a rede já é diferente entre os dois braços"),
                        plt.Line2D([], [], color=ORANGE, marker="D", ls="", ms=11, label="primeira decisão diferente da RDL")],
               loc="upper center", ncol=2, frameon=False, fontsize=14)
    fig.subplots_adjust(left=0.07, right=0.985, top=0.88, bottom=0.14)
    save(fig, "ablacao_ric_real_divergencia_s11")


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/runs"
    rows = json.loads(ANALYSIS.read_text(encoding="utf-8"))["execucoes"]
    res = {s: (outcome(rows, s, "thp_conflict", True), outcome(rows, s, "delay_conflict_ms", False)) for s in SCENARIOS}
    rules = {s: rule_counts(folder, s) for s in SCENARIOS}
    acted = sorted(set().union(*(set(x) for x in rules["G2"].values())))
    points = {s: first_difference(folder, rows, s) for s in SEEDS}
    if any(network >= decision for network, decision, _ in points.values()):
        raise SystemExit("S11: em alguma semente a decisão difere antes da rede")
    draw_results(res)
    draw_conflict(folder, acted)
    draw_knowledge(rules)
    draw_divergence(points)
    print(rules, acted, points)
    for s in SCENARIOS:
        print(s, [f"{br(r[1])}/{br(r[2])} {br(r[3])}% {r[4]}" for r in res[s]])
