#!/usr/bin/env python3
"""Grafos e gráficos da ablação das regras entre células (pré-registro 13, parte A), com o NetworkX.

Conflitos, propostas e recusas vêm do ``decision_log.json`` das 70 execuções; vazão e atraso, do JSON da análise; as
regras que detectam cada conflito, da própria percepção da RDL, refeita com o catálogo e com a semente fora de cena
(a decisão não depende dela). O roteiro para se as cinco sementes de um cenário não tiverem a mesma decisão.

    python3 scripts/figuras_ablacao_conhecimento.py [pasta das execuções]
"""
import collections
import json
import logging
import statistics
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts" / "certification")]
OUT = ROOT / "docs/figures/04_grafo_conhecimento"
ANALYSIS = ROOT / "reports/avaliacao/ablacao_conhecimento_ns3_20261223.json"
SCENARIOS = ["G2", "S13", "S5", "S11", "S9", "S10", "S4"]
SEEDS = range(18001, 18006)
INK, MUTED, BLUE, ORANGE = "#222222", "#6b6b6b", "#2a78d6", "#eb6834"
FILL = {"xapp": "#f1f1f1", "action": "#dbe9f6", "refused": "#fbe0d6", "conflict": "#fff3cd", "cell": "#ffffff", "rule": "#fff3cd"}
RULE = {"HANDOVER_INTO_REDUCED_CELL": "handover para célula\nque será reduzida",
        "HANDOVER_PING_PONG": "handover de volta\n(ping-pong)",
        "NEIGHBOR_SLEEP": "duas vizinhas\ndesligadas"}
plt.rcParams.update({"svg.hashsalt": "rdl", "font.size": 10, "text.color": INK, "axes.edgecolor": "#bbbbbb",
                     "xtick.color": MUTED, "ytick.color": MUTED})


def br(x, digits=1):
    return f"{x:.{digits}f}".replace(".", ",")


def logs(runs, scenario, arm):
    found = [json.loads((runs / f"nr_{scenario}_{arm}_seed{s}/raw/decision_log.json").read_text(encoding="utf-8")) for s in SEEDS]
    if len({json.dumps([w["selected"] for w in d["windows"]]) for d in found}) != 1:
        raise SystemExit(f"{scenario} {arm}: a decisão muda entre as sementes")
    return found[0]


def conflict_graph(runs, scenario):
    """Grafo dos conflitos entre células de um cenário: xApp -> pedido -> célula, e o conflito que liga os dois pedidos."""
    with_rules, without = logs(runs, scenario, "B3"), logs(runs, scenario, "B3C")
    proposals = {p["id"]: p for p in with_rules["proposals"]}
    conflicts = [r for w in with_rules["windows"] for r in w["resolutions"] if r["conflict_type"] == "INTER_CELL"]
    kinds = lambda i: (proposals[i]["xapp_id"], proposals[i]["gnb"], proposals[i]["parameter"], proposals[i]["value"])
    pairs = {tuple(sorted((kinds(i) for i in r["involved"]), key=lambda k: k[1])) for r in conflicts}
    if len(pairs) != 1:
        raise SystemExit(f"{scenario}: mais de um par em conflito: {pairs}")
    kept, refused = next(iter(pairs))
    lost = sum(kinds(x["action_id"]) == refused and x["reason"] == "LOST_ARBITRATION"
               for w in with_rules["windows"] for x in w["rejections"])
    graph = nx.MultiDiGraph(conflicts=len(conflicts), lost=lost, asked=sum(kinds(i) == refused for i in proposals),
                            passed=sum(kinds(i) == refused for w in without["windows"] for i in w["selected"]),
                            actions=(sum(len(w["selected"]) for w in with_rules["windows"]),
                                     sum(len(w["selected"]) for w in without["windows"])))
    for side, (xapp, gnb, parameter, value) in (("kept", kept), ("refused", refused)):
        graph.add_node(f"{side}:xapp", label=xapp, kind="xapp")
        graph.add_node(f"{side}:action", kind="refused" if side == "refused" else "action", parameter=parameter,
                       label={"HANDOVER": f"handover\nda célula {gnb} para a {value:g}", "CELL_STATE": f"desligar\na célula {gnb}",
                              "TX_POWER": f"baixar a potência da\ncélula {gnb} para {value:g} dBm"}[parameter])
        graph.add_node(f"{side}:cell", label=f"célula {gnb}", kind="cell")
        graph.add_edge(f"{side}:xapp", f"{side}:action", key="PROPOSED")
        graph.add_edge(f"{side}:action", f"{side}:cell", key="TARGETS")
        graph.add_edge("conflict", f"{side}:action", key="INVOLVES")
    graph.nodes["conflict"].update(label="conflito\nentre células", kind="conflict")
    graph.add_edge("kept:cell", "refused:cell", key="MOVES_UES")
    return graph


