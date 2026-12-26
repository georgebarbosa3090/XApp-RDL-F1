#!/usr/bin/env python3
"""Grafos e gráficos do termo de SLA medido por fatia (pré-registro 22).

Satisfação, reversões e serviço por fatia vêm do JSON da análise registrada. Disputas, notas, pesos e vencedores vêm do
registro da RDL em cada execução; a nota de cada pedido é refeita com a própria RDL. O roteiro para se a nota refeita não
der o vencedor registrado, ou se os dados deixarem de sustentar o que a figura diz.

    python3 scripts/figuras_pr22.py [pasta das execuções]
"""
import gzip
import json
import logging
import sys
from pathlib import Path
from statistics import mean, median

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

ANALYSIS = ROOT / "reports/avaliacao/rdl_n1_pr22_resultado_20261224.json"
LOADS = (("S8", "as duas fatias cheias"), ("S8E", "carga nova"), ("S8C", "3 UEs eMBB juntos"), ("S8D", "3 UEs eMBB separados"),
         ("S8B", "URLLC a 1/3 da carga"))
ARMS = (("B2", GRAY, "prioridade fixa"), ("B3", "#8fbbe8", "RDL-N1 em uso"), ("B3F", BLUE, "RDL-N1 com o termo medido"))
WORD = {"melhor": ("▲", BLUE), "pior": ("▼", ORANGE), "misto": ("±", MUTED), "igual": ("=", MUTED)}
FIXED = {"throughput": 0.25, "stability": 0.10, "priority": 0.10}
KEYS = ("sla", "throughput", "energy", "priority", "stability")


def disputes(runs):
    """Disputas de teto do B3F com as parcelas da nota de cada pedido, o vencedor e a origem do termo de SLA."""
    logging.disable(logging.CRITICAL)
    from src.conflict_types import XAppAction
    from src.core.reasoning import Reasoning
    out = []
    for load, _ in LOADS:
        for seed in range(18501, 18506):
            path = runs / f"pr22_{load if load == 'S8' else load + 'x04'}_B3F_seed{seed}/ric/kpm-probe_events.jsonl.gz"
            asked = {}
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                events = [json.loads(line) for line in fh]
            for e in events:
                if e["event"] != "window_decision":
                    continue
                asked.update({p["id"]: p for p in e["proposals"]})
                for r in e["decision"].get("resolutions") or []:
                    if not r.get("sla_term"):
                        continue
                    win = asked[r["winners"][0]]["value"]
                    d = {"load": load, "seed": seed, "t": e["t_ms"] / 1000, "measured": r["sla_term"] == "measured", "win": win,
                         "caps": sorted(asked[i]["value"] for i in r["involved"])}
                    if d["measured"]:
                        w = {**FIXED, "sla": e["a1_policy"]["sla_weight"], "energy": e["a1_policy"]["energy_weight"]}
                        d["score"], d["parts"] = {}, {}
                        for i in r["involved"]:
                            p = asked[i]
                            raw = Reasoning(None)._calculate_action_scores(
                                XAppAction(xapp_id=p["xapp_id"], action_id=i, node_id=p["node_id"], parameter=p["parameter"],
                                           value=p["value"], priority=p["priority"]))
                            raw["sla"] = r["sla_scores"][i]
                            d["score"][p["value"]] = raw["sla"]
                            d["parts"][p["value"]] = {k: w[k] * raw[k] for k in KEYS}
                        if max(d["parts"], key=lambda v: sum(d["parts"][v].values())) != win:
                            raise SystemExit(f"{load} {seed}: a nota refeita não dá o vencedor registrado")
                        d["points"] = max(d["score"], key=d["score"].get)
                    out.append(d)
    return out


def draw_results(rows, comparisons):
    fig, axes = plt.subplots(1, 2, figsize=(17, 9.4))
    for k, (ax, key, title, top) in enumerate(zip(axes, ("satisfacao", "reversoes"),
                                                  ("Satisfação: maior é melhor", "Reversões por execução: menos é melhor"), (1.0, 3.0))):
        for i, (s, label) in enumerate(LOADS):
            y = (len(LOADS) - 1 - i) * 1.55
            for dy, (arm, color, _) in zip((0.42, 0.0, -0.42), ARMS):
                m = mean(r[key] if k == 0 else r[key]["total"] for r in rows if (r["cenario"], r["braco"]) == (s, arm))
                ax.barh(y + dy, m / top, height=0.38, color=color, zorder=2)
                ax.text(m / top + 0.015, y + dy, br(m, 2 if k == 0 else 1), va="center", fontsize=13, color=INK if arm == "B3F" else MUTED,
                        fontweight="bold" if arm == "B3F" else "normal")
            for x, other in ((1.2, "B3"), (1.47, "B2")):
                verdict = comparisons[s][key][other]["veredito"]
                mark, color = WORD[verdict]
                ax.text(x, y, f"{mark} {verdict}", va="center", ha="center", fontsize=14, fontweight="bold", color=color)
            if k == 0:
                ax.text(-0.03, y + 0.16, s, ha="right", va="center", fontsize=17, fontweight="bold")
                ax.text(-0.03, y - 0.24, label, ha="right", va="center", fontsize=11.5, color=MUTED)
            if i:
                ax.plot([0, 1.6], [y + 0.775] * 2, color="#e6e6e6", lw=1)
        head = (len(LOADS) - 1) * 1.55 + 0.95
        ax.text(1.2, head, "contra a\nRDL em uso", ha="center", va="center", fontsize=12, color=MUTED)
        ax.text(1.47, head, "contra a\nprioridade", ha="center", va="center", fontsize=12, color=MUTED)
        ax.set(xlim=(-0.02, 1.62), ylim=(-0.8, head + 0.35))
        ax.set_title(title, fontsize=17, fontweight="bold", loc="left", pad=8)
        ax.axis("off")
    fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, fc=c, label=f"{a}: {n}") for a, c, n in ARMS], loc="lower center", ncol=3,
               frameon=False, fontsize=14)
    fig.subplots_adjust(left=0.125, right=0.99, top=0.94, bottom=0.07, wspace=0.04)
    save(fig, "pr22_resultados")


