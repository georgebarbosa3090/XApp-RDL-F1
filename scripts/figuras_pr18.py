#!/usr/bin/env python3
"""Grafos e gráficos das duas correções da RDL-N1 no RIC real (pré-registro 18).

Satisfação e reversões vêm do JSON da análise registrada. Propostas, vencedores, pesos em vigor e vazão medida vêm do
registro da RDL em cada execução (``ric/kpm-probe_events.jsonl.gz``); a nota de cada pedido é refeita com a própria RDL.
O roteiro para se a nota refeita não der o vencedor registrado, ou se os dados deixarem de sustentar o que a figura diz.

    python3 scripts/figuras_pr18.py [pasta das execuções]
"""
import collections
import gzip
import json
import logging
import statistics
import sys
from pathlib import Path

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

ANALYSIS = ROOT / "reports/avaliacao/rdl_n1_pr18_resultado_20261224.json"
SCENARIOS = ("S8", "S1", "S7", "S6", "S3", "S8C", "S8D", "S8B")
ARMS = (("B2", GRAY, "prioridade fixa"), ("B3", "#8fbbe8", "RDL-N1 em uso"), ("B3TR", BLUE, "RDL-N1 com as duas correções"))
WORD = {"melhor": ("▲", BLUE), "pior": ("▼", ORANGE), "misto": ("±", MUTED), "igual": ("=", MUTED)}
FACTORY = {"sla": 0.40, "energy": 0.15}
FIXED = {"throughput": 0.25, "stability": 0.10, "priority": 0.10}
TERMS = (("sla", "SLA"), ("throughput", "vazão medida"), ("energy", "energia"), ("priority", "prioridade"))


def events(runs, scenario, seed):
    with gzip.open(runs / f"pr18_{scenario}_B3TR_seed{seed}/ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def disputes(runs, scenario):
    """Disputas de teto decididas com a vazão medida: os pedidos com as parcelas da nota, o vencedor e os pesos em vigor."""
    logging.disable(logging.CRITICAL)
    from src.conflict_types import XAppAction
    from src.core.reasoning import Reasoning
    out = []
    for seed in range(18401, 18406):
        weights, asked = dict(FACTORY), {}
        for e in events(runs, scenario, seed):
            if e["event"] == "a1_policy" and e["policy_type_id"] == 20001:
                policy = e.get("effective") or {}
                weights = {"sla": policy.get("sla_weight", 0.40), "energy": policy.get("energy_weight", 0.15)}
            if e["event"] != "window_decision":
                continue
            asked.update({p["id"]: p for p in e["proposals"]})
            for r in e["decision"].get("resolutions") or []:
                if r.get("throughput_term") != "measured":
                    continue
                options = {}
                for i in r["involved"]:
                    p = asked[i]
                    action = XAppAction(xapp_id=p["xapp_id"], action_id=i, node_id=p["node_id"], parameter=p["parameter"],
                                        value=p["value"], priority=p["priority"])
                    raw = Reasoning(None)._calculate_action_scores(action)
                    raw["throughput"] = r["throughput_scores"][i]
                    options[i] = {"xapp": p["xapp_id"], "cap": p["value"], "raw": raw}

                def winner(w, options=options):
                    total = {i: sum({**FIXED, **w}[k] * o["raw"][k] for k in ("sla", "energy", *FIXED)) for i, o in options.items()}
                    return max(total, key=total.get)
                if winner(weights) != r["winners"][0]:
                    raise SystemExit(f"{scenario} {seed}: a nota refeita não dá o vencedor registrado")
                out.append({"options": options, "winner": r["winners"][0], "factory": winner(FACTORY), "weights": weights,
                            "best_measured": max(options, key=lambda i: options[i]["raw"]["throughput"])})
    return out


def draw_results(rows, comparisons):
    fig, axes = plt.subplots(1, 2, figsize=(17, 13.5))
    for k, (ax, key, title, top) in enumerate(zip(axes, ("satisfacao", "reversoes"),
                                                  ("Satisfação: maior é melhor", "Reversões por execução: menos é melhor"), (1.0, 20.0))):
        for i, s in enumerate(SCENARIOS):
            y = (len(SCENARIOS) - 1 - i) * 1.55
            for dy, (arm, color, _) in zip((0.42, 0.0, -0.42), ARMS):
                v = [r[key] if k == 0 else r[key]["total"] for r in rows if (r["cenario"], r["braco"]) == (s, arm)]
                m = statistics.mean(v)
                ax.barh(y + dy, m / top, height=0.38, color=color, zorder=2)
                ax.text(m / top + 0.015, y + dy, br(m, 2 if k == 0 else 1), va="center", fontsize=12.5, color=INK if arm == "B3TR" else MUTED,
                        fontweight="bold" if arm == "B3TR" else "normal")
            for x, other in ((1.2, "B3"), (1.47, "B2")):
                verdict = comparisons[s][key][other]["veredito"]
                mark, color = WORD[verdict]
                ax.text(x, y, f"{mark} {verdict}", va="center", ha="center", fontsize=13.5, fontweight="bold", color=color)
            if k == 0:
                ax.text(-0.04, y, s, ha="right", va="center", fontsize=17, fontweight="bold")
            if i:
                ax.plot([0, 1.6], [y + 0.775] * 2, color="#e6e6e6", lw=1)
        head = (len(SCENARIOS) - 1) * 1.55 + 0.95
        ax.text(1.2, head, "contra a\nRDL em uso", ha="center", va="center", fontsize=12, color=MUTED)
        ax.text(1.47, head, "contra a\nprioridade", ha="center", va="center", fontsize=12, color=MUTED)
        ax.set(xlim=(-0.02, 1.62), ylim=(-0.8, head + 0.35))
        ax.set_title(title, fontsize=17, fontweight="bold", loc="left", pad=8)
        ax.axis("off")
    fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, fc=c, label=f"{a}: {n}") for a, c, n in ARMS], loc="lower center", ncol=3,
               frameon=False, fontsize=14)
    fig.subplots_adjust(left=0.05, right=0.99, top=0.95, bottom=0.05, wspace=0.04)
    save(fig, "pr18_resultados")