def detected_rules():
    """Conflitos por regra e por execução, na percepção real, com e sem a lista de vizinhas do cenário."""
    logging.disable(logging.CRITICAL)
    import copy
    import run_conflict_experiment as rce
    from src.core.perception import Perception
    original, count = Perception._detect_inter_cell, collections.Counter()

    def counting(self, *args, **kwargs):
        events = original(self, *args, **kwargs)
        count.update(e.rule for e in events)
        return events
    Perception._detect_inter_cell = counting
    catalog, out = rce.load_catalog(), {}
    bare = copy.deepcopy(catalog)
    try:
        for s in SCENARIOS:
            bare["scenarios"][s].pop("topology", None)
            count.clear()
            full = rce.decide(s, "B3", catalog)[2]
            rules = dict(count)
            out[s] = {"rules": rules, "listed": bool(catalog["scenarios"][s].get("topology")),
                      "same_without_list": rce.decide(s, "B3", bare)[2] == full}
    finally:
        Perception._detect_inter_cell = original
    return out


def outcome(rows, scenario, key, higher_is_better):
    """(média B3, média B3C, variação %, sinal): o sinal só existe se as cinco sementes concordam."""
    v = {a: [r[key] for r in sorted(rows, key=lambda r: r["seed"]) if (r["scenario"], r["baseline"]) == (scenario, a)] for a in ("B3", "B3C")}
    if any(len(x) != 5 for x in v.values()):
        raise SystemExit(f"{scenario}: faltam sementes na análise")
    up = sum(a > b for a, b in zip(v["B3"], v["B3C"]))
    sign = "=" if up not in (0, 5) else ("+" if (up == 5) == higher_is_better else "-")
    a, b = statistics.mean(v["B3"]), statistics.mean(v["B3C"])
    return v, a, b, 100 * (a - b) / b, sign


WORD = {"+": ("▲", "melhor", BLUE), "-": ("▼", "pior", ORANGE), "=": ("–", "varia", MUTED)}


def result_text(name, res):
    mark, word, _ = WORD[res[4]]
    return f"{mark} {name}: {word} ({'+' if res[3] > 0 else '−'}{br(abs(res[3]))} %)"


def box(ax, xy, text, kind, strong=False, size=9.5):
    ax.text(*xy, text, ha="center", va="center", fontsize=size, fontweight="bold" if strong else "normal", zorder=3,
            linespacing=1.25, bbox=dict(boxstyle="round,pad=0.45", fc=FILL[kind], ec="#8a6d00" if kind in ("conflict", "rule") else "#777777", lw=1))


def arrow(ax, a, b, color="#8a8a8a", lw=1.1, text="", style="-|>", dy=0.0, ls="-"):
    ax.annotate("", xy=b, xytext=a, zorder=1, arrowprops=dict(arrowstyle=style, color=color, lw=lw, ls=ls, shrinkA=0, shrinkB=0))
    if text:
        ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + dy, text, ha="center", va="center", fontsize=8.5, color=MUTED, zorder=2,
                bbox=dict(fc="white", ec="none", pad=1))


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.svg", metadata={"Date": None}, facecolor="white")
    fig.savefig(OUT / f"{name}.png", dpi=120, facecolor="white")
    plt.close(fig)


