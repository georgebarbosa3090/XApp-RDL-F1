#!/usr/bin/env python3
"""Gráficos e agregados da decisão da RDL, da percepção à ação na RAN, e do refinamento.

Entradas: dados/execucoes.json (analise_campanha.py) e dados/tempos_cadeia.json (tempos_cadeia.py).
Saídas: figuras/decisao_por_cenario, tempo_etapas_area, correlacao_decisao, correlacao_matriz,
intervalo_controls, linha_decisao_malha_fechada; dados/decisao_resumo.json.
Uso: python graficos_decisao.py --repo ~/XApp-RDL-F1 --dados dados --out figuras
"""
from __future__ import annotations

import argparse
import json
import math
import statistics as st
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

AZUL, LARANJA, AQUA, AMARELO, MAGENTA = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"
TINTA, TINTA2, GRADE, SUPERFICIE = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"
CEN = ["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"]
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRADE, "axes.labelcolor": TINTA2,
    "xtick.color": TINTA2, "ytick.color": TINTA2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRADE, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "figure.facecolor": SUPERFICIE, "axes.facecolor": SUPERFICIE, "savefig.facecolor": SUPERFICIE,
    "legend.frameon": False, "axes.titlesize": 9.5, "axes.titlecolor": TINTA,
})


def fmt(v, c=2):
    return f"{v:.{c}f}".replace(".", ",")


def salvar(fig, out, nome):
    fig.tight_layout()
    fig.savefig(out / f"{nome}.pdf")
    fig.savefig(out / f"{nome}.png", dpi=160)
    plt.close(fig)


def pearson(x, y):
    n = len(x)
    if n < 3:
        return float("nan")
    mx, my = st.mean(x), st.mean(y)
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return float("nan") if sx == 0 or sy == 0 else sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)


