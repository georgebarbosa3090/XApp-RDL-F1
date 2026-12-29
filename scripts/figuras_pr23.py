#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Gráficos e grafos das variações do MAPPO (pré-registro 23).

Satisfação, reversões e comandos vêm do JSON da análise registrada; o caminho de cada conflito e a primeira disputa de
cota vêm do registro da RDL em cada execução. O roteiro para se os dados deixarem de sustentar o que a figura diz.

    python3 scripts/figuras_pr23.py [pasta das execuções]
"""
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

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
    plt,
    save,
)

ANALYSIS = ROOT / "reports/avaliacao/rdl_n2_pr23_resultado_20261227.json"
STEPS, SEEDS = (6, 8, 10, 12), range(9901, 9906)
VERDICT = {"melhor": "▲ melhor", "igual": "= igual", "misto": "± misto", "pior": "▼ pior"}


def windows(folder, arm, n, seed):
    with open(folder / f"pr23{arm}_S6Ex{n:02d}_N12_seed{seed}/raw/closed_loop_log.jsonl", encoding="utf-8") as fh:
        yield from (e for e in map(json.loads, fh) if e["type"] == "window")


def routes(folder, arm):
    """Por que cada conflito foi à RDL-N2 e o que ela fez com ele, nas 20 execuções."""
    out = Counter()
    for n in STEPS:
        for seed in SEEDS:
            for r in (r for e in windows(folder, arm, n, seed) for r in e["decision"].get("resolutions") or []):
                why = r.get("route_reason") or ""
                out["conflitos"] += 1
                out["repetido"] += "grafo" in why and "C=" not in why
                out["complexo"] += "C=" in why
                out["MAPPO"] += r.get("source") == "MAPPO"
                back = r.get("fallback_reason") or ""
                out["confiança"] += back.startswith("confiança")
                out["candidatas"] += back.startswith("mais de")
    return out


def draw_results(rows, comp):
    fig, axes = plt.subplots(1, 3, figsize=(19, 7))
    panels = (("satisfacao", "Satisfação (maior é melhor)", 2, lambda r: r["satisfacao"], 1.0),
              ("reversoes", "Reversões por execução (menos é melhor)", 1, lambda r: r["reversoes"]["total"], 14),
              (None, "Comandos enviados por execução", 0, lambda r: r["comandos"], 64))
    for ax, (key, title, digits, value, top) in zip(axes, panels):
        for i, n in enumerate(STEPS):
            means = [mean(value(r) for r in rows if (r["variacao"], r["xapps"]) == (arm, n)) for arm in ("nt", "ref")]
            for dx, m, color, weight in zip((-0.2, 0.2), means, (GRAY, BLUE), ("normal", "bold")):
                ax.bar(i + dx, m, 0.37, color=color, zorder=2)
                ax.text(i + dx, m + top * 0.012, br(m, digits), ha="center", fontsize=15, fontweight=weight)
            if key:         # o veredito registrado é o da não treinada contra a treinada; aqui ele é lido do lado da treinada
                v = {"pior": "melhor", "melhor": "pior"}.get(comp[str(n)][key]["veredito"], comp[str(n)][key]["veredito"])
                ax.text(i, max(means) + top * 0.085, VERDICT[v], ha="center", fontsize=15, fontweight="bold",
                        color=BLUE if v == "melhor" else MUTED)
        ax.set(ylim=(0, top), yticks=[], xticks=range(4))
        ax.set_xticklabels([f"{n} xApps" for n in STEPS], fontsize=15)
        ax.set_title(title, fontsize=17, fontweight="bold", loc="left", pad=12)
        ax.tick_params(length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
    fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, fc=GRAY, label="MAPPO sem treino"),
                        plt.Rectangle((0, 0), 1, 1, fc=BLUE, label="MAPPO treinado")], loc="lower center", ncol=2, frameon=False, fontsize=15)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.9, bottom=0.15, wspace=0.08)
    save(fig, "pr23_resultados")


def first_dispute(folder, arm, seed, cell=0):
    """Ordem de chegada dos pedidos de cota na primeira janela e quem venceu na célula."""
    e = next(windows(folder, arm, 12, seed))
    asked = [p for p in e["proposals"] if p["parameter"] == "PRB_QUOTA" and p["gnb"] == cell]
    (won,) = [p for p in asked if p["id"] in e["decision"]["selected"]]
    return [(p["xapp_id"], p["value"]) for p in asked], (won["xapp_id"], won["value"])


def draw_conflict(rows, folder):
    names = {"embb_throughput": "eMBB Throughput", "isac_radar": "ISAC Radar", "ranslicer_greenran": "RANSlicer"}
    sat = {(r["variacao"], r["semente"]): r["satisfacao"] for r in rows if r["xapps"] == 12}
    ref = [first_dispute(folder, "ref", s) for s in SEEDS]
    if {w for _, w in ref} != {("ranslicer_greenran", 35.0)} or len({tuple(o) for o, _ in ref}) != 3:
        raise SystemExit(f"a primeira disputa da referência mudou: {ref}")
    fig, ax = plt.subplots(figsize=(17, 8.2))
    for x, w, text in ((3.1, 5.6, "Ordem em que os três pedidos chegaram"), (8.8, 4.3, "Escolha do MAPPO, limiar 1,2"), (13.9, 4.6, "Satisfação: limiar 1,8 → 1,2")):
        box(ax, (x, 7.4), text, "#3d3d3d", "#3d3d3d", 15, True, "white", w, 0.7)
    for y, seed in zip((5.9, 4.1, 2.3), (9901, 9904, 9902)):
        order, won = first_dispute(folder, "limiar12", seed)
        if won != order[0] or {x for x, _ in order} != set(names):
            raise SystemExit(f"semente {seed}: não venceu o primeiro a chegar: {order} -> {won}")
        box(ax, (3.1, y), "\n".join(f"{i}º  {names[x]}, cota de {v:.0f} %" for i, (x, v) in enumerate(order, 1)), PALE_BLUE, BLUE, 14, width=5.6, height=1.45)
        box(ax, (8.8, y), f"{names[won[0]]}\ncota de {won[1]:.0f} %", YELLOW, "#8a6d00", 15, True, width=4.2, height=1.1)
        a, b = sat["ref", seed], sat["limiar12", seed]
        changed = won != ("ranslicer_greenran", 35.0)
        box(ax, (13.9, y), f"{br(a, 2)} → {br(b, 2)}\n{'a cota inicial mudou' if changed else 'a mesma cota da RDL-N1'}",
            PALE_ORANGE if changed else "white", ORANGE if changed else "#777777", 15, width=4.6, height=1.1)
        arrow(ax, (5.95, y), (6.65, y), MUTED, 2.4)
        arrow(ax, (10.95, y), (11.55, y), MUTED, 2.4)
    ax.text(8.2, 0.85, "Primeira janela, célula 0, com 12 xApps. Na referência, a RDL-N1 escolheu a cota de 35 % nas cinco sementes, com três ordens diferentes.",
            ha="center", fontsize=15, color=INK)
    ax.set(xlim=(0.1, 16.5), ylim=(0.5, 7.9))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr23_conflito")


def draw_knowledge(folder):
    ref, nt = routes(folder, "ref"), routes(folder, "nt")
    lanes = [("quantos conflitos houve no mesmo\nalvo nos últimos 5 s (grafo)", "Simples, mas repetido:\nvai à RDL-N2", "repetido"),
             ("quantos pedidos e indicadores\no conflito envolve", "Conflito complexo\nvai à RDL-N2", "complexo"),
             ("a confiança do MAPPO e o mínimo\nda política A1 (0,5)", "Pouca confiança:\nvolta à RDL-N1", "confiança"),
             ("quantos pedidos disputam", "Mais de 2 candidatas:\nvolta à RDL-N1", "candidatas"),
             ("os pesos da rede do MAPPO\npara cada tipo de conflito", "O MAPPO decide", "MAPPO")]
    fig, ax = plt.subplots(figsize=(17, 9.6))
    xs, widths = (2.45, 7.1, 11.0, 14.1), (4.5, 3.8, 2.8, 2.8)
    for x, w, text in zip(xs, widths, ("A RDL sabe", "Regra", "Com treino", "Sem treino")):
        box(ax, (x, 8.6), text, "#3d3d3d", "#3d3d3d", 16, True, "white", w, 0.75)
    for i, (*lane, key) in enumerate(lanes):
        y = 7.3 - 1.5 * i
        cells = (*lane, f"{ref[key]:,}".replace(",", "."), f"{nt[key]:,}".replace(",", "."))
        for j, (x, w, text) in enumerate(zip(xs, widths, cells)):
            box(ax, (x, y), text, (PALE_BLUE, YELLOW, "white", "white")[j], (BLUE, "#8a6d00", BLUE, "#777777")[j], 14 if j < 2 else 20, j > 1, INK, w, 1.1)
        for a, b in ((0, 1), (1, 2)):
            arrow(ax, (xs[a] + widths[a] / 2 + 0.05, y), (xs[b] - widths[b] / 2 - 0.05, y), MUTED, 2.4)
    ax.set(xlim=(0, 15.7), ylim=(0.6, 9.1))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr23_conhecimento_usado")
    return ref, nt


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/runs"
    analysis = json.loads(ANALYSIS.read_text(encoding="utf-8"))
    runs = analysis["execucoes"]
    if len(runs) != 45 or not all(r["valida"] for r in runs):
        raise SystemExit("a análise não tem as 45 execuções válidas")
    draw_results(runs, analysis["criterio"]["comparacoes"]["nt"])
    draw_conflict(runs, folder)
    print(*map(dict, draw_knowledge(folder)), sep="\n")