def draw_conflicts(graphs, results):
    fig, axes = plt.subplots(4, 2, figsize=(13, 17.5))
    x = {"kept": 0.0, "refused": 2.0}
    for ax, s in zip(axes.flat, SCENARIOS):
        g = graphs[s]
        for side in x:
            box(ax, (x[side], 3.0), "xApp " + g.nodes[f"{side}:xapp"]["label"], "xapp")
            box(ax, (x[side], 2.0), g.nodes[f"{side}:action"]["label"], g.nodes[f"{side}:action"]["kind"], True)
            box(ax, (x[side], 0.85), g.nodes[f"{side}:cell"]["label"], "cell")
            arrow(ax, (x[side], 2.8), (x[side], 2.32), text="pede")
            arrow(ax, (x[side], 1.68), (x[side], 1.04), text="age sobre")
        box(ax, (1, 2.0), f"{g.nodes['conflict']['label']}\n{g.graph['conflicts']} por execução", "conflict", True, 9)
        arrow(ax, (0.66, 2.0), (0.47, 2.0), "#8a6d00", 1.6)
        arrow(ax, (1.34, 2.0), (1.52, 2.0), "#8a6d00", 1.6)
        both = g.nodes["refused:action"]["parameter"] == "HANDOVER"
        arrow(ax, (0.24, 0.85), (1.76, 0.85), BLUE, 1.6, "usuários vão e voltam" if both else "usuários mudam de célula",
              "<|-|>" if both else "-|>", 0.17)
        ax.text(0, 1.36 - 1.0, "pedido mantido", ha="center", color=BLUE, fontweight="bold", fontsize=9.5)
        ax.text(2, 1.36 - 1.0, f"com a regra: recusado {g.graph['lost']} de {g.graph['asked']}\nsem a regra: passa {g.graph['passed']} de {g.graph['asked']}",
                ha="center", va="center", color=ORANGE, fontweight="bold", fontsize=9.5)
        thp, delay = results[s]
        for dx, name, res in ((0.28, "vazão", thp), (1.75, "atraso", delay)):
            ax.text(dx, -0.2, result_text(name, res), ha="center", va="center", fontsize=10.5, fontweight="bold", color=WORD[res[4]][2])
        ax.plot([-0.55, 2.55], [0.06, 0.06], color="#dddddd", lw=1)
        ax.set_title(s, fontsize=14, fontweight="bold", loc="left", pad=2)
        ax.set(xlim=(-0.62, 2.62), ylim=(-0.4, 3.25))
        ax.axis("off")
    ax = axes.flat[-1]
    ax.axis("off")
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.set_title("Como ler", fontsize=14, fontweight="bold", loc="left", pad=2)
    ax.text(0, 0.93, "1. Duas xApps pedem ações em células diferentes.\n\n"
            "2. A regra liga os dois pedidos: um leva usuários\n    para a célula que o outro quer reduzir, ou os devolve.\n\n"
            "3. A RDL mantém o primeiro e recusa o segundo.\n\n"
            "4. Embaixo, o efeito na rede com a regra (B3)\n    em relação a sem a regra (B3C), na média.\n\n"
            "▲ melhor nas cinco sementes\n▼ pior nas cinco sementes\n– as sementes não concordam", va="top", fontsize=11, linespacing=1.35)
    fig.tight_layout(h_pad=2.2, w_pad=2)
    save(fig, "ablacao_conflitos_por_cenario")


def draw_knowledge(detected, results):
    graph = nx.DiGraph()
    facts = {"destino do handover": ["HANDOVER_INTO_REDUCED_CELL", "HANDOVER_PING_PONG"],
             "desligamento ou\nqueda de potência": ["HANDOVER_INTO_REDUCED_CELL", "NEIGHBOR_SLEEP"],
             "lista de vizinhas": ["NEIGHBOR_SLEEP"]}
    for fact, rules in facts.items():
        for r in rules:
            graph.add_edge(fact, r)
    order = ["G2", "S13", "S9", "S10", "S4", "S5", "S11"]
    for s in order:
        for r, n in detected[s]["rules"].items():
            graph.add_edge(r, s, n=n)
    fig, ax = plt.subplots(figsize=(13, 7.2))
    pos = {"destino do handover": (0, 2.2), "desligamento ou\nqueda de potência": (0, 4.2), "lista de vizinhas": (0, 6.0),
           "NEIGHBOR_SLEEP": (1.35, 6.0), "HANDOVER_INTO_REDUCED_CELL": (1.35, 3.8), "HANDOVER_PING_PONG": (1.35, 0.9),
           **{s: (2.7, 6.2 - i) for i, s in enumerate(order)}}
    for a, b, d in graph.edges(data=True):
        extra = "NEIGHBOR_SLEEP" in (a, b)
        start, end = (pos[a][0] + (0.3 if a in facts else 0.33), pos[a][1]), (pos[b][0] - (0.33 if b in RULE else 0.13), pos[b][1])
        ax.plot([start[0], end[0]], [start[1], end[1]], color="#a0a0a0" if extra else "#8a6d00", lw=1.2 if extra else 1.8,
                ls="--" if extra else "-", zorder=1)
        if "n" in d:
            ax.text(end[0] - 0.13, end[1] + (start[1] - end[1]) * 0.13 / (end[0] - start[0]), str(d["n"]), ha="center", va="center", fontsize=9, color=INK,
                    bbox=dict(fc="white", ec="none", pad=1.2), zorder=2)
    for f in facts:
        box(ax, pos[f], f, "action", size=10.5)
    for r, label in RULE.items():
        if r in graph:
            box(ax, pos[r], label, "rule", True, 10.5)
    for s in order:
        box(ax, pos[s], s, "cell", True, 10.5)
        for dx, name, res in ((0.17, "vazão", results[s][0]), (0.72, "atraso", results[s][1])):
            mark, word, color = WORD[res[4]]
            ax.text(pos[s][0] + dx, pos[s][1], f"{mark} {name} {word}", va="center", fontsize=10, color=color, fontweight="bold")
    for xx, title in ((0, "O que a RDL sabe"), (1.35, "Regra que usa isso"), (2.95, "Cenário (conflitos por execução) e efeito")):
        ax.text(xx, 6.95, title, ha="center", fontsize=11.5, fontweight="bold")
    ax.text(-0.33, -0.35, "Linha tracejada: a regra detectou, mas a decisão é a mesma sem a lista de vizinhas.", fontsize=10, color=MUTED)
    ax.set(xlim=(-0.4, 3.95), ylim=(-0.5, 7.2))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "ablacao_conhecimento_usado")