def draw_slices(rows):
    """Quanto da demanda de cada fatia foi atendida, do B3 para o B3F."""
    fig, axes = plt.subplots(1, 2, figsize=(15, 6.2), sharey=True)
    for ax, key, title in zip(axes, ("embb", "urllc"), ("eMBB (a fatia do teto)", "URLLC (a outra fatia)")):
        for i, (s, _) in enumerate(LOADS):
            y = len(LOADS) - 1 - i
            old, new = (100 * mean(r["atendida"][key] for r in rows if (r["cenario"], r["braco"]) == (s, a)) for a in ("B3", "B3F"))
            color = BLUE if new - old > 1 else ORANGE if old - new > 1 else "#9a9a9a"
            if abs(new - old) > 1:
                arrow(ax, (old, y), (new, y), color, 4)
            ax.scatter([old], [y], s=130, color="white", edgecolor=color, lw=2.5, zorder=3)
            if abs(new - old) <= 1:
                ax.text(old, y + 0.24, f"{old:.0f} %, não muda", ha="center", fontsize=13)
            else:
                side = 1 if new > old else -1
                ax.text(old - 2.5 * side, y, f"{old:.0f} %", ha="right" if side > 0 else "left", va="center", fontsize=13, color=MUTED)
                ax.text(new + 1.5 * side, y, f"{new:.0f} %", ha="left" if side > 0 else "right", va="center", fontsize=14.5, fontweight="bold")
            if ax is axes[0]:
                ax.text(4, y, s, ha="right", va="center", fontsize=16, fontweight="bold")
        ax.set(xlim=(6, 119), ylim=(-0.6, len(LOADS) - 0.35), yticks=[], xticks=range(20, 101, 20))
        ax.set_title(title, fontsize=16, fontweight="bold")
        ax.set_xlabel("demanda atendida (%), média das cinco sementes", fontsize=12.5)
        ax.grid(axis="x", color="#eeeeee")
        ax.set_axisbelow(True)
        for side in ("top", "left", "right"):
            ax.spines[side].set_visible(False)
    fig.legend(handles=[plt.Line2D([], [], marker="o", ls="", mfc="white", mec=MUTED, mew=2.5, ms=11, label="RDL-N1 em uso (B3)"),
                        plt.Line2D([], [], color=BLUE, lw=4, label="sobe com o termo medido (B3F)"),
                        plt.Line2D([], [], color=ORANGE, lw=4, label="cai com o termo medido (B3F)")],
               loc="lower center", ncol=3, frameon=False, fontsize=13.5)
    fig.subplots_adjust(left=0.06, right=0.99, top=0.93, bottom=0.2, wspace=0.05)
    save(fig, "pr22_fatias")


