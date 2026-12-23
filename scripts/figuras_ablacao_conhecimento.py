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
import matplotlib.pyplot as plt
import networkx as nx
from matplotlib.patches import Circle, FancyBboxPatch, Patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts" / "certification")]
OUT = ROOT / "docs/figures/04_grafo_conhecimento"
ANALYSIS = ROOT / "reports/avaliacao/ablacao_conhecimento_ns3_20261223.json"
SCENARIOS = ["G2", "S13", "S5", "S11", "S9", "S10", "S4"]
SEEDS = range(18001, 18006)
INK, MUTED, BLUE, ORANGE = "#222222", "#6b6b6b", "#2a78d6", "#eb6834"
GRAY, PALE_BLUE, PALE_ORANGE, PALE_GRAY, YELLOW = "#b9b9b9", "#dbe9f6", "#fbe0d6", "#f1f1f1", "#fff3cd"
# Situações: cenários com o mesmo par de pedidos e o mesmo estado da célula de origem (conferido em ``situation``)
SITUATIONS = [("As duas células sairiam do ar", ["G2", "S13"]), ("Usuários vão e voltam (ping-pong)", ["S5", "S11"]),
              ("Só a célula de destino desligaria", ["S9"]), ("A célula de destino perderia potência", ["S10", "S4"])]