def draw_s8(found):
    """S8: o conflito, o que a vazão medida diz e o peso que decide."""
    def caps(d):
        return sorted((o["cap"] for o in d["options"].values()), reverse=True)
    pair, _ = collections.Counter(tuple(caps(d)) for d in found).most_common(1)[0]
    first = next(d for d in found if tuple(caps(d)) == pair)
    high, low = sorted(first["options"].values(), key=lambda o: -o["cap"])
    if any(d["options"][d["winner"]]["cap"] != caps(d)[0] or d["options"][d["best_measured"]]["cap"] != caps(d)[1]
           or d["weights"] != first["weights"] for d in found):
        raise SystemExit("S8: em alguma disputa o teto alto não venceu, ou não era o de menor vazão medida")
    fig = plt.figure(figsize=(17, 12))
    grid = fig.add_gridspec(2, 1, height_ratios=(1.1, 1), left=0.03, right=0.985, top=0.97, bottom=0.07, hspace=0.2)
    ax = fig.add_subplot(grid[0])
    box(ax, (1.9, 3.1), f"RANSlicer pediu\nteto de {high['cap']:g} %", PALE_ORANGE, ORANGE, 14, width=3.0)
    box(ax, (1.9, 0.9), f"ISAC Radar pede\nteto de {low['cap']:g} %", PALE_BLUE, BLUE, 14, width=3.0)
    box(ax, (6.1, 2.0), "conflito:\no mesmo teto da\nfatia eMBB", "white", "#777777", 14, True, width=2.7)
    box(ax, (10.0, 2.0), "nota da RDL\n(soma com pesos)", YELLOW, "#8a6d00", 14, True, width=2.9)
    box(ax, (10.0, 3.95), "vazão total medida:\n" + f"{low['cap']:g} % dá mais que {high['cap']:g} %", PALE_BLUE, BLUE, 13, width=3.7)
    box(ax, (10.0, 0.05), f"política A1 da rApp de energia:\npeso do SLA de 0,40 para {br(first['weights']['sla'], 2)}", PALE_ORANGE, ORANGE, 13, width=4.3)
    box(ax, (14.3, 2.0), f"fica o teto alto\nem {len(found)} de {len(found)} disputas", PALE_ORANGE, ORANGE, 14, True, width=3.2)
    for a, b, c in (((3.45, 2.85), (4.7, 2.3), MUTED), ((3.45, 1.15), (4.7, 1.7), MUTED), ((7.5, 2.0), (8.5, 2.0), MUTED),
                    ((10.0, 3.45), (10.0, 2.55), BLUE), ((10.0, 0.6), (10.0, 1.45), ORANGE), ((11.5, 2.0), (12.65, 2.0), ORANGE)):
        arrow(ax, a, b, c, 2.4)
    ax.set(xlim=(0.1, 16.1), ylim=(-0.6, 4.6))
    ax.axis("off")
    ax = fig.add_subplot(grid[1])
    ax.set_title(f"Quanto cada termo pesa a favor de um teto (diferença na nota entre {high['cap']:g} % e {low['cap']:g} %)", fontsize=16,
                 fontweight="bold", loc="left", pad=10)
    changed = sum(d["options"][d["factory"]]["cap"] == caps(d)[1] for d in found)
    for x0, name, w in ((0.0, "Com a política A1 (o que rodou)", first["weights"]), (1.0, "Com os pesos de fábrica (só a conta, não rodou)", FACTORY)):
        parts = [(label, {**FIXED, **w}[k] * (high["raw"][k] - low["raw"][k])) for k, label in TERMS]
        total = sum(v for _, v in parts)
        ax.text(x0 + 0.45, 5.1, name, ha="center", fontsize=14.5, fontweight="bold")
        for i, (label, v) in enumerate([*parts, ("soma", total)]):
            y = 4 - i - (0.25 if label == "soma" else 0)
            color = ORANGE if v > 0 else BLUE
            ax.barh(y, v * 2.2, left=x0 + 0.45, height=0.62, color=color, zorder=2)
            ax.text(x0 + 0.45 + v * 2.2 + (0.012 if v > 0 else -0.012), y, br(abs(v), 3), ha="left" if v > 0 else "right", va="center",
                    fontsize=13, fontweight="bold" if label == "soma" else "normal")
            ax.text(x0 + 0.12, y, label, ha="right", va="center", fontsize=14, fontweight="bold" if label == "soma" else "normal")
        ax.plot([x0 + 0.45] * 2, [-0.75, 4.5], color="#999999", lw=1.2, zorder=1)
        ax.text(x0 + 0.45, -1.15, f"vence {high['cap']:g} %" if total > 0 else f"venceria {low['cap']:g} %, em {changed} de {len(found)}", ha="center",
                fontsize=14.5, fontweight="bold", color=ORANGE if total > 0 else BLUE)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, fc=ORANGE, label=f"a favor de {high['cap']:g} %"),
                       plt.Rectangle((0, 0), 1, 1, fc=BLUE, label=f"a favor de {low['cap']:g} %")],
              loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=2, frameon=False, fontsize=13)
    ax.set(xlim=(-0.08, 1.85), ylim=(-1.5, 5.4))
    ax.axis("off")
    save(fig, "pr18_conflito_s8")
    return changed


