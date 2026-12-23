#!/usr/bin/env python3
"""Separa o grafo de conhecimento de uma execução em conhecimento declarado e histórico, com o NetworkX.

Lê o ``kg.json`` gravado por uma execução real (``GET /kg?full=true``), imprime as tabelas em Markdown e desenha as
duas partes. Nada é inventado: cada nó e cada aresta vem do arquivo.

    python3 scripts/figuras_grafo_conhecimento.py [kg.json] [figura sem extensão]
"""
import json
import sys
from pathlib import Path

import networkx as nx

ROOT = Path(__file__).resolve().parent.parent
KG = ROOT / "reports/avaliacao/grafo_exemplo_nori3_S2_B3_seed9903.json"
FIGURE = ROOT / "docs/figures/04_grafo_conhecimento/declarado_e_historico"
DECLARED = {"NEIGHBOR_OF", "AFFECTS"}           # vêm da configuração a cada partida


def load(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    graph = nx.MultiDiGraph()
    for node in data["nodes"]:
        graph.add_node(node["id"], **{k: v for k, v in node.items() if k != "id"})
    for edge in data["edges"]:
        graph.add_edge(edge["src"], edge["dst"], key=edge["relation"],
                       **{k: v for k, v in edge.items() if k not in ("src", "dst")})
    return graph


def split(graph):
    """(declarado, histórico): cada aresta fica em uma das duas partes."""
    parts = []
    for declared in (True, False):
        parts.append(graph.edge_subgraph([(u, v, r) for u, v, r in graph.edges(keys=True)
                                          if (r in DECLARED) == declared]))
    return parts


def targets(graph, node, relation):
    return [v for _, v, r in graph.out_edges(node, keys=True) if r == relation]


def sources(graph, node, relation):
    return [u for u, _, r in graph.in_edges(node, keys=True) if r == relation]


def shared_kpis(declared, a, b):
    """O que faz dois parâmetros entrarem em conflito indireto."""
    kpis = [set(targets(declared, f"param:{p}", "AFFECTS")) for p in (a, b)]
    return sorted(k.split(":", 1)[1] for k in kpis[0] & kpis[1])


def chains(graph):
    """Cadeia de auditoria de cada conflito: xApps, ações, alvo, decisão, escolhidas e política A1."""
    rows = []
    for conflict, attrs in graph.nodes(data=True):
        if attrs.get("kind") != "conflict":
            continue
        actions = sorted(targets(graph, conflict, "INVOLVES"), key=lambda a: graph.nodes[a]["timestamp"])
        decisions = targets(graph, conflict, "RESOLVED_BY")
        rows.append({"conflict": conflict, "type": attrs["type"], "actions": actions, "decisions": decisions,
                     "selected": [a for d in decisions for a in targets(graph, d, "SELECTED")],
                     "policies": [p for d in decisions for p in sources(graph, d, "GOVERNS")]})
    return sorted(rows, key=lambda r: graph.nodes[r["actions"][-1]]["timestamp"])


def action_text(graph, action):
    a = graph.nodes[action]
    cell = targets(graph, action, "TARGETS")[0]
    return f"{a['xapp_id']}: {a['parameter']} = {a['value']:g} em {cell}, prioridade {a['priority']}, t = {a['timestamp']:g} s".replace(".", ",")


def print_tables(graph):
    declared, history = split(graph)
    print("| Parte | Nós | Arestas | Relações |\n| :-- | --: | --: | :-- |")
    for name, part in (("declarado", declared), ("histórico", history)):
        relations = sorted({r for _, _, r in part.edges(keys=True)})
        print(f"| {name} | {part.number_of_nodes()} | {part.number_of_edges()} | {', '.join(relations)} |")
    print("\n| Conflito | Ações envolvidas | KPIs em comum | Estratégia | Ação enviada |\n| :-- | :-- | :-- | :-- | :-- |")
    for row in chains(graph):
        a, b = (graph.nodes[x]["parameter"] for x in row["actions"][:2])
        print(f"| {row['type']} | {'; '.join(action_text(graph, x) for x in row['actions'])} | "
              f"{', '.join(shared_kpis(declared, a, b))} | "
              f"{', '.join(graph.nodes[d]['strategy'] for d in row['decisions'])} | "
              f"{'; '.join(graph.nodes[x]['parameter'] for x in row['selected'])} |")


def draw(graph, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"svg.hashsalt": "rdl", "pdf.fonttype": 42, "font.size": 9})
    declared, _ = split(graph)
    row = chains(graph)[0]
    pair = {f"param:{graph.nodes[a]['parameter']}" for a in row["actions"]}
    common = {f"kpi:{k}" for k in shared_kpis(declared, *(p.split(":", 1)[1] for p in sorted(pair)))}
    fig, (left, right) = plt.subplots(1, 2, figsize=(12.5, 5.6), gridspec_kw={"width_ratios": [1, 1.25]})
    ink, blue, orange, gray = "#222222", "#dbe9f6", "#fde3c8", "#f1f1f1"

    def box(ax, xy, text, color, bold=False, edge="#666666"):
        ax.text(*xy, text, ha="center", va="center", color=ink, fontweight="bold" if bold else "normal", zorder=3,
                bbox=dict(boxstyle="round,pad=0.35", fc=color, ec=edge, lw=1.6 if bold else 0.8))

    def arrow(ax, a, b, text="", strong=False, style="-|>", shrink=22, dy=0.0):
        ax.annotate("", xy=b, xytext=a, zorder=1,
                    arrowprops=dict(arrowstyle=style, color="#b35900" if strong else "#9a9a9a", lw=1.8 if strong else 0.8,
                                    shrinkA=shrink, shrinkB=shrink))
        if text:
            ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + dy, text, ha="center", va="center", fontsize=7.5, color="#444444",
                    zorder=2, bbox=dict(fc="white", ec="none", pad=0.8))

    params = sorted(n for n, k in declared.nodes(data="kind") if k == "parameter")
    kpis = sorted(n for n, k in declared.nodes(data="kind") if k == "kpi")
    ppos = {p: (0.0, 1 - i / (len(params) - 1)) for i, p in enumerate(params)}
    kpos = {k: (1.0, 0.92 - i * 0.84 / (len(kpis) - 1)) for i, k in enumerate(kpis)}
    for p in params:
        for k in targets(declared, p, "AFFECTS"):
            hit = p in pair and k in common
            left.plot([0, 1], [ppos[p][1], kpos[k][1]], color="#b35900" if hit else "#c4c4c4", lw=2 if hit else 0.8,
                      zorder=2 if hit else 1)
    for n, xy in {**ppos, **kpos}.items():
        box(left, xy, n.split(":", 1)[1], orange if n in pair | common else blue, n in pair | common)
    cells = sorted(n for n, k in declared.nodes(data="kind") if k == "cell")
    left.text(0.5, -0.16, "Vizinhança: " + "; ".join(f"{a} e {b}" for a in cells for b in targets(declared, a, "NEIGHBOR_OF")
                                                     if a < b), ha="center", va="center", color=ink)
    left.set(xlim=(-0.35, 1.35), ylim=(-0.22, 1.12))
    left.set_title("Declarado: existe antes da execução (AFFECTS, NEIGHBOR_OF)", fontsize=10)

    first, second = row["actions"]
    decision, policy = row["decisions"][0], graph.nodes[row["policies"][0]]
    pos = {"x1": (-0.15, 1), "x2": (-0.15, 0.42), "a1": (1, 1), "a2": (1, 0.42), "cell": (1, 0.71), "c": (2, 0.71), "d": (2, 0.1),
           "p": (0.75, 0.1)}
    for x, a, action in (("x1", "a1", first), ("x2", "a2", second)):
        at = graph.nodes[action]
        box(right, pos[x], f"xApp\n{at['xapp_id']}", gray)
        box(right, pos[a], f"{at['parameter']} = {at['value']:g}\nprioridade {at['priority']}, t = {at['timestamp']:g} s".replace(".", ","), blue)
        arrow(right, (0.12, pos[x][1]), (0.6, pos[a][1]), "PROPOSED", shrink=0)
        arrow(right, pos[a], pos["cell"], "TARGETS", shrink=15)
        arrow(right, pos["c"], pos[a], "INVOLVES", strong=True, shrink=36)
    box(right, pos["cell"], targets(graph, first, "TARGETS")[0], gray)
    box(right, pos["c"], f"Conflito {row['type']}", orange, True)
    box(right, pos["d"], f"Decisão {graph.nodes[decision]['strategy']}", orange, True)
    box(right, pos["p"], "Política A1 em vigor\n" + f"peso de SLA {policy['sla_weight']:g}, energia {policy['energy_weight']:g}".replace(".", ","), gray)
    arrow(right, pos["c"], pos["d"], "RESOLVED_BY", strong=True, shrink=16)
    arrow(right, (1.22, 0.1), (1.72, 0.1), "GOVERNS", shrink=0)
    for action, key in ((first, "a1"), (second, "a2")):
        if action in row["selected"]:
            arrow(right, pos["d"], pos[key], "SELECTED", strong=True, shrink=36)
    right.set(xlim=(-0.6, 2.45), ylim=(-0.08, 1.14))
    right.set_title("Histórico: gravado durante a execução (um dos conflitos)", fontsize=10)
    for ax in (left, right):
        ax.axis("off")
    fig.tight_layout()
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(f"{out}.svg", metadata={"Date": None})
    fig.savefig(f"{out}.pdf", metadata={"CreationDate": None})
    fig.savefig(f"{out}.png", dpi=130)


if __name__ == "__main__":
    kg = load(sys.argv[1] if len(sys.argv) > 1 else KG)
    print_tables(kg)
    draw(kg, sys.argv[2] if len(sys.argv) > 2 else FIGURE)