def draw_conflict(found):
    """O mesmo conflito em duas cargas: no S8 a medida vence; em duas sementes da S8E, o termo de vazão a supera."""
    s8 = [d for d in found if d["load"] == "S8" and d["measured"] and d["caps"] == [40, 79]]
    lost = [d for d in found if d["measured"] and d["win"] != d["points"]]
    if any(d["win"] != 40 for d in s8) or {(d["load"], d["seed"]) for d in lost} != {("S8E", 18501), ("S8E", 18502)}:
        raise SystemExit("o conflito não é o que a figura mostra")
    if any(d["caps"] != [40, 90] or d["win"] != 90 for d in lost):
        raise SystemExit("S8E: outro par de tetos")

    def gap(ds, high, terms):
        return median(sum(d["parts"][high][k] - d["parts"][40][k] for k in terms) for d in ds)
    fig, ax = plt.subplots(figsize=(17, 8.6))
    for y, ds, high, name, color, pale, end in (
            (6.1, s8, 79, f"S8: {len(s8)} disputas, uma por semente", BLUE, PALE_BLUE, "fica 40 %:\na medida decide"),
            (1.6, lost, 90, f"S8E: {len(lost)} disputas, em duas das cinco sementes", ORANGE, PALE_ORANGE, "fica 90 %:\na medida perde")):
        a, b = (median(d["score"][v] for d in ds) for v in (high, 40))
        sla, rest = gap(ds, high, ("sla",)), gap(ds, high, ("throughput", "energy", "priority", "stability"))
        ax.text(0.3, y + 2.0, name, fontsize=16, fontweight="bold")
        box(ax, (1.9, y + 0.95), f"RANSlicer pede\nteto de {high} %", "white", "#777777", 14, width=3.0)
        box(ax, (1.9, y - 0.95), "ISAC Radar pede\nteto de 40 %", "white", "#777777", 14, width=3.0)
        box(ax, (5.3, y), "conflito:\no mesmo teto\nda fatia eMBB", "white", "#777777", 14, True, width=2.5, height=1.3)
        box(ax, (9.3, y + 0.95), f"nota medida da fatia pior atendida (mediana)\n{high} %: {br(a, 2)}   ·   40 %: {br(b, 2)}", PALE_BLUE, BLUE, 13.5, width=4.5)
        box(ax, (9.3, y - 0.95), "outros termos (vazão, energia, prioridade)\njuntos, favorecem o teto maior", YELLOW, "#8a6d00", 13, width=4.5)
        ax.text(11.7, y + 0.95, f"{br(-sla, 2)} a favor\nde 40 %", fontsize=13, va="center", fontweight="bold", color=BLUE)
        ax.text(11.7, y - 0.95, f"{br(rest, 2)} a favor\nde {high} %", fontsize=13, va="center", fontweight="bold", color=ORANGE)
        box(ax, (15.4, y), end, pale, color, 14.5, True, width=2.6, height=1.2)
        for p, q in (((3.45, y + 0.7), (4.0, y + 0.3)), ((3.45, y - 0.7), (4.0, y - 0.3)), ((6.6, y + 0.3), (7.0, y + 0.75)),
                     ((6.6, y - 0.3), (7.0, y - 0.75)), ((13.35, y + 0.75), (14.05, y + 0.3)), ((13.35, y - 0.75), (14.05, y - 0.3))):
            arrow(ax, p, q, MUTED, 2.2)
    ax.plot([0.3, 16.7], [3.95] * 2, color="#dddddd", lw=1.2)
    ax.set(xlim=(0.1, 16.9), ylim=(-0.1, 8.6))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr22_conflito")


def draw_knowledge(found):
    used = [d for d in found if d["measured"]]
    pairs = [d for d in found if not d["measured"] and len(d["caps"]) == 2]
    first = [d for d in found if not d["measured"] and len(d["caps"]) == 3]
    high = sum(d["win"] == d["caps"][-1] for d in pairs)
    lanes = [("quanto cada fatia recebeu\ncom cada teto (KPM, 30 s)", "Preferir o teto em que a\nfatia pior atendida fica melhor", "entra na nota no\nlugar do termo de SLA",
              f"{len(used)} disputas\na escolha seguiu a medida em {sum(d['win'] == d['points'] for d in used)}", BLUE, PALE_BLUE),
             ("um dos tetos nunca testado,\nou medida de mais de 30 s", "Sem medida dos dois tetos,\nvale o termo original", "a mesma do B3\nnaquela disputa",
              f"{len(first)} disputas no início, antes de medir\n{len(pairs)} depois; o teto alto venceu em {high}", "#777777", "#f1f1f1")]
    fig, ax = plt.subplots(figsize=(17, 5.6))
    xs, widths = (1.85, 6.0, 9.75, 13.7), (3.3, 3.8, 2.9, 4.2)
    for x, text in zip(xs, ("A RDL sabe", "Regra", "Decisão", "Quantas vezes")):
        box(ax, (x, 4.65), text, "#3d3d3d", "#3d3d3d", 16, True, "white")
    for y, (*lane, edge, pale) in zip((3.1, 1.0), lanes):
        for i, (x, w, text) in enumerate(zip(xs, widths, lane)):
            box(ax, (x, y), text, (pale, YELLOW, pale, "white")[i], (edge, "#8a6d00", edge, "#777777")[i], 13.5, i == 1, INK, w, 1.35)
            if i:
                arrow(ax, (xs[i - 1] + widths[i - 1] / 2 + 0.06, y), (x - w / 2 - 0.06, y), MUTED, 2.4)
    ax.set(xlim=(0, 15.95), ylim=(0.1, 5.1))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr22_conhecimento_usado")
    print("medidas", len(used), "início", len(first), "sem medida depois", len(pairs), "alto", high)


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/runs"
    analysis = json.loads(ANALYSIS.read_text(encoding="utf-8"))
    runs22 = analysis["execucoes"]
    if len(runs22) != 75 or not all(r["valida"] for r in runs22):
        raise SystemExit("a análise não tem as 75 execuções válidas")
    all_disputes = disputes(folder)
    draw_results(runs22, analysis["criterio"]["comparacoes"])
    draw_slices(runs22)
    draw_conflict(all_disputes)
    draw_knowledge(all_disputes)
