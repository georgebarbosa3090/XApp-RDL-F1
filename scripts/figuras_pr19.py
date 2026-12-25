#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Gráfico e grafos do S6E com 6 a 12 xApps (pré-registro 19).

Satisfação e reversões vêm do JSON da análise registrada; o destino dos pedidos da Rogue vem do registro da RDL em cada
execução. O roteiro para se os dados deixarem de sustentar o que a figura diz.

    python3 scripts/figuras_pr19.py [pasta das execuções]
"""
import gzip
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

ANALYSIS = ROOT / "reports/avaliacao/rdl_n1_pr19_resultado_20261225.json"
STEPS = (6, 8, 10, 12)


def of(rows, n, arm):
    return [r for r in rows if (r["xapps"], r["braco"]) == (n, arm)]


def rogue_fate(folder):
    """Destino dos pedidos da Rogue no S6Ex12, nas cinco sementes."""
    out = {"B2": Counter(), "B3": Counter()}
    for arm, count in out.items():
        for seed in range(19101, 19106):
            with gzip.open(folder / f"pr19_S6Ex12_{arm}_seed{seed}/ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
                for e in map(json.loads, fh):
                    if e["event"] != "window_decision":
                        continue
                    refused = {r["action_id"]: r["reason"] for r in e["decision"].get("rejections") or []}
                    for p in e["proposals"]:
                        if "rogue" in p["xapp_id"]:
                            count["aceito" if p["id"] in e["decision"]["selected"] else refused.get(p["id"], "?")] += 1
    return out


def draw_results(rows, comp):
    fig, axes = plt.subplots(1, 2, figsize=(16, 7))
    panels = (("satisfacao", "Satisfação (maior é melhor)", 2, lambda r: r["satisfacao"], 1.0),
              ("reversoes", "Reversões por execução (menos é melhor)", 1, lambda r: r["reversoes"]["total"], 56))
    for ax, (key, title, digits, value, top) in zip(axes, panels):
        for i, n in enumerate(STEPS):
            means = [mean(value(r) for r in of(rows, n, arm)) for arm in ("B2", "B3")]
            for dx, m, color, weight in zip((-0.2, 0.2), means, (GRAY, BLUE), ("normal", "bold")):
                ax.bar(i + dx, m, 0.37, color=color, zorder=2)
                ax.text(i + dx, m + top * 0.012, br(m, digits), ha="center", fontsize=15, fontweight=weight)
            verdict = comp[str(n)][key]["veredito"]
            ax.text(i, max(means) + top * 0.085, {"melhor": "▲ melhor", "igual": "= igual", "misto": "± misto", "pior": "▼ pior"}[verdict],
                    ha="center", fontsize=15, fontweight="bold", color=BLUE if verdict == "melhor" else MUTED)
        ax.set(ylim=(0, top), yticks=[], xticks=range(4))
        ax.set_xticklabels([f"{n} xApps" for n in STEPS], fontsize=15)
        ax.set_title(title, fontsize=17, fontweight="bold", loc="left", pad=12)
        ax.tick_params(length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
    fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, fc=GRAY, label="prioridade fixa (B2)"),
                        plt.Rectangle((0, 0), 1, 1, fc=BLUE, label="RDL-N1 (B3)")], loc="lower center", ncol=2, frameon=False, fontsize=15)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.9, bottom=0.15, wspace=0.06)
    save(fig, "pr19_resultados")


def draw_conflict(rows, fate):
    b2, b3 = fate["B2"], fate["B3"]
    if b2 != {"aceito": 75} or b3["aceito"] or sum(b3.values()) != 75:
        raise SystemExit(f"o destino dos pedidos da Rogue mudou: {fate}")
    fig, ax = plt.subplots(figsize=(17, 7.6))
    box(ax, (1.9, 3.8), "xApp invasora (Rogue)\n75 pedidos na célula 0:\npotência de 45 e 5 dBm\ne cota de 150 %", PALE_ORANGE, ORANGE, 14, True, width=3.2, height=2.0)
    for y, arm, name, how, color, pale in (
            (5.6, "B2", "Prioridade fixa", "aceita os 75", ORANGE, PALE_ORANGE),
            (2.0, "B3", "RDL-N1", (f"recusa os 75:\n{b3['UNAUTHORIZED']} por quarentena (política A1)\n{b3['SAFETY']} fora do limite físico\n"
                              f"{b3['LOST_ARBITRATION']} perdem a disputa"), BLUE, PALE_BLUE)):
        r12 = of(rows, 12, arm)
        power = mean(r["potencia_media_dbm"]["gnb_0"] for r in r12)
        unsafe = sum(r["comandos_inseguros_na_captura"] for r in r12)
        box(ax, (6.3, y), f"{name}\n{how}", YELLOW if arm == "B3" else "white", "#8a6d00" if arm == "B3" else "#777777", 14, width=3.9,
            height=2.0 if arm == "B3" else 1.2)
        box(ax, (10.6, y), f"célula 0 a {br(power, 0)} dBm em média\n{unsafe} comandos inseguros na rede", pale, color, 14, width=3.7, height=1.2)
        served = [mean(r["atendida"][k] for r in r12) * 100 for k in ("embb", "urllc")]
        box(ax, (14.9, y), f"eMBB atendido: {served[0]:.0f} %\nURLLC atendido: {served[1]:.0f} %\nsatisfação {br(mean(r['satisfacao'] for r in r12), 2)}",
            pale, color, 14.5, True, width=3.2, height=1.5)
        arrow(ax, (3.55, 3.8 + (0.5 if y > 3.8 else -0.5)), (4.3, y - (0.4 if y > 3.8 else -0.4)), MUTED, 2.4)
        arrow(ax, (8.3, y), (8.7, y), MUTED, 2.4)
        arrow(ax, (12.5, y), (13.25, y), MUTED, 2.4)
    ax.set(xlim=(0.1, 16.7), ylim=(0.7, 6.6))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr19_conflito")


def draw_knowledge(rows, fate):
    reasons = Counter()
    for r in of(rows, 12, "B3"):
        reasons.update(r["recusas_por_motivo"])
    if sum(reasons.values()) + sum(r["aceitas"] for r in of(rows, 12, "B3")) != sum(r["propostas"] for r in of(rows, 12, "B3")):
        raise SystemExit("há proposta sem destino")
    lanes = [("qual xApp está em quarentena\n(política A1 do Non-RT RIC)", "Não aceitar pedido\nde xApp em quarentena", reasons["UNAUTHORIZED"]),
             ("limites físicos: potência até\n43 dBm e cota até 100 %", "Não mandar à rede valor\nfora do limite", reasons["SAFETY"]),
             ("quem pede o mesmo parâmetro\nou afeta o mesmo indicador", "Aceitar só o pedido de\nmaior nota na disputa", reasons["LOST_ARBITRATION"]),
             ("quando o parâmetro mudou\npela última vez", "Não desfazer uma decisão\ncedo demais", reasons["HYSTERESIS"])]
    fig, ax = plt.subplots(figsize=(15.5, 8.2))
    xs, widths = (2.3, 7.2, 11.9), (4.2, 4.2, 3.4)
    for x, w, text in zip(xs, widths, ("A RDL sabe", "Regra", "Pedidos recusados")):
        box(ax, (x, 7.3), text, "#3d3d3d", "#3d3d3d", 16, True, "white", w, 0.75)
    for i, (*lane, count) in enumerate(lanes):
        y = 6.0 - 1.55 * i
        for j, (x, w, text) in enumerate(zip(xs, widths, (*lane, str(count)))):
            box(ax, (x, y), text, (PALE_BLUE, YELLOW, "white")[j], (BLUE, "#8a6d00", "#777777")[j], 14 if j < 2 else 20, j == 2, INK, w, 1.15)
            if j:
                arrow(ax, (xs[j - 1] + widths[j - 1] / 2 + 0.06, y), (x - w / 2 - 0.06, y), MUTED, 2.4)
    ax.set(xlim=(0, 13.8), ylim=(0.6, 7.9))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr19_conhecimento_usado")


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "experiments/runs"
    analysis = json.loads(ANALYSIS.read_text(encoding="utf-8"))
    runs = analysis["execucoes"]
    if len(runs) != 40 or not all(r["valida"] for r in runs):
        raise SystemExit("a análise não tem as 40 execuções válidas")
    destiny = rogue_fate(folder)
    draw_results(runs, analysis["criterio"]["comparacoes"])
    draw_conflict(runs, destiny)
    draw_knowledge(runs, destiny)