def rotulo(modo, cen):
    return cen if modo == "catalog" else "S8 MF"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--dados", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    rows = json.loads((a.dados / "execucoes.json").read_text(encoding="utf-8"))
    tempos = json.loads((a.dados / "tempos_cadeia.json").read_text(encoding="utf-8"))
    grupos = [("catalog", c) for c in CEN] + [("xapps", "S8")]
    resumo = {}

    # 1. Tempo médio de decisão da RDL por cenário (todas as decisões, inclusive sem Control) ----------------
    med, dp, ns, rot = [], [], [], []
    for m, c in grupos:
        v = [d["decision_wall_ms"] for r in rows if r["mode"] == m and r["scenario"] == c
             for d in r["decisions"] if isinstance(d.get("decision_wall_ms"), (int, float))]
        if not v:
            continue
        rot.append(rotulo(m, c)); med.append(st.mean(v)); dp.append(st.pstdev(v)); ns.append(len(v))
        resumo[rotulo(m, c)] = {"decisao_media_ms": st.mean(v), "decisao_mediana_ms": st.median(v), "decisao_dp_ms": st.pstdev(v), "n": len(v)}
    fig, ax = plt.subplots(figsize=(6.6, 2.9))
    xs = range(len(rot))
    ax.bar(xs, med, color=[AZUL if r != "S8 MF" else LARANJA for r in rot], width=0.6)
    ax.errorbar(xs, med, yerr=dp, fmt="none", ecolor=TINTA2, elinewidth=0.8, capsize=3)
    for i, (mm, n) in enumerate(zip(med, ns)):
        ax.text(i, mm + dp[i] + 0.15, f"{fmt(mm)}\nn={n}", ha="center", va="bottom", fontsize=7, color=TINTA)
    ax.set_xticks(list(xs), rot)
    ax.set_ylabel("tempo de decisão (ms)")
    ax.set_title("Tempo médio de decisão da RDL por cenário (barra = desvio-padrão)", loc="left")
    ax.set_ylim(0, max(m + d for m, d in zip(med, dp)) * 1.45)
    ax.grid(axis="x", visible=False)
    salvar(fig, a.out, "decisao_por_cenario")

    # 2. Composição do tempo KPM -> ação na RAN por etapa (área empilhada, mediana por cenário) ----------------
    etapas = [("percepcao_ms", "percepção (E2Term → xApp)", AZUL), ("decisao_xapp_ms", "na xApp (decisão + codificação)", LARANJA),
              ("despacho_ms", "despacho (xApp → E2Term → fio)", AQUA), ("nori_ack_ms", "aplicação + ACK no NORI", AMARELO)]
    gr_t = [(m, c) for m, c in grupos if any(t["mode"] == m and t["scenario"] == c for t in tempos)]
    camadas = {k: [] for k, _, _ in etapas}
    tot = []
    for m, c in gr_t:
        ts_ = [t for t in tempos if t["mode"] == m and t["scenario"] == c]
        for k, _, _ in etapas:
            v = [max(0.0, t[k]) for t in ts_ if isinstance(t.get(k), (int, float))]
            camadas[k].append(st.median(v) if v else 0.0)
        tot.append(st.median([t["kpm_a_ran_ms"] for t in ts_]))
        resumo.setdefault(rotulo(m, c), {})["kpm_a_ran_mediana_ms"] = tot[-1]
    fig, ax = plt.subplots(figsize=(6.6, 2.9))
    x = list(range(len(gr_t)))
    ax.stackplot(x, *[camadas[k] for k, _, _ in etapas], colors=[c for _, _, c in etapas], alpha=0.9,
                 labels=[n for _, n, _ in etapas], edgecolor=SUPERFICIE, linewidth=1)
    ax.plot(x, tot, color=TINTA, lw=1.2, marker="o", ms=3.5, label="total medido (KPM no fio → Control no fio)")
    ax.set_xticks(x, [rotulo(m, c) for m, c in gr_t])
    ax.set_ylabel("ms (mediana)")
    ax.set_title("Da percepção à ação na RAN: quanto cada etapa custa", loc="left")
    ax.legend(loc="upper left", fontsize=7, ncol=2)
    ax.set_ylim(0, max(tot) * 1.6)
    salvar(fig, a.out, "tempo_etapas_area")

    # 3. Correlação: decisão × número de propostas (e conflitos) ------------------------------------------------
    dec = [(d["decision_wall_ms"], len_p, len(d["conflicts"]), r["mode"]) for r in rows for d in r["decisions"]
           for len_p in [d["proposals"]] if isinstance(d.get("decision_wall_ms"), (int, float))]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(6.8, 2.8), sharey=True)
    for modo, cor, nome in (("catalog", AZUL, "catálogo"), ("xapps", LARANJA, "malha fechada")):
        p = [(x[1], x[0]) for x in dec if x[3] == modo]
        q = [(x[2], x[0]) for x in dec if x[3] == modo]
        a1.scatter([u for u, _ in p], [v for _, v in p], s=16, alpha=0.6, color=cor, edgecolor=SUPERFICIE, linewidth=0.6, label=nome)
        a2.scatter([u for u, _ in q], [v for _, v in q], s=16, alpha=0.6, color=cor, edgecolor=SUPERFICIE, linewidth=0.6)
    r_p = pearson([x[1] for x in dec], [x[0] for x in dec])
    r_c = pearson([x[2] for x in dec], [x[0] for x in dec])
    a1.set_title(f"decisão × propostas (r = {fmt(r_p)})", loc="left")
    a2.set_title(f"decisão × conflitos (r = {fmt(r_c)})", loc="left")
    a1.set_xlabel("propostas na janela"); a2.set_xlabel("conflitos resolvidos")
    a1.set_ylabel("tempo de decisão (ms)")
    a1.set_yscale("log"); a1.legend(fontsize=7, loc="upper left")
    salvar(fig, a.out, "correlacao_decisao")
    resumo["_correlacao"] = {"decisao_x_propostas_r": r_p, "decisao_x_conflitos_r": r_c, "n_decisoes": len(dec)}

    # 4. Matriz de correlação entre as métricas por Control ------------------------------------------------------
    nomes = [("decision_wall_ms", "decisão RDL"), ("n_proposals", "propostas"), ("n_conflicts", "conflitos"),
             ("percepcao_ms", "percepção"), ("decisao_xapp_ms", "na xApp"), ("despacho_ms", "despacho"),
             ("nori_ack_ms", "NORI+ACK"), ("kpm_a_ran_ms", "KPM→RAN")]
    validos = [t for t in tempos if all(isinstance(t.get(k), (int, float)) for k, _ in nomes)]
    M = [[pearson([t[i] for t in validos], [t[j] for t in validos]) for j, _ in nomes] for i, _ in nomes]
    fig, ax = plt.subplots(figsize=(5.4, 4.2))
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("div", ["#e34948", "#f0efec", "#2a78d6"])
    im = ax.imshow([[0 if math.isnan(v) else v for v in lin] for lin in M], cmap=cmap, vmin=-1, vmax=1)
    for i in range(len(nomes)):
        for j in range(len(nomes)):
            v = M[i][j]
            ax.text(j, i, "—" if math.isnan(v) else fmt(v, 2), ha="center", va="center", fontsize=6.5,
                    color=TINTA if math.isnan(v) or abs(v) < 0.6 else "#ffffff")
    ax.set_xticks(range(len(nomes)), [n for _, n in nomes], rotation=40, ha="right", fontsize=7.5)
    ax.set_yticks(range(len(nomes)), [n for _, n in nomes], fontsize=7.5)
    ax.grid(False)
    ax.set_title(f"Correlação de Pearson entre métricas por Control (n = {len(validos)})", loc="left")
    fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    salvar(fig, a.out, "correlacao_matriz")
    resumo["_matriz"] = {"metricas": [n for _, n in nomes], "r": M, "n": len(validos)}

    # 5. Refinamento: intervalo entre Controls consecutivos no relógio × no tempo simulado (malha fechada) ----------
    iv_wall, iv_sim = [], []
    for r in rows:
        if r["mode"] != "xapps":
            continue
        ev = [json.loads(l) for l in (a.repo / "experiments" / "xapp_logs" / r["run_id"] / "kpm_probe_events.jsonl").read_text().splitlines() if l.strip()]
        wall = [datetime.fromisoformat(e["t_utc"].replace("Z", "+00:00")).timestamp() for e in ev if e.get("event") == "control_request"]
        sim = [c["sim_time_s"] for c in r.get("effect_per_control") or []]
        n = min(len(wall), len(sim))
        for i in range(1, n):
            iv_wall.append((wall[i] - wall[i - 1]) * 1e3); iv_sim.append((sim[i] - sim[i - 1]) * 1e3)
    if iv_wall:
        fig, ax = plt.subplots(figsize=(5.8, 2.9))
        ax.scatter(iv_sim, iv_wall, s=16, alpha=0.65, color=LARANJA, edgecolor=SUPERFICIE, linewidth=0.6)
        ax.axhline(1000, color=TINTA2, lw=0.9, ls="--")
        ax.axvline(1000, color=AZUL, lw=0.9, ls=":")
        ax.text(max(iv_sim) * 0.98, 1000, "intervalo mínimo do refinamento (1000 ms, relógio)", fontsize=7, color=TINTA2, ha="right", va="bottom")
        ax.text(1000, max(iv_wall) * 0.95, " 1 s simulado", fontsize=7, color=AZUL, va="top")
        ax.set_xlabel("intervalo entre Controls no tempo simulado (ms) — o que a RAN vive")
        ax.set_ylabel("intervalo no relógio (ms)")
        ax.set_title(f"Refinamento: {len(iv_wall)} intervalos; {sum(1 for v in iv_wall if v < 1000)} abaixo de 1000 ms no relógio, "
                     f"{sum(1 for v in iv_sim if v <= 1000)} ≤ 1 s simulado", loc="left", fontsize=8.5)
        salvar(fig, a.out, "intervalo_controls")
        resumo["_refinamento"] = {"intervalos": len(iv_wall), "abaixo_1000ms_relogio": sum(1 for v in iv_wall if v < 1000),
                                  "ate_1s_simulado": sum(1 for v in iv_sim if v <= 1000),
                                  "mediana_relogio_ms": st.median(iv_wall), "mediana_simulado_ms": st.median(iv_sim)}

    # 6. Linha: tempo de decisão e KPM→RAN ao longo dos Controls da malha fechada (mediana por ordem) --------------
    mf = [t for t in tempos if t["mode"] == "xapps"]
    if mf:
        por = {}
        for t in mf:
            por.setdefault(t["control_seq"], []).append(t)
        seqs = sorted(s for s in por if len(por[s]) >= 3)
        fig, ax = plt.subplots(figsize=(6.6, 2.7))
        for k, cor, nome in (("kpm_a_ran_ms", LARANJA, "KPM no fio → Control na RAN"), ("decision_wall_ms", AZUL, "decisão da RDL")):
            y = [st.median([t[k] for t in por[s]]) for s in seqs]
            lo = [sorted(t[k] for t in por[s])[0] for s in seqs]
            hi = [sorted(t[k] for t in por[s])[-1] for s in seqs]
            ax.fill_between(seqs, lo, hi, color=cor, alpha=0.15, linewidth=0)
            ax.plot(seqs, y, color=cor, lw=2, marker="o", ms=3)
            ax.text(seqs[-1] + 0.3, y[-1], nome, fontsize=7.5, color=TINTA, va="center")
        ax.set_xlabel("ordem do Control na execução (malha fechada)")
        ax.set_ylabel("ms (mediana; faixa = mín.–máx.)")
        ax.set_yscale("log")
        ax.set_xlim(0.5, seqs[-1] + 7)
        ax.set_title(f"Malha fechada: tempos estáveis ao longo da execução ({len(mf)} Controls)", loc="left")
        salvar(fig, a.out, "linha_decisao_malha_fechada")

    # Barreira de segurança: recusas por limites físicos (S7) nas decisões do catálogo
    s7 = [r for r in rows if r["mode"] == "catalog" and r["scenario"] == "S7"]
    resumo["_safety"] = {"execucoes_S7": len(s7), "propostas_rogue_recusadas": sum(r["decisions"][0]["not_selected"] for r in s7 if r["decisions"])}
    resumo["_tempos_globais"] = {k: {"mediana": st.median([t[k] for t in tempos if isinstance(t.get(k), (int, float))]),
                                     "p95": sorted(t[k] for t in tempos if isinstance(t.get(k), (int, float)))[int(0.95 * (len(tempos) - 1))]}
                                 for k in ("percepcao_ms", "decisao_xapp_ms", "decision_wall_ms", "despacho_ms", "nori_ack_ms", "retorno_ack_ms", "kpm_a_ran_ms", "kpm_a_ack_xapp_ms")}
    (a.dados / "decisao_resumo.json").write_text(json.dumps(resumo, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in resumo.items() if k.startswith("_") and k != "_matriz"}, indent=1, ensure_ascii=False))
    for k, v in resumo.items():
        if not k.startswith("_"):
            print(k, {x: round(y, 2) for x, y in v.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