plt.rcParams.update({"svg.hashsalt": "rdl", "font.size": 12, "text.color": INK, "axes.edgecolor": "#bbbbbb",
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
    graph.graph["origin_off"] = any(p[1:] == (kept[1], "CELL_STATE", 0.0) for w in with_rules["windows"] for p in map(kinds, w["selected"]))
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


WORD = {"+": ("▲", "melhorou", BLUE), "-": ("▼", "piorou", ORANGE), "=": ("–", "varia", MUTED)}


def situation(graphs, scenarios):
    """(tipo do pedido recusado, origem fora do ar): igual em todos os cenários da situação, ou o roteiro para."""
    found = {(graphs[s].nodes["refused:action"]["parameter"], graphs[s].graph["origin_off"]) for s in scenarios}
    if len(found) != 1:
        raise SystemExit(f"{scenarios}: situações diferentes: {found}")
    return next(iter(found))


def percent(value):
    return f"{'+' if value > 0 else '−'}{br(abs(value))} %"


def box(ax, xy, text, fill, edge="#777777", size=12.5, bold=False, color=INK, width=None, height=0.9):
    """Caixa de tamanho fixo quando ``width`` é dado; senão, do tamanho do texto."""
    if width is None:
        ax.text(*xy, text, ha="center", va="center", fontsize=size, color=color, fontweight="bold" if bold else "normal", zorder=4,
                linespacing=1.25, bbox={"boxstyle": "round,pad=0.45", "fc": fill, "ec": edge, "lw": 1.2})
        return
    ax.add_patch(FancyBboxPatch((xy[0] - width / 2, xy[1] - height / 2), width, height, boxstyle="round,pad=0,rounding_size=0.1",
                                fc=fill, ec=edge, lw=1.3, zorder=3))
    ax.text(*xy, text, ha="center", va="center", fontsize=size, color=color, fontweight="bold" if bold else "normal", zorder=4, linespacing=1.3)


def arrow(ax, a, b, color=MUTED, lw=2.2, curve=0.0):
    ax.annotate("", xy=b, xytext=a, zorder=2, arrowprops={"arrowstyle": "-|>,head_length=0.55,head_width=0.3", "color": color, "lw": lw,
                                                          "shrinkA": 0, "shrinkB": 0, "connectionstyle": f"arc3,rad={curve}"})


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.svg", metadata={"Date": None}, facecolor="white")
    fig.savefig(OUT / f"{name}.png", dpi=110, facecolor="white")
    plt.close(fig)


def cell(ax, x, name, state="on", users=0):
    """Nó do grafo: célula ligada, fraca (círculo pequeno e tracejado) ou desligada (cinza, com um X)."""
    radius = 0.3 if state == "weak" else 0.5
    ax.add_patch(Circle((x, 0), radius, fc=PALE_GRAY if state == "off" else PALE_BLUE, ec="#999999" if state == "off" else BLUE,
                        lw=2, ls="--" if state == "weak" else "-", zorder=3))
    if state == "off":
        for d in (1, -1):
            ax.plot([x - 0.22, x + 0.22], [-0.22 * d, 0.22 * d], color="#999999", lw=3, zorder=4)
    for i in range(users):
        ax.scatter(x + (i - 1) * 0.19 * (0.8 if state == "weak" else 1), 0, s=85, color=INK, zorder=5, edgecolor="white", lw=1)
    ax.text(x, -0.72, name, ha="center", va="center", fontsize=12, fontweight="bold")
    ax.text(x, -0.98, {"on": "ligada", "off": "desligada", "weak": "potência baixa"}[state], ha="center", va="center", fontsize=11, color=MUTED)


def scene(ax, moves, states, users, note, color):
    for x, name, state, n in ((0, "célula 0", states[0], users[0]), (2.4, "célula 1", states[1], users[1])):
        cell(ax, x, name, state, n)
    if "go" in moves:
        arrow(ax, (0.58, 0.14), (1.82, 0.14), BLUE, 2.6, -0.25)
    if "back" in moves:
        arrow(ax, (1.82, -0.14), (0.58, -0.14), ORANGE, 2.6, -0.25)
    ax.text(1.2, -1.45, note, ha="center", va="center", fontsize=12.5, color=color, fontweight="bold", linespacing=1.3)
    ax.set(xlim=(-0.95, 3.35), ylim=(-1.75, 1.75), aspect="equal")
    ax.axis("off")


def draw_conflicts(graphs, results):
    fig, axes = plt.subplots(len(SITUATIONS), 4, figsize=(17, 17.5), gridspec_kw={"width_ratios": [1.15, 1, 1, 0.95]})
    for row, (title, scenarios) in zip(axes, SITUATIONS):
        kind, origin_off = situation(graphs, scenarios)
        g = graphs[scenarios[0]].graph
        back = kind == "HANDOVER"
        target = {"CELL_STATE": "off", "TX_POWER": "weak", "HANDOVER": "on"}[kind]
        origin = "off" if origin_off else "on"
        asks = {"CELL_STATE": "outra xApp pede:\ndesligar a célula 1", "TX_POWER": "outra xApp pede:\nbaixar a potência",
                "HANDOVER": "outra xApp pede:\nlevar de volta"}[kind]
        scene(row[0], ["go"], (origin, "on"), (3, 0), "", INK)
        box(row[0], (0.02, 1.12), "uma xApp pede:\nlevar os usuários", PALE_BLUE, BLUE, 11.5)
        box(row[0], (2.38, 1.12), asks, PALE_ORANGE, ORANGE, 11.5)
        scene(row[1], ["go", "back"] if back else ["go"], (origin, target), (0, 3) if not back else (2, 1),
              f"o 2º pedido passa\n{g['passed']} de {g['asked']} vezes", ORANGE)
        scene(row[2], ["go"], (origin, "on"), (0, 3), f"o 2º pedido é recusado\n{g['lost']} de {g['asked']} vezes", BLUE)
        row[0].text(-0.95, 1.78, title, fontsize=16, fontweight="bold")
        ax = row[3]
        ax.axis("off")
        ax.set(xlim=(0, 1), ylim=(-1.75, 1.75))
        step = 1.45
        for i, s in enumerate(scenarios):
            y = (0.72 if len(scenarios) == 2 else 0.0) - i * step
            ax.text(0.0, y + 0.42, s, fontsize=15, fontweight="bold", va="center")
            for dy, name, res in ((0.05, "vazão", results[s][0]), (-0.27, "atraso", results[s][1])):
                mark, word, color = WORD[res[4]]
                ax.text(0.0, y + dy, f"{mark} {name} {word}", fontsize=13, color=color, fontweight="bold", va="center")
                ax.text(1.0, y + dy, percent(res[3]), fontsize=13, color=color, va="center", ha="right")
    fig.subplots_adjust(left=0.02, right=0.985, top=0.925, bottom=0.035, hspace=0.2, wspace=0.08)
    for ax, text in zip(axes[0], ("1. Os dois pedidos", "2. Sem a regra", "3. Com a regra", "Efeito da regra na rede")):
        p = ax.get_position()
        fig.text((p.x0 + p.x1) / 2, 0.972, text, ha="center", fontsize=17, fontweight="bold", color="white",
                 bbox={"boxstyle": "round,pad=0.4", "fc": "#3d3d3d", "ec": "none"})
    for ax in axes[:-1, 0]:
        y = ax.get_position().y0 - 0.004
        fig.add_artist(plt.Line2D([0.02, 0.985], [y, y], color="#d5d5d5", lw=1.2))
    fig.text(0.02, 0.012, "●  usuários.  A cena mostra as decisões da RDL; a posição dos usuários é ilustrativa.", fontsize=13, color=MUTED)
    save(fig, "ablacao_conflitos_por_situacao")


def draw_knowledge(detected):
    """Uma linha por regra, sem cruzamento: o que a RDL sabe, a regra, a decisão e onde agiu."""
    graph = nx.DiGraph()
    for s in SCENARIOS:
        for rule, n in detected[s]["rules"].items():
            graph.add_edge(rule, s, n=n)
    if not all(detected[s]["same_without_list"] for s in SCENARIOS):
        raise SystemExit("a lista de vizinhas muda alguma decisão: a figura diria o contrário")
    lanes = [("HANDOVER_INTO_REDUCED_CELL", "para onde vão os usuários\n+\nqual célula vai ser reduzida", "Não reduzir a célula\nque recebeu os usuários",
              "mantém a mudança\nrecusa a redução"),
             ("HANDOVER_PING_PONG", "para onde foram os usuários\n+\nquem quer levá-los de volta", "Não desfazer a mudança\nde outra xApp", "mantém a ida\nrecusa a volta"),
             ("NEIGHBOR_SLEEP", "quais células são vizinhas\n+\nquais vão ser desligadas", "Não desligar duas\nvizinhas", "nada muda: a 1ª regra\njá recusava")]
    fig, ax = plt.subplots(figsize=(17, 7.6))
    xs, widths = (1.75, 5.75, 9.6, 13.55), (3.1, 3.1, 2.8, 3.3)
    for x, text in zip(xs, ("A RDL sabe", "Regra", "Decisão", "Onde agiu")):
        box(ax, (x, 6.75), text, "#3d3d3d", "#3d3d3d", 16, True, "white")
    for y, (rule, knows, says, decides) in zip((5.2, 3.1, 1.0), lanes):
        used = rule != "NEIGHBOR_SLEEP"
        scenarios = [s for s in SCENARIOS if graph.has_edge(rule, s)]
        times = {graph.edges[rule, s]["n"] for s in scenarios}
        if len(times) != 1:
            raise SystemExit(f"{rule}: número de conflitos diferente entre cenários")
        where = f"{', '.join(scenarios[:-1])} e {scenarios[-1]}\n{times.pop()} conflitos por execução"
        for i, (x, w, text) in enumerate(zip(xs, widths, (knows, says, decides, where))):
            fill, edge = ((PALE_BLUE, BLUE), (YELLOW, "#8a6d00"), (PALE_BLUE, BLUE), ("white", "#777777"))[i] if used else (PALE_GRAY, GRAY)
            box(ax, (x, y), text, fill, edge, 13.5, i == 1, INK if used else MUTED, w, 1.45)
            if i:
                arrow(ax, (xs[i - 1] + widths[i - 1] / 2 + 0.06, y), (x - w / 2 - 0.06, y), MUTED if used else GRAY, 2.4)
    ax.set(xlim=(0, 15.4), ylim=(0.1, 7.2))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "ablacao_conhecimento_usado")


def draw_results(results):
    """Barras de cada cenário na sua própria escala: a maior das duas ocupa a largura toda."""
    fig, axes = plt.subplots(1, 2, figsize=(17, 11.5))
    order = ["G2", "S13", "S5", "S11", "S9", "S10", "S4"]
    for k, (ax, name, unit) in enumerate(zip(axes, ("Vazão: maior é melhor", "Atraso: menor é melhor"), ("Mb/s", "ms"))):
        for i, s in enumerate(order):
            y = (len(order) - 1 - i) * 1.5
            seeds, on, off, pct, sign = results[s][k]
            top = max(seeds["B3"] + seeds["B3C"])
            mark, word, color = WORD[sign]
            for dy, value, values, fill in ((0.27, off, seeds["B3C"], GRAY), (-0.27, on, seeds["B3"], color if sign != "=" else "#7d7d7d")):
                ax.barh(y + dy, value / top, height=0.48, color=fill, zorder=2)
                ax.plot([min(values) / top, max(values) / top], [y + dy] * 2, color=INK, lw=1.6, zorder=3)
                ax.text(1.04, y + dy, f"{br(value)} {unit}", va="center", fontsize=13, color=INK if dy < 0 else MUTED, fontweight="bold" if dy < 0 else "normal")
            ax.text(1.36, y + 0.2, f"{mark} {word}", va="center", fontsize=14, fontweight="bold", color=color)
            ax.text(1.36, y - 0.24, percent(pct), va="center", fontsize=13, color=color)
            if k == 0:
                ax.text(-0.04, y, s, ha="right", va="center", fontsize=17, fontweight="bold")
            if i:
                ax.plot([0, 1.68], [y + 0.75] * 2, color="#e6e6e6", lw=1)
        ax.set(xlim=(-0.02, 1.7), ylim=(-0.75, (len(order) - 1) * 1.5 + 0.75))
        ax.set_title(name, fontsize=17, fontweight="bold", loc="left", pad=12)
        ax.axis("off")
    handles = [Patch(fc=GRAY, label="sem a regra"), Patch(fc=BLUE, label="com a regra: melhorou"), Patch(fc=ORANGE, label="com a regra: piorou"),
               Patch(fc="#7d7d7d", label="com a regra: varia"), plt.Line2D([], [], color=INK, lw=1.6, label="menor e maior das 5 sementes")]
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False, fontsize=13)
    fig.subplots_adjust(left=0.05, right=0.99, top=0.94, bottom=0.06, wspace=0.05)
    save(fig, "ablacao_resultados")


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/runs"
    rows = json.loads(ANALYSIS.read_text(encoding="utf-8"))["runs"]
    res = {s: (outcome(rows, s, "thp_conflict", True), outcome(rows, s, "delay_conflict_ms", False)) for s in SCENARIOS}
    conflicts, rules = {s: conflict_graph(folder, s) for s in SCENARIOS}, detected_rules()
    draw_conflicts(conflicts, res)
    draw_knowledge(rules)
    draw_results(res)
    for s in SCENARIOS:
        g = conflicts[s].graph
        print(s, g, rules[s], [f"{br(r[1])}/{br(r[2])} {br(r[3])}% {r[4]}" for r in res[s]])
