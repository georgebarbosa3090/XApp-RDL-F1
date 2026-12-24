#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Projeção do crescimento da RDL a partir de ``medir_decisao.py`` (docs/01, Parte C).

Ajusta ``tempo = células * (a + b * propostas por célula)`` às medianas medidas e o mesmo para as idas ao SDL. Fora da
faixa medida, o resultado é **projeção**, não medida. O modelo supõe um núcleo por partição e não inclui a conversa
entre partições vizinhas, que ainda não existe.

Uso: python scripts/escala/projetar.py docs/assets/escala/medidas_20261217.json --figura docs/figures/03_escala/...png
"""
import argparse
import json
import math
from pathlib import Path

SCENARIOS = [("hoje (S8)", 1, 4, 3), ("campus", 7, 20, 100), ("bairro", 57, 20, 100), ("cidade", 300, 20, 100),
             ("metrópole", 1000, 20, 100)]          # células, propostas por célula, UEs por célula
WINDOW_MS, TARGET_MS, PARTITION = 200.0, 100.0, 19
SLICES, COHORTS, MEASURED = 4, 12, 7                # fatias e grupos de UEs por célula; células medidas por UE


def fit(rows, key):
    """Mínimos quadrados do valor por célula contra as propostas por célula."""
    pts = [(r["por_celula"], r[key] / r["celulas"]) for r in rows]
    mx, my = (sum(p[i] for p in pts) / len(pts) for i in (0, 1))
    b = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)
    return my - b * mx, b


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("medidas")
    p.add_argument("--saida", default="")
    p.add_argument("--figura", default="")
    a = p.parse_args()
    data = json.loads(Path(a.medidas).read_text(encoding="utf-8"))
    rows, trip = data["decisao"], data["sdl_ms"]["uma_chave_mediana"]
    cpu, sdl = fit(rows, "decisao_ms_mediana"), fit(rows, "idas_sdl_mediana")

    def cpu_ms(c, q):
        return c * (cpu[0] + cpu[1] * q)

    def now_ms(c, q):
        return cpu_ms(c, q) + c * (sdl[0] + sdl[1] * q) * trip

    def split_ms(c, q):
        return cpu_ms(min(c, PARTITION), q)

    out = {"natureza": "projeção a partir de carga sintética; não é medida de rede",
           "modelo": {"cpu_ms_por_celula": {"a": round(cpu[0], 4), "b": round(cpu[1], 4)},
                      "idas_sdl_por_celula": {"a": round(sdl[0], 3), "b": round(sdl[1], 3)}, "ida_sdl_ms": trip},
           "erro_do_ajuste": [{"celulas": r["celulas"], "por_celula": r["por_celula"], "medido_ms": r["decisao_ms_mediana"],
                               "ajustado_ms": round(cpu_ms(r["celulas"], r["por_celula"]), 1)} for r in rows],
           "cenarios": [], "celulas_por_particao": []}
    for name, c, q, ues in SCENARIOS:
        n = math.ceil(c / PARTITION)
        out["cenarios"].append({"cenario": name, "celulas": c, "propostas_por_celula": q, "ues": c * ues,
                                "hoje_ms": round(now_ms(c, q), 1), "em_lote_ms": round(cpu_ms(c, q), 1),
                                "particoes": n, "particionada_ms": round(split_ms(c, q), 1),
                                "arestas_por_ue": c * (6 + SLICES + ues * (2 + MEASURED)),
                                "arestas_por_grupo": c * (6 + SLICES + COHORTS * 2)})
    for q in (4, 20, 100):
        out["celulas_por_particao"].append({"propostas_por_celula": q, "hoje": int(TARGET_MS // now_ms(1, q)),
                                            "em_lote": int(TARGET_MS // cpu_ms(1, q))})
    text = json.dumps(out, ensure_ascii=False, indent=1)
    print(text)
    if a.saida:
        Path(a.saida).write_text(text + "\n", encoding="utf-8")
    if a.figura:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        ink, muted, grid = "#1f1f1e", "#5f5e5a", "#e6e5df"
        xs = [10 ** (i / 40) for i in range(121)]
        fig, ax = plt.subplots(figsize=(8.6, 4.9), dpi=160)
        series = [("RDL de hoje, uma só", "#eb6834", lambda c: now_ms(c, 20), 19),
                  ("uma só, gravando em lote", "#2a78d6", lambda c: cpu_ms(c, 20), 19),
                  (f"dividida em partições de {PARTITION} células", "#1baf7a", lambda c: split_ms(c, 20), 19)]
        for label, color, fn, limit in series:
            ax.plot([x for x in xs if x <= limit], [fn(x) for x in xs if x <= limit], color=color, lw=2, label=label)
            ax.plot([x for x in xs if x >= limit], [fn(x) for x in xs if x >= limit], color=color, lw=2, ls=(0, (4, 3)))
            ax.annotate(f"{fn(1000) / 1000:.1f} s".replace(".", ",") if fn(1000) >= 1000 else f"{fn(1000):.0f} ms",
                        (1000, fn(1000)), xytext=(6, 0), textcoords="offset points", va="center", color=ink, fontsize=9)
        m = [r for r in rows if r["por_celula"] == 20]
        ax.plot([r["celulas"] for r in m], [r["decisao_ms_mediana"] for r in m], "o", ms=8, color="#2a78d6", mec="white",
                mew=2, label="medido (só processamento)", zorder=5)
        ax.axhline(WINDOW_MS, color=muted, lw=1)
        ax.text(1.05, WINDOW_MS * 1.12, "janela de decisão: 200 ms", color=muted, fontsize=9)
        ax.set(xscale="log", yscale="log", xlim=(0.88, 1000), xlabel="células (20 propostas por célula em cada janela)",
               ylabel="tempo da decisão (ms, mediana)")
        ax.set_xticks([1, 7, 19, 57, 300, 1000], ["1", "7", "19", "57", "300", "1000"])
        ax.set_yticks([1, 10, 100, 1000, 10000], ["1", "10", "100", "1.000", "10.000"])
        ax.minorticks_off()
        ax.grid(color=grid, lw=0.8)
        ax.tick_params(colors=muted, length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.set_axisbelow(True)
        ax.legend(frameon=False, fontsize=9, loc="lower right", labelcolor=ink)
        fig.text(0.01, 0.01, "Linha cheia: ajuste na faixa medida. Tracejada: projeção. Laranja soma as idas ao Redis (0,155 ms cada). Sem a conversa entre partições.", color=muted, fontsize=8)
        fig.tight_layout(rect=(0, 0.03, 0.97, 1))
        fig.savefig(a.figura)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