def draw_results(results):
    fig, axes = plt.subplots(2, 7, figsize=(15, 7.6))
    for row, name in enumerate(("Vazão (Mb/s): maior é melhor", "Atraso (ms): menor é melhor")):
        for ax, s in zip(axes[row], SCENARIOS):
            v, a, b, pct, sign = results[s][row]
            for off, on in zip(v["B3C"], v["B3"]):
                ax.plot([0, 1], [off, on], color="#c9c9c9", lw=1.2, zorder=1)
            ax.scatter([0] * 5, v["B3C"], s=46, marker="s", color=ORANGE, edgecolor="white", lw=1, zorder=2)
            ax.scatter([1] * 5, v["B3"], s=52, color=BLUE, edgecolor="white", lw=1, zorder=2)
            top = max(v["B3"] + v["B3C"])
            for xx, m, seeds in ((0, b, v["B3C"]), (1, a, v["B3"])):
                ax.plot([xx - 0.16, xx + 0.16], [m, m], color=INK, lw=2, zorder=3)
                ax.text(xx, max(seeds) + top * 0.05, br(m), ha="center", va="bottom", fontsize=10, fontweight="bold", zorder=4,
                        bbox=dict(fc="white", ec="none", pad=0.6, alpha=0.85))
            mark, word, _ = WORD[sign]
            ax.set_title(f"{s}\n{mark} {word}\n{'+' if pct > 0 else '−'}{br(abs(pct))} %", fontsize=11, fontweight="bold")
            ax.set(xlim=(-0.45, 1.45), ylim=(0, top * 1.2), xticks=[0, 1])
            ax.set_xticklabels(["sem\nregra", "com\nregra"], color=INK)
            ax.tick_params(length=0, labelsize=9)
            ax.locator_params(axis="y", nbins=4)
            ax.yaxis.set_major_formatter(lambda y, _: f"{y:g}".replace(".", ","))
            ax.grid(axis="y", color="#eeeeee", lw=0.8)
            ax.set_axisbelow(True)
            for side in ("top", "right", "left"):
                ax.spines[side].set_visible(False)
        axes[row][0].text(-0.45, 1.36, name, transform=axes[row][0].transAxes, fontsize=12.5, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.98), h_pad=3.2)
    save(fig, "ablacao_resultados_por_semente")


def draw_actions(graphs):
    fig, ax = plt.subplots(figsize=(11, 4.6))
    for y, s in enumerate(reversed(SCENARIOS)):
        on, off = graphs[s].graph["actions"]
        ax.plot([on, off], [y, y], color="#c9c9c9", lw=2.5, zorder=1)
        ax.scatter(off, y, s=95, marker="s", color=ORANGE, zorder=2, label="sem as regras (B3C)" if y == 0 else None)
        ax.scatter(on, y, s=100, color=BLUE, zorder=2, label="com as regras (B3)" if y == 0 else None)
        ax.text(on - 0.45, y, str(on), ha="right", va="center", fontweight="bold")
        ax.text(off + 0.45, y, str(off), ha="left", va="center", fontweight="bold")
    ax.set(yticks=range(len(SCENARIOS)), xticks=range(0, 21, 5), xlim=(0, 21), ylim=(-0.6, len(SCENARIOS) - 0.4), xlabel="ações decididas por execução")
    ax.set_yticklabels(reversed(SCENARIOS), color=INK, fontweight="bold")
    ax.grid(axis="x", color="#eeeeee")
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False)
    fig.tight_layout()
    save(fig, "ablacao_acoes_decididas")


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/runs"
    rows = json.loads(ANALYSIS.read_text(encoding="utf-8"))["runs"]
    res = {s: (outcome(rows, s, "thp_conflict", True), outcome(rows, s, "delay_conflict_ms", False)) for s in SCENARIOS}
    conflicts, rules = {s: conflict_graph(folder, s) for s in SCENARIOS}, detected_rules()
    draw_conflicts(conflicts, res)
    draw_knowledge(rules, res)
    draw_results(res)
    draw_actions(conflicts)
    for s in SCENARIOS:
        g = conflicts[s].graph
        print(s, g, rules[s], [f"{br(r[1])}/{br(r[2])} {br(r[3])}% {r[4]}" for r in res[s]])