def draw_knowledge(rows, found):
    new = [r for r in rows if r["braco"] == "B3TR"]
    measured, returns = (collections.defaultdict(list) for _ in range(2))
    for r in new:
        measured[r["cenario"]].append(r["correcoes"]["termo_medido"])
        returns[r["cenario"]].append(r["correcoes"]["retornos_na_trava"])
    if {s for s, v in measured.items() if any(v)} != {"S8", "S8B", "S8C", "S8D"} or {s for s, v in returns.items() if any(v)} != {"S1", "S6"}:
        raise SystemExit("as correções agiram em cenários diferentes dos da figura")
    changed = sum(d["options"][d["winner"]]["cap"] == min(o["cap"] for o in d["options"].values()) for x in found.values() for d in x)
    lanes = [("a vazão total medida\ncom cada teto", "Preferir o teto que\ndeu mais vazão", "soma na nota\ncom peso 0,25",
              f"S8, S8B, S8C e S8D: {sum(map(sum, measured.values()))} disputas\no menor teto venceu em {changed}"),
             ("qual xApp reduziu a\npotência por último", "Deixar a mesma xApp\ndesfazer a redução", "aceita a volta\nantes de 1 s",
              f"S1: {sum(returns['S1'])} vezes, em {sum(map(bool, returns['S1']))} de 10\nS6: {sum(returns['S6'])} vezes, em {sum(map(bool, returns['S6']))} de 5")]
    fig, ax = plt.subplots(figsize=(17, 5.6))
    xs, widths = (1.75, 5.6, 9.2, 13.25), (3.1, 3.1, 2.7, 4.0)
    for x, text in zip(xs, ("A RDL sabe", "Regra", "Decisão", "Onde agiu")):
        box(ax, (x, 4.65), text, "#3d3d3d", "#3d3d3d", 16, True, "white")
    for y, lane in zip((3.1, 1.0), lanes):
        for i, (x, w, text) in enumerate(zip(xs, widths, lane)):
            box(ax, (x, y), text, (PALE_BLUE, YELLOW, PALE_BLUE, "white")[i], (BLUE, "#8a6d00", BLUE, "#777777")[i], 13.5, i == 1, INK, w, 1.35)
            if i:
                arrow(ax, (xs[i - 1] + widths[i - 1] / 2 + 0.06, y), (x - w / 2 - 0.06, y), MUTED, 2.4)
    ax.set(xlim=(0, 15.4), ylim=(0.1, 5.1))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr18_conhecimento_usado")


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/runs"
    analysis = json.loads(ANALYSIS.read_text(encoding="utf-8"))
    runs18 = analysis["execucoes"]
    if len(runs18) != 135 or not all(r["valida"] for r in runs18):
        raise SystemExit("a análise não tem as 135 execuções válidas")
    by_load = {s: disputes(folder, s) for s in ("S8", "S8Bx04", "S8Cx04", "S8Dx04")}
    draw_results(runs18, analysis["criterio"]["comparacoes"])
    print("S8: pesos de fábrica dariam o menor teto em", draw_s8(by_load["S8"]), "de", len(by_load["S8"]))
    draw_knowledge(runs18, by_load)
    print({s: len(d) for s, d in by_load.items()})
