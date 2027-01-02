#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Gráficos, grafo e tabela por execução do pré-registro 26 (regra ajustada à rede, até 30 sementes).

Tudo sai dos dois JSON da análise registrada. O roteiro para se os dados deixarem de sustentar o que a figura diz.

    python3 scripts/figuras_pr26.py
"""
import csv
import json
import sys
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

REPORTS = ROOT / "reports/avaliacao"
ANALYSIS = REPORTS / "rdl_n1_pr26_resultado_20270102.json"
DISPUTES = REPORTS / "rdl_n1_pr26_disputas_20270102.json"
TABLE = REPORTS / "rdl_n1_pr26_execucoes_20270102.csv"
LOADS = ("S8", "S8B", "S8C", "S8D", "S8E")
OTHERS = ("S1", "S2", "S3", "S4", "S5", "S6", "S7")
ARMS = (("B2", GRAY, "prioridade fixa (B2)"), ("B3", "#8fbbe8", "RDL-N1, regra fixa (B3)"), ("B3F", BLUE, "RDL-N1, regra ajustada à rede (B3F)"))
MARKS = {"melhor": ("▲ melhor", BLUE), "pior": ("▼ pior", ORANGE), "igual": ("= igual", MUTED), "inconclusivo": ("± inconclusivo", MUTED),
         "incompleto": ("incompleto", MUTED)}


def value(r, key):
    return r["satisfacao"] if key == "satisfacao" else r["reversoes"]["total"]


def verdict(x, key):
    """Satisfação: o veredito registrado. Reversões: o lado do intervalo de 95 %, sem margem, porque menos é melhor."""
    if key == "satisfacao" or x["veredito"] == "incompleto":
        return x["veredito"]
    low, high = x["ic95"]
    return "melhor" if high < 0 else "pior" if low > 0 else "igual" if low == high == 0 else "inconclusivo"


def panel(ax, rows, comp, scenarios, arms, key, top, digits):
    width = 0.8 / len(arms)
    for i, s in enumerate(scenarios):
        means = []
        for j, (arm, color, _) in enumerate(arms):
            m = mean(value(r, key) for r in rows if (r["cenario"], r["braco"]) == (s, arm))
            x = i + (j - (len(arms) - 1) / 2) * width
            ax.bar(x, m, width * 0.94, color=color, zorder=2)
            ax.text(x, m + top * 0.012, br(m, digits), ha="center", fontsize=13.5, fontweight="bold" if arm == "B3F" else "normal")
            means.append(m)
        names = ("B3", "B2") if len(arms) == 3 else ("B2",)
        for k, other in enumerate(names):
            mark, color = MARKS[verdict(comp[s][key][other], key)]
            ax.text(i, max(means) + top * (0.16 - 0.065 * k if len(names) == 2 else 0.095), f"contra {other}: {mark}" if len(names) == 2 else mark,
                    ha="center", fontsize=12.5, fontweight="bold", color=color)
    ax.set(ylim=(0, top * 1.14), yticks=[], xticks=range(len(scenarios)), xlim=(-0.55, len(scenarios) - 0.45))
    ax.set_xticklabels(scenarios, fontsize=16, fontweight="bold")
    ax.tick_params(length=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)


def draw(rows, comp, key, name, title, tops, digits):
    fig, axes = plt.subplots(2, 1, figsize=(16, 12.4))
    panel(axes[0], rows, comp, LOADS, ARMS, key, tops[0], digits)
    panel(axes[1], rows, comp, OTHERS, (ARMS[0], ARMS[2]), key, tops[1], digits)
    axes[0].set_title(f"{title}: com disputa de cota entre fatias, B3F contra B3 e B2", fontsize=17, fontweight="bold", loc="left", pad=12)
    axes[1].set_title(f"{title}: sem essa disputa, B3F contra B2", fontsize=17, fontweight="bold", loc="left", pad=12)
    fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, fc=c, label=n) for _, c, n in ARMS], loc="lower center", ncol=3, frameon=False, fontsize=15)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.95, bottom=0.09, hspace=0.25)
    save(fig, name)


def draw_graph(found):
    """O que a RDL sabe em cada disputa de teto, a regra, e quantas vezes isso agiu."""
    measured = [d for d in found if d["medida"]]
    follow = [d for d in measured if d["venceu"] == d["medida_aponta"]]
    against = [d for d in measured if d["venceu"] != d["medida_aponta"]]
    blind = [d for d in found if not d["medida"]]
    first = [d for d in blind if len(d["tetos"]) == 3]
    later = [d for d in blind if len(d["tetos"]) == 2]
    high = sum(d["venceu"] == d["tetos"][-1] for d in later)
    by = {c: sum(d["carga"] == c for d in against) for c in LOADS}
    if {c for c, n in by.items() if n} != {"S8D", "S8E"} or any(d["medida_aponta"] != 40 for d in against):
        raise SystemExit("as disputas não são o que a figura mostra")
    if len(first) + len(later) != len(blind) or len(first) != 125 or any(d["venceu"] != 35 for d in first):
        raise SystemExit("as disputas sem medida não são o que a figura mostra")
    fig, ax = plt.subplots(figsize=(17, 9.6))
    box(ax, (2.1, 7.3), "RANSlicer pede\nteto de 56 a 90 %", "white", "#777777", 15, width=3.5, height=1.2)
    box(ax, (2.1, 3.1), "ISAC Radar pede\nteto de 40 %", "white", "#777777", 15, width=3.5, height=1.2)
    box(ax, (5.9, 5.2), f"disputa do\nmesmo teto\n{len(found)} em 125 execuções", "white", "#777777", 15, True, width=3.1, height=1.7)
    box(ax, (10.2, 7.3), f"a rede já foi medida\ncom os dois tetos\n{len(measured)} disputas", PALE_BLUE, BLUE, 15, True, width=3.5, height=1.7)
    box(ax, (10.2, 3.1), f"falta medida recente\n{len(blind)} disputas", YELLOW, "#8a6d00", 15, True, width=3.5, height=1.3)
    box(ax, (14.9, 8.5), f"a escolha seguiu a medida\n{len(follow)}", PALE_BLUE, BLUE, 15, True, width=4.1, height=1.2)
    box(ax, (14.9, 6.2), f"outros termos venceram a medida\n{len(against)}: {by['S8D']} na S8D e {by['S8E']} na S8E", PALE_ORANGE, ORANGE, 14, True, width=4.1, height=1.2)
    box(ax, (14.9, 4.1), f"primeira disputa, três pedidos\n{len(first)}: ficou o teto de 35 %", "#f1f1f1", "#777777", 14, width=4.1, height=1.2)
    box(ax, (14.9, 1.9), f"depois, entre dois pedidos\n{len(later)}: o teto alto venceu em {high}", "#f1f1f1", "#777777", 14, width=4.1, height=1.2)
    for a, b in (((3.9, 7.0), (4.9, 6.1)), ((3.9, 3.4), (4.9, 4.3)), ((7.5, 5.7), (8.4, 6.8)), ((7.5, 4.7), (8.4, 3.6)), ((12.0, 7.6), (12.8, 8.4)),
                 ((12.0, 7.0), (12.8, 6.3)), ((12.0, 3.4), (12.8, 4.0)), ((12.0, 2.8), (12.8, 2.0))):
        arrow(ax, a, b, MUTED, 2.4)
    ax.text(0.35, 0.55, "Na primeira disputa de cada execução, a RANSlicer pede 35 %, a ISAC Radar pede 40 % e a xApp de vazão da eMBB pede 80 %.", fontsize=13, color=INK)
    ax.set(xlim=(0.1, 17.1), ylim=(0.2, 9.4))
    ax.axis("off")
    fig.tight_layout()
    save(fig, "pr26_grafo_disputas")
    print({"disputas": len(found), "medidas": len(measured), "seguiu": len(follow), "contra": by, "primeiras": len(first), "depois": len(later), "alto": high})


def write_table(rows):
    with open(TABLE, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(("execucao", "cenario", "regra", "semente", "onde", "satisfacao", "reversoes", "comandos", "comandos_inseguros", "tempo_decisao_ms_mediana",
                    "tempo_decisao_ms_maximo"))
        for r in rows:
            w.writerow((r["execucao"], r["cenario"], r["braco"], r["semente"], "notebook" if r["commit"].startswith("5d47d46e") else "servidor",
                        r["satisfacao"], r["reversoes"]["total"], r["comandos"], r["comandos_inseguros_na_captura"], r["decisao_ms"]["mediana"],
                        r["decisao_ms"]["maximo"]))


if __name__ == "__main__":
    analysis = json.loads(ANALYSIS.read_text(encoding="utf-8"))
    new = [r for r in analysis["execucoes"] if r["valida"] and r["semente"] >= 26001]
    if len(new) != 680:
        raise SystemExit("a análise não tem as 680 execuções novas válidas")
    write_table(new)
    draw(new, analysis["criterio"]["comparacoes"], "satisfacao", "pr26_satisfacao", "Satisfação, maior é melhor", (1.0, 1.0), 2)
    draw(new, analysis["criterio"]["comparacoes"], "reversoes", "pr26_reversoes", "Reversões por execução, menos é melhor", (2.3, 19), 1)
    draw_graph(json.loads(DISPUTES.read_text(encoding="utf-8")))
