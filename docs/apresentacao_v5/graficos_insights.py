#!/usr/bin/env python3
"""Gráficos de insights da apresentação v5 (só dados reais da campanha de 2/12, RIC Release J, RDL no SDL).

- series_malha_fechada: S8 em malha fechada (nori_S8_B3_xapps_seed9601): vazão e atraso por fatia
  (dados/slice_series_nori_S8_B3_xapps_seed9601.csv, cópia de raw/slice_series.csv do NORI), cota de PRB de cada
  Control (effect_per_control em dados/execucoes.json, decodificada do PCAP E2) e Controls acumulados;
- linha_tempo_cadeia: cada marco da cadeia KPM → decisão → Control → ACK (dados/tempos_cadeia.json);
- kpm_ran_fatores: KPM → RAN contra percepção, decisão da RDL, propostas e NORI + ACK, com densidades;
- propostas_acoes: propostas por cenário e xApp e o destino delas (dados/execucoes.json);
- rdl_ran: proposta, controle da RDL, falhas e barreiras, intervenção na RAN (dados/execucoes.json).

Nada é sorteado: o espalhamento dos pontos sobrepostos usa uma sequência fixa (razão áurea).

Uso: python3 graficos_insights.py [--dados dados] [--out figuras]
"""
import argparse
import collections
import csv
import json
import math
import statistics as st
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

AQUI = Path(__file__).resolve().parent


def espalhar(k, largura):
    """Deslocamento determinístico em [-largura/2, largura/2] para o k-ésimo ponto (sequência da razão áurea)."""
    return ((k * 0.6180339887) % 1.0 - 0.5) * largura

AZUL, LARANJA, AQUA, AMARELO, MAGENTA = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"
TINTA, TINTA2, GRADE, SUPERFICIE, FAIXA = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff", "#fbe3da"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRADE, "axes.labelcolor": TINTA2,
    "xtick.color": TINTA2, "ytick.color": TINTA2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRADE, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "figure.facecolor": SUPERFICIE, "axes.facecolor": SUPERFICIE, "savefig.facecolor": SUPERFICIE,
    "legend.frameon": False, "axes.titlesize": 9.5, "axes.titlecolor": TINTA, "axes.titleweight": "bold",
})
FATIA = {1: ("eMBB (SST 1)", AZUL), 2: ("URLLC (SST 2)", LARANJA)}
RUN = "nori_S8_B3_xapps_seed9601"
CAIXA = dict(boxstyle="round,pad=0.3", fc=SUPERFICIE, ec=GRADE, lw=0.8)


def br(v, c=1):
    return f"{v:.{c}f}".replace(".", ",")


def salvar(fig, out, nome):
    for ext in ("png", "pdf"):
        fig.savefig(Path(out) / f"{nome}.{ext}", dpi=170)
    plt.close(fig)


def serie_fatias(path):
    """sst -> [(t, vazão Mb/s, atraso médio ms)] por intervalo entre amostras (contadores acumulados)."""
    acc = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            a = acc.setdefault((float(r["sim_time_s"]), int(r["sst"])), [0.0, 0.0, 0.0])
            a[0] += float(r["rx_bytes"]); a[1] += float(r["delay_sum_s"]); a[2] += float(r["rx_packets"])
    out = {}
    for sst in sorted({s for _, s in acc}):
        ts = sorted(t for t, s in acc if s == sst)
        rows = []
        for t0, t1 in zip(ts, ts[1:]):
            b0, d0, p0 = acc[(t0, sst)]
            b1, d1, p1 = acc[(t1, sst)]
            rows.append((t1, (b1 - b0) * 8 / (t1 - t0) / 1e6, (d1 - d0) / (p1 - p0) * 1e3 if p1 > p0 else None))
        out[sst] = rows
    return out


# ------------------------------------------------------------------ 1. série do S8 em malha fechada
def fig_series(args):
    exe = {r["run_id"]: r for r in json.load(open(Path(args.dados) / "execucoes.json", encoding="utf-8"))}[RUN]
    ctrls = sorted(exe["effect_per_control"], key=lambda c: c["sim_time_s"])
    fat = serie_fatias(Path(args.dados) / f"slice_series_{RUN}.csv")
    t_fim = max(t for rows in fat.values() for t, _, _ in rows)
    c1, c2 = ctrls[0], ctrls[1]
    t1, t2 = c1["sim_time_s"], c2["sim_time_s"]
    ur = fat[2]
    regime = st.median(v for t, v, _ in ur if 2 < t <= t1)
    vale_t, vale_v, _ = min((r for r in ur if t1 < r[0] <= t2 + 1.0), key=lambda r: r[1])
    at_base = st.median(d for t, _, d in ur if d is not None and 2 < t <= t1)
    pico_t, _, pico_d = max((r for r in ur if r[2] is not None and t1 < r[0] <= t2 + 1.0), key=lambda r: r[2])
    volta_t = next(t for t, v, _ in ur if t > vale_t and v >= 0.99 * regime)
    mudam = [c for i, c in enumerate(ctrls) if i == 0 or c["quotas"] != ctrls[i - 1]["quotas"]]

    fig, axs = plt.subplots(2, 2, figsize=(11.5, 6.6))
    zoom = (t1 - 2.5, volta_t + 2.5)
    # (a) vazão e (b) atraso, com zoom na janela do Control 1
    for ax, idx, ylab in ((axs[0][0], 1, "vazão entregue (Mb/s)"), (axs[0][1], 2, "atraso médio (ms)")):
        ax.axvspan(t1, t2, color=FAIXA, zorder=0, label="cota 90 % / 10 % em vigor")
        for t in (t1, t2):
            ax.axvline(t, color=TINTA2, lw=0.8, ls="--", zorder=1)
        for sst, (nome, cor) in FATIA.items():
            pts = [(r[0], r[idx]) for r in fat[sst] if r[idx] is not None and zoom[0] <= r[0] <= zoom[1]]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=cor, lw=2, marker="o", ms=3.5, label=nome)
        ax.set_xlim(*zoom)
        ax.set_xlabel("tempo simulado (s)")
        ax.set_ylabel(ylab)
    axs[0][0].set_title(f"(a) Control 1 corta a URLLC: {br(regime, 0)} → {br(vale_v, 0)} Mb/s", loc="left")
    axs[0][0].set_ylim(0, regime * 1.25)
    axs[0][0].annotate(f"volta a {br(regime, 0)} Mb/s\nem t = {br(volta_t)} s", xy=(volta_t, regime),
                       xytext=(volta_t + 0.6, regime * 0.55), fontsize=8, color=TINTA, bbox=CAIXA,
                       arrowprops=dict(arrowstyle="->", color=AQUA, lw=1.1))
    axs[0][0].annotate(f"mínimo: {br(vale_v, 0)} Mb/s", xy=(vale_t, vale_v), xytext=(t1 - 2.3, vale_v + 10),
                       fontsize=8, color=TINTA, bbox=CAIXA, arrowprops=dict(arrowstyle="->", color=LARANJA, lw=1.1))
    axs[0][1].set_title(f"(b) Atraso da URLLC: {br(at_base, 2)} → {br(pico_d, 2)} ms", loc="left")
    axs[0][1].annotate(f"pico: {br(pico_d, 2)} ms", xy=(pico_t, pico_d), xytext=(pico_t + 1.0, pico_d - 0.25),
                       fontsize=8, color=TINTA, bbox=CAIXA, arrowprops=dict(arrowstyle="->", color=LARANJA, lw=1.1))
    for ax, txt, t in ((axs[0][1], "Control 1", t1), (axs[0][1], "Control 2", t2)):
        ax.text(t, ax.get_ylim()[1], f" {txt}", fontsize=7.5, color=TINTA2, va="top")

    # (c) cota de PRB, execução inteira
    ax = axs[1][0]
    ax.axvspan(t1, t2, color=FAIXA, zorder=0)
    for sst, (nome, cor) in FATIA.items():
        xs, ys = [], []
        for i, c in enumerate(ctrls):
            fim = ctrls[i + 1]["sim_time_s"] if i + 1 < len(ctrls) else t_fim
            xs += [c["sim_time_s"], fim]; ys += [c["quotas"][str(sst)]] * 2
        ax.plot(xs, ys, color=cor, lw=2, label=nome)
        ax.scatter([c["sim_time_s"] for c in ctrls], [c["quotas"][str(sst)] for c in ctrls], s=14, color=cor,
                   edgecolor=SUPERFICIE, linewidth=0.6, zorder=3)
    ax.set_ylim(0, 105); ax.set_xlim(0, t_fim)
    ax.set_ylabel("cota máxima de PRB (%)"); ax.set_xlabel("tempo simulado (s)")
    ax.set_title(f"(c) Cota de PRB por Control ({len(ctrls)} Controls, cotas do PCAP E2)", loc="left")
    ax.text(t2 + 0.8, 72, f"Control 2 (t = {br(t2)} s): {c2['quotas']['1']} % / {c2['quotas']['2']} %",
            fontsize=8, color=TINTA, bbox=CAIXA)
    ax.text(t1 + 0.8, 93, f"Control 1 (t = {br(t1)} s): {c1['quotas']['1']} % / {c1['quotas']['2']} %",
            fontsize=8, color=TINTA, bbox=CAIXA)

    # (d) Controls acumulados: total × que mudam a cota
    ax = axs[1][1]
    def degraus(ts):
        xs, ys = [0.0], [0]
        for i, t in enumerate(ts, 1):
            xs += [t, t]; ys += [i - 1, i]
        return xs + [t_fim], ys + [len(ts)]
    xa, ya = degraus([c["sim_time_s"] for c in ctrls])
    xm, ym = degraus([c["sim_time_s"] for c in mudam])
    ax.plot(xa, ya, color=MAGENTA, lw=2, label="Controls enviados")
    ax.plot(xm, ym, color=AQUA, lw=2, label="Controls que mudam a cota")
    ax.fill_between(xa, ya, [min(y, len(mudam)) for y in ya], color=MAGENTA, alpha=0.12, step=None)
    ax.set_xlim(0, t_fim); ax.set_ylim(0, len(ctrls) * 1.1)
    ax.set_ylabel("Controls acumulados"); ax.set_xlabel("tempo simulado (s)")
    red = len(ctrls) - len(mudam)
    ax.set_title(f"(d) {red} de {len(ctrls)} Controls repetem a cota em vigor", loc="left")
    ax.text(t_fim * 0.52, len(ctrls) * 0.42, f"{red} Controls redundantes:\nmesma cota, sem efeito na RAN,\n"
            f"{br(red / (t_fim - t2), 2)} por segundo simulado", fontsize=8, color=TINTA, bbox=CAIXA)
    h0, l0 = axs[0][0].get_legend_handles_labels()
    h1, l1 = axs[1][1].get_legend_handles_labels()
    fig.legend(h0 + h1, l0 + l1, loc="upper left", ncol=5, fontsize=8, bbox_to_anchor=(0.005, 0.958))

    fig.suptitle(f"S8 em malha fechada pelo RIC Release J ({RUN}, campanha de 2/12)", x=0.01, ha="left",
                 fontsize=10.5, fontweight="bold", color=TINTA)
    fig.text(0.01, 0.005, "Fonte: raw/slice_series.csv do NORI (contadores por UE, amostras de 0,5 s simulado); "
             "cotas dos Controls decodificadas do PCAP E2 (dados/execucoes.json, effect_per_control).",
             fontsize=7, color=TINTA2)
    fig.tight_layout(rect=(0, 0.02, 1, 0.925))
    salvar(fig, args.out, "series_malha_fechada")
    return {"controls": len(ctrls), "mudam_cota": len(mudam), "redundantes": red, "t_control1_s": t1,
            "t_control2_s": t2, "urllc_regime_mbps": regime, "urllc_min_mbps": vale_v, "urllc_min_t_s": vale_t,
            "urllc_volta_t_s": volta_t, "urllc_atraso_base_ms": at_base, "urllc_atraso_pico_ms": pico_d}


# ------------------------------------------------------------------ 2. linha do tempo causal da cadeia
def postos(v):
    ordem = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(ordem):
        j = i
        while j + 1 < len(ordem) and v[ordem[j + 1]] == v[ordem[i]]:
            j += 1
        for k in range(i, j + 1):
            r[ordem[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x, y):
    rx, ry = postos(x), postos(y)
    mx, my = st.mean(rx), st.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else float("nan")


MARCOS = [("KPM no fio\n(E2Term)", None), ("KPM na xApp", "percepcao_ms"), ("Control sai\nda xApp", "decisao_xapp_ms"),
          ("Control no fio\n(E2Term → NORI)", "despacho_ms"), ("ACK no fio\n(NORI aplicou)", "nori_ack_ms"),
          ("ACK na xApp", "retorno_ack_ms")]
ETAPA_NOME = {"percepcao_ms": "percepção", "decisao_xapp_ms": "na xApp (RDL + codificação)",
              "despacho_ms": "despacho", "nori_ack_ms": "NORI aplica + ACK", "retorno_ack_ms": "ACK volta"}


def acumulado(r):
    t, out = 0.0, [0.0]
    for _, k in MARCOS[1:]:
        t += r[k]
        out.append(t)
    return out


def quantil(v, q):
    v = sorted(v)
    pos = (len(v) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


# ------------------------------------------------------------------ linha do tempo da cadeia (linhas)
def fig_linha_tempo(args):
    rows = json.load(open(Path(args.dados) / "tempos_cadeia.json", encoding="utf-8"))
    chaves = [k for _, k in MARCOS[1:]]
    ok = [r for r in rows if all(r.get(k) is not None for k in chaves)]
    mf = [acumulado(r) for r in ok if r["mode"] == "xapps"]
    cat = [acumulado(r) for r in ok if r["mode"] == "catalog"]
    c1r = next(r for r in ok if r["run_id"] == RUN and r["control_seq"] == 1)
    c1 = acumulado(c1r)
    x = list(range(len(MARCOS)))
    med_mf = [st.median(c[i] for c in mf) for i in x]
    med_cat = [st.median(c[i] for c in cat) for i in x]
    p10 = [quantil([c[i] for c in mf], 0.10) for i in x]
    p90 = [quantil([c[i] for c in mf], 0.90) for i in x]

    fig, ax = plt.subplots(figsize=(11.5, 5.6))
    ax.fill_between(x, p10, p90, color=AZUL, alpha=0.12, label=f"malha fechada: faixa p10–p90 ({len(mf)} cadeias)")
    ax.plot(x, med_mf, color=AZUL, lw=2.2, marker="o", ms=6, label=f"malha fechada S8: mediana ({len(mf)} cadeias)")
    ax.plot(x, med_cat, color=AQUA, lw=2.2, marker="s", ms=5.5, ls="--", label=f"catálogo S0–S8: mediana ({len(cat)} cadeias)")
    ax.plot(x, c1, color=LARANJA, lw=2.6, marker="D", ms=6,
            label=f"Control 1 da 9601 (cota 90 % / 10 %, {c1r['n_proposals']} propostas, {c1r['n_conflicts']} conflito)")
    for i in x[1:]:
        ax.annotate(f"{br(c1[i])} ms", (i, c1[i]), xytext=(-24, 6) if i == 1 else (0, 9), textcoords="offset points",
                    ha="center", fontsize=8, color=LARANJA, fontweight="bold")
        ax.annotate(f"{br(med_mf[i])} ms", (i, med_mf[i]), xytext=(16, -14), textcoords="offset points", ha="center",
                    fontsize=8, color=AZUL, fontweight="bold")
    # rótulo de cada trecho: o que acontece entre os marcos (dentro do gráfico, junto ao eixo)
    for i in x[1:]:
        ax.text(i - 0.5, 0.015, ETAPA_NOME[MARCOS[i][1]], transform=ax.get_xaxis_transform(), ha="center",
                va="bottom", fontsize=7.4, color=TINTA2, style="italic")
    ax.annotate(f"decisão da RDL: {br(c1r['decision_wall_ms'], 2)} ms\ndos {br(c1r['decisao_xapp_ms'])} ms na xApp",
                xy=(1.55, c1[1] + (c1[2] - c1[1]) * 0.55), xytext=(0.35, c1[2] - 1.0), fontsize=8, color=TINTA,
                bbox=CAIXA, arrowprops=dict(arrowstyle="->", color=LARANJA, lw=1))
    med_dec = st.median(r["decision_wall_ms"] for r in ok if r["mode"] == "xapps")
    ax.annotate(f"mediana da decisão da RDL: {br(med_dec, 2)} ms", xy=(1.5, (med_mf[1] + med_mf[2]) / 2),
                xytext=(2.3, 2.3), fontsize=8, color=TINTA, bbox=CAIXA,
                arrowprops=dict(arrowstyle="->", color=AZUL, lw=1))
    ax.set_xticks(x, [m for m, _ in MARCOS], fontsize=8)
    ax.set_xlim(-0.2, len(MARCOS) - 0.8)
    ax.set_ylim(0, max(c1 + p90) * 1.18)
    ax.set_ylabel("ms acumulados desde a Indication KPM no fio")
    ax.legend(loc="upper center", ncol=2, fontsize=8, bbox_to_anchor=(0.5, -0.13))
    ax.set_title("Da percepção à ação: cada marco da cadeia KPM → decisão → Control → ACK", loc="left")
    fig.text(0.01, 0.01, "Fonte: dados/tempos_cadeia.json (relógio do PCAP E2 e dos eventos da kpm-probe; eventos da "
             "xApp com resolução de 1 ms). O efeito na RAN vem depois, no tempo simulado (série do S8).",
             fontsize=7, color=TINTA2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    salvar(fig, args.out, "linha_tempo_cadeia")
    return {"control1_acumulado_ms": c1, "mediana_mf_ms": med_mf, "mediana_catalogo_ms": med_cat,
            "p10_mf": p10, "p90_mf": p90, "n_mf": len(mf), "n_cat": len(cat)}


# ------------------------------------------------------------------ propostas e ações por cenário
CORES_XAPP = {"xslice": AZUL, "energy_saving": AQUA, "traffic_steering": AMARELO, "load_balancer": "#8f6bd1",
              "beamformer": "#5c8a99", "isac_radar": MAGENTA, "rogue_xapp": "#d03b3b", "embb_throughput": LARANJA,
              "ranslicer_greenran": "#3d3a8c"}
NOME_XAPP = {"xslice": "xSlice", "energy_saving": "EnergySaver", "traffic_steering": "Traffic Steering",
             "load_balancer": "Load Balancer", "beamformer": "Beamformer", "isac_radar": "ISAC radar",
             "rogue_xapp": "xApp rogue (S7)", "embb_throughput": "eMBB throughput",
             "ranslicer_greenran": "RANSlicer-GreenRAN"}
ACOES = [("selecionadas", "selecionadas pela RDL", AQUA), ("nao_selecionadas", "não selecionadas", LARANJA),
         ("nao_atuadas", "selecionadas, sem controle atuável no NORI", AMARELO), ("controls", "Controls enviados", AZUL),
         ("acks", "ACKs recebidos", "#3d3a8c")]


def fig_acoes(args):
    rows = json.load(open(Path(args.dados) / "execucoes.json", encoding="utf-8"))
    ag, por_xapp = collections.OrderedDict(), collections.defaultdict(collections.Counter)
    for r in sorted(rows, key=lambda r: (r["mode"] != "catalog", r["scenario"])):
        k = ("catálogo" if r["mode"] == "catalog" else "malha fechada", r["scenario"])
        a = ag.setdefault(k, collections.Counter())
        a["execucoes"] += 1
        a["controls"] += r.get("controls") or 0
        a["acks"] += (r.get("outcomes") or {}).get("ACK", 0)
        for d in r.get("decisions") or []:
            a["decisoes"] += 1
            a["propostas_janela"] += d.get("proposals") or 0
            a["conflitos"] += len(d.get("conflicts") or [])
            a["selecionadas"] += len(d.get("selected") or [])
            a["nao_selecionadas"] += d.get("not_selected") or 0
            a["nao_atuadas"] += d.get("not_actuated") or 0
        for x, n in (r.get("proposals_by_xapp") or {}).items():
            por_xapp[k][x] += n
    cat = [k for k in ag if k[0] == "catálogo"]
    mfk = [k for k in ag if k[0] == "malha fechada"]
    fig, axs = plt.subplots(2, 2, figsize=(14.5, 7.4), gridspec_kw={"width_ratios": [len(cat), 1.6]})
    xapps = [x for x in CORES_XAPP if any(por_xapp[k][x] for k in ag)]
    for col, ks in ((0, cat), (1, mfk)):
        ax = axs[0][col]
        base = [0] * len(ks)
        for x in xapps:
            v = [por_xapp[k][x] for k in ks]
            if not any(v):
                continue
            ax.bar(range(len(ks)), v, bottom=base, color=CORES_XAPP[x], edgecolor=SUPERFICIE, width=0.62,
                   label=NOME_XAPP[x] if col == 0 or x not in {y for k in cat for y in por_xapp[k]} else None)
            base = [b + vv for b, vv in zip(base, v)]
        for i, k in enumerate(ks):
            ax.text(i, base[i], f"{base[i]}", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=TINTA)
        ax.set_xticks(range(len(ks)), [f"{k[1]}\n({ag[k]['execucoes']} exec.)" for k in ks], fontsize=8)
        ax.set_ylim(0, max(base) * 1.18)
    axs[0][0].set_ylabel("propostas emitidas (soma)")
    axs[0][0].set_title("(a) Propostas por cenário, por xApp proponente: catálogo (5 execuções por cenário)", loc="left")
    axs[0][1].set_title("(b) Malha fechada S8", loc="left")
    h, l = [], []
    for ax in axs[0]:
        hh, ll = ax.get_legend_handles_labels()
        for a, b in zip(hh, ll):
            if b not in l:
                h.append(a); l.append(b)
    axs[0][1].legend(h, l, loc="upper left", ncol=1, fontsize=7.5, bbox_to_anchor=(1.04, 1.0),
                     title="xApp proponente", title_fontsize=8, alignment="left")
    w = 0.16
    for col, ks in ((0, cat), (1, mfk)):
        ax = axs[1][col]
        for j, (key, rot, cor) in enumerate(ACOES):
            xs = [i + (j - 2) * w for i in range(len(ks))]
            v = [ag[k][key] for k in ks]
            ax.bar(xs, v, width=w, color=cor, edgecolor=SUPERFICIE, label=rot if col == 0 else None)
            for xx, vv in zip(xs, v):
                ax.text(xx, vv, f"{vv}", ha="center", va="bottom", fontsize=6.5, color=TINTA2)
        ax.set_xticks(range(len(ks)), [k[1] for k in ks], fontsize=8.5)
        ax.set_ylim(0, max(ag[k][key] for k in ks for key, _, _ in ACOES) * 1.2)
    axs[1][0].set_ylabel("ações (soma das execuções)")
    axs[1][0].set_title("(c) O destino das propostas: decisão da RDL, atuação no NORI e ACK", loc="left")
    axs[1][1].set_title("(d) Malha fechada S8", loc="left")
    axs[1][1].legend(*axs[1][0].get_legend_handles_labels(), loc="upper left", ncol=1, fontsize=7.5,
                     bbox_to_anchor=(1.04, 1.0), title="ação", title_fontsize=8, alignment="left")
    s7 = ("catálogo", "S7")
    if s7 in ag:
        i = cat.index(s7)
        axs[1][0].annotate("as 10 da xApp rogue,\nbarradas pelo Safety Guard", xy=(i - w, ag[s7]["nao_selecionadas"]),
                           xytext=(i - 0.05, ag[s7]["nao_selecionadas"] + 8), fontsize=7.5, color=TINTA, bbox=CAIXA,
                           arrowprops=dict(arrowstyle="->", color=LARANJA, lw=1))
    s4 = ("catálogo", "S4")
    if s4 in ag:
        i = cat.index(s4)
        axs[1][0].annotate("S3–S5: potência e handover\nnão são atuáveis no NORI (0 Controls)",
                           xy=(i, ag[s4]["nao_atuadas"]), xytext=(i - 1.3, ag[s4]["nao_atuadas"] + 11), fontsize=7.5,
                           color=TINTA, bbox=CAIXA, arrowprops=dict(arrowstyle="->", color=AMARELO, lw=1))
    mk = mfk[0] if mfk else None
    fig.suptitle("Propostas e ações por cenário: campanha de 2/12 pelo RIC Release J, RDL no SDL", x=0.01, ha="left",
                 fontsize=10.5, fontweight="bold", color=TINTA)
    nota = ""
    if mk:
        nota = (f" Na malha fechada, as xApps emitiram {sum(por_xapp[mk].values())} propostas (eventos); "
                f"{ag[mk]['propostas_janela']} entraram numa janela de decisão da RDL ({ag[mk]['decisoes']} decisões).")
    fig.text(0.01, 0.005, "Fonte: dados/execucoes.json (eventos das xApps e da kpm-probe; Controls e ACKs do PCAP E2)." + nota,
             fontsize=7, color=TINTA2)
    fig.tight_layout(rect=(0, 0.025, 1, 0.97))
    salvar(fig, args.out, "propostas_acoes")
    return {f"{k[0]} {k[1]}": dict(v) | {"por_xapp": dict(por_xapp[k])} for k, v in ag.items()}


CINZA = "#9aa0a6"
GRUPOS = [("catalog", "catálogo S0–S8", AZUL), ("xapps", "malha fechada S8", LARANJA)]


def kde(valores, grade, log=True):
    """Densidade gaussiana (Scott); em log10 quando log=True. Sem scipy."""
    x = np.log10(valores) if log else np.asarray(valores, float)
    g = np.log10(grade) if log else np.asarray(grade, float)
    sd = float(np.std(x, ddof=1)) if len(x) > 1 else 0.1
    h = max(1.06 * sd * len(x) ** (-1 / 5), 0.03 if log else 0.5)
    return np.exp(-0.5 * ((g[:, None] - x[None, :]) / h) ** 2).sum(axis=1) / (len(x) * h * math.sqrt(2 * math.pi))


# ------------------------------------------------------------------ KPM → RAN contra cada fator
def fig_kpm_ran(args):
    rows = json.load(open(Path(args.dados) / "tempos_cadeia.json", encoding="utf-8"))
    alvo = "kpm_a_ran_ms"
    chaves = ["percepcao_ms", "decision_wall_ms", "n_proposals", "nori_ack_ms"]
    rows = [r for r in rows if r.get(alvo) and all(r.get(k) is not None and r[k] > 0 for k in chaves)]
    cont = {m: sum(1 for r in rows if r["mode"] == m) for m, _, _ in GRUPOS}
    fmt = FuncFormatter(lambda v, _: br(v, 0) if v >= 1 else br(v, 1))
    ys = [r[alvo] for r in rows]
    grade = np.logspace(math.log10(min(ys)) - 0.08, math.log10(max(ys)) + 0.08, 300)
    fig, axs = plt.subplots(1, 5, figsize=(13.5, 4.4), sharey=True)
    rhos = {}

    def dispersao(ax, k, nome, leitura):
        for m, rot, cor in GRUPOS:
            sub = [r for r in rows if r["mode"] == m]
            ax.scatter([r[k] for r in sub], [r[alvo] for r in sub], s=11, alpha=0.6, color=cor, edgecolor="white",
                       linewidth=0.3, label=f"{rot} (n = {cont[m]})")
        rho = spearman([r[k] for r in rows], ys)
        rhos[nome] = round(rho, 3)
        ax.set_xscale("log"); ax.xaxis.set_major_formatter(fmt)
        ax.set_xlabel(nome, fontsize=8.5)
        ax.set_title(f"ρ = {br(rho, 2)}", loc="left", fontsize=10, color=AZUL if abs(rho) >= 0.5 else TINTA, pad=27)
        ax.text(0.0, 1.02, leitura, transform=ax.transAxes, fontsize=7.8, color=TINTA2, va="bottom")

    dispersao(axs[0], "percepcao_ms", "percepção (ms)", "maior fator:\nE2Term → xApp")
    dispersao(axs[1], "decision_wall_ms", "decisão da RDL (ms)", "a decisão da RDL\npesa")

    # propostas na janela: meia densidade por classe, pontos e mediana, sobre o mesmo eixo y
    ax = axs[2]
    classes = [("1", lambda n: n == 1), ("2", lambda n: n == 2), ("3", lambda n: n == 3), ("8", lambda n: n >= 4)]
    meds = {}
    nclasse = []
    for i, (rot, f) in enumerate(classes):
        sub = [r for r in rows if f(r["n_proposals"])]
        v = [r[alvo] for r in sub]
        d = kde(v, grade)
        ax.fill_betweenx(grade, i, i + 0.42 * d / d.max(), color=CINZA, alpha=0.35, linewidth=0)
        ax.plot(i + 0.42 * d / d.max(), grade, color=CINZA, linewidth=0.8)
        for m, _, cor in GRUPOS:
            vv = [r[alvo] for r in sub if r["mode"] == m]
            ax.scatter([i - 0.175 + espalhar(k, 0.25) for k in range(len(vv))], vv, s=9, alpha=0.6, color=cor, edgecolor="none")
        meds[rot] = st.median(v)
        ax.plot([i - 0.32, i + 0.42], [meds[rot]] * 2, color=TINTA, linewidth=1.4)
        ax.text(i + 0.44, meds[rot], f"{br(meds[rot])}", fontsize=7.2, color=TINTA, va="center",
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85))
        nclasse.append(len(v))
    rho = spearman([r["n_proposals"] for r in rows], ys)
    rhos["propostas na janela"] = round(rho, 3)
    ax.set_xticks(range(len(classes)), [f"{c[0]}\nn={n}" for c, n in zip(classes, nclasse)], fontsize=7.6)
    ax.set_xlim(-0.45, len(classes) - 0.15)
    ax.set_xlabel("propostas na janela", fontsize=8.5)
    ax.set_title(f"ρ = {br(rho, 2)}", loc="left", fontsize=10, color=TINTA, pad=27)
    ax.text(0.0, 1.02, f"mediana (traço): {br(meds['1'])} ms com 1;\n{br(min(meds['2'], meds['3']))} a {br(meds['8'])} ms com conflito",
            transform=ax.transAxes, fontsize=7.8, color=TINTA2, va="bottom")
    ax.grid(axis="x", visible=False)

    dispersao(axs[3], "nori_ack_ms", "NORI + ACK (ms)", "fora do intervalo: o NORI\naplica depois do Control")

    # distribuição de KPM → RAN: densidade por grupo, deitada sobre o mesmo eixo y
    ax = axs[4]
    med = {}
    for m, rot, cor in GRUPOS:
        v = [r[alvo] for r in rows if r["mode"] == m]
        d = kde(v, grade)
        ax.fill_betweenx(grade, 0, d, color=cor, alpha=0.3, linewidth=0)
        ax.plot(d, grade, color=cor, linewidth=1.4)
        med[m] = st.median(v)
        ax.axhline(med[m], color=cor, linewidth=1, linestyle="--")
    ax.set_xlim(left=0); ax.set_xticks([])
    ax.set_xlabel("densidade (KDE)", fontsize=8.5)
    ax.set_title("distribuição", loc="left", fontsize=10, pad=27)
    ax.text(0.0, 1.02, f"medianas (tracejado): catálogo\n{br(med['catalog'])} ms; malha fechada {br(med['xapps'])} ms",
            transform=ax.transAxes, fontsize=7.8, color=TINTA2, va="bottom")

    axs[0].set_yscale("log"); axs[0].yaxis.set_major_formatter(fmt)
    axs[0].set_ylabel("KPM → RAN (ms)")
    fig.legend(*axs[0].get_legend_handles_labels(), loc="upper right", ncol=2, fontsize=8,
               bbox_to_anchor=(0.995, 0.995), markerscale=1.6, frameon=False)
    fig.suptitle(f"O que puxa o tempo do KPM à ação na RAN: {len(rows)} cadeias da campanha de 2/12",
                 x=0.01, ha="left", fontsize=10.5, fontweight="bold", color=TINTA)
    fig.text(0.01, 0.885, "Cada ponto é uma cadeia: da Indication KPM no fio ao Control no fio (eixo y, log, comum "
             "aos cinco painéis) contra cada fator. ρ de Spearman com todas as cadeias.", fontsize=8, color=TINTA2)
    fig.text(0.01, 0.01, "Fonte: dados/tempos_cadeia.json (PCAP E2 e eventos da kpm-probe; RIC Release J, SDL). "
             "Densidades: KDE gaussiana em log10.", fontsize=7, color=TINTA2)
    fig.tight_layout(rect=(0, 0.03, 1, 0.86))
    salvar(fig, args.out, "kpm_ran_fatores")
    return {"n": len(rows), "rho": rhos, "mediana_por_propostas": meds, "mediana_kpm_ran": med}


# ------------------------------------------------------------------ proposta, controle da RDL, falhas, RAN
def mudancas_de_cota(r):
    eff = r.get("effect_per_control") or []
    tempos = [c["sim_time_s"] for c in eff]
    prev, mud = None, 0
    for c in eff:
        q = (c["quotas"].get("1"), c["quotas"].get("2"))
        mud += q != prev
        prev = q
    curtos = sum(1 for a, b in zip(tempos, tempos[1:]) if b - a <= 1.0)
    return len(eff), mud, curtos


def fig_rdl_ran(args):
    rows = json.load(open(Path(args.dados) / "execucoes.json", encoding="utf-8"))
    por = {m: [r for r in rows if r["mode"] == m] for m, _, _ in GRUPOS}
    nexec = {m: len(v) for m, v in por.items()}
    est = {}
    for m, rs in por.items():
        decs = [d for r in rs for d in r.get("decisions") or []]
        mud = [mudancas_de_cota(r) for r in rs]
        est[m] = {
            "emitidas": sum(sum((r.get("proposals_by_xapp") or {}).values()) for r in rs),
            "janela": sum(d["proposals"] for d in decs),
            "selecionadas": sum(len(d["selected"]) for d in decs),
            "controls": sum(r["controls"] or 0 for r in rs),
            "acks": sum((r.get("outcomes") or {}).get("ACK", 0) for r in rs),
            "nacks": sum(v for r in rs for k, v in (r.get("outcomes") or {}).items() if k != "ACK"),
            "efeito": sum(x[0] for x in mud), "mudam": sum(x[1] for x in mud), "curtos": sum(x[2] for x in mud),
            "nao_sel": sum(d["not_selected"] for d in decs),
            "nao_atuadas": sum(d["not_actuated"] for d in decs),
            "decisoes": len(decs),
            "falhas_exec": sum(1 for r in rs if r["run_status"] != "SUCCESS"),
            "incompletas": sum(1 for r in rs if not r.get("chain_complete") and (r["controls"] or 0) > 0),
        }
    seguranca = sum(d["not_selected"] for r in por["catalog"] if r["scenario"] == "S7" for d in r["decisions"])

    fig = plt.figure(figsize=(14.5, 10), layout="constrained")
    fig.get_layout_engine().set(h_pad=0.12, w_pad=0.15, hspace=0.04, wspace=0.06)
    eixos = fig.subplot_mosaic([["a", "b"], ["c", "m"], ["c", "d"]],
                               gridspec_kw={"height_ratios": [1, 0.2, 0.85]})

    # (a) funil da proposta à RAN, em % das propostas emitidas
    ax = eixos["a"]
    etapas = [("emitidas", "propostas emitidas"), ("janela", "em janela de decisão"),
              ("selecionadas", "selecionadas pela RDL"), ("controls", "viraram Control E2"),
              ("acks", "com ACK do NORI"), ("mudam", "mudaram a cota na RAN")]
    y = np.arange(len(etapas))
    for j, (m, rot, cor) in enumerate(GRUPOS):
        base = est[m]["emitidas"]
        vals = [est[m][k] for k, _ in etapas]
        pct = [100 * v / base for v in vals]
        ax.barh(y + (j - 0.5) * 0.38, pct, height=0.36, color=cor, label=f"{rot} ({nexec[m]} execuções)")
        for yy, p, v in zip(y + (j - 0.5) * 0.38, pct, vals):
            ax.text(p + 1.2, yy, f"{v} ({br(p, 0)} %)", va="center", fontsize=7.4, color=TINTA)
    ax.set_yticks(y, [e[1] for e in etapas]); ax.invert_yaxis()
    ax.set_xlim(0, 128); ax.set_xlabel("% das propostas emitidas")
    ax.set_title("(a) Proposta: só 1 em 10 da malha fechada muda a RAN", loc="left", fontsize=10.5,
                 fontweight="bold", pad=8)
    ax.legend(handles=[plt.Line2D([], [], marker="s", linestyle="", markersize=8, color=c, label=f"{r} ({nexec[m]} execuções)") for m, r, c in GRUPOS], loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2, fontsize=7.8, frameon=False)
    ax.grid(axis="y", visible=False)

    # (b) controle da RDL: o que cada decisão fez e como os conflitos foram resolvidos
    ax = eixos["b"]
    motivos = collections.OrderedDict([
        ("atuada por E2SM-RC", lambda d: "atuada" in d["reason"] and "nenhuma" not in d["reason"]),
        ("sem proposta na janela", lambda d: d["reason"].startswith("nenhuma proposta")),
        ("selecionada, sem ação atuável", lambda d: "nenhuma ação selecionada" in d["reason"]),
    ])
    conf = collections.Counter()
    linhas = []
    for nome, f in motivos.items():
        linhas.append((nome, {m: sum(1 for r in rs for d in r["decisions"] if f(d)) for m, rs in por.items()}))
    for m, rs in por.items():
        for r in rs:
            for d in r["decisions"]:
                for c, s in zip(d["conflicts"], d["strategies"] or ["?"] * len(d["conflicts"])):
                    conf[(c, s, m)] += 1
    pares = sorted({(c, s) for c, s, _ in conf}, key=lambda p: -sum(conf[(p[0], p[1], m)] for m, _, _ in GRUPOS))
    for c, s in pares:
        linhas.append((f"conflito {c.replace('_', '-')} → {s.replace('_', ' ')}",
                       {m: conf[(c, s, m)] for m, _, _ in GRUPOS}))
    y = np.arange(len(linhas))
    esq = np.zeros(len(linhas))
    for m, rot, cor in GRUPOS:
        v = np.array([l[1][m] for l in linhas], float)
        ax.barh(y, v, left=esq, color=cor, height=0.62)
        esq += v
    for yy, tot in zip(y, esq):
        ax.text(tot + 3, yy, f"{int(tot)}", va="center", fontsize=7.6, color=TINTA)
    ax.axhline(len(motivos) - 0.5, color=GRADE, linewidth=1)
    ax.set_yticks(y, [l[0] for l in linhas]); ax.invert_yaxis()
    ax.set_xlabel("decisões (soma das execuções)")
    ax.set_xlim(0, esq.max() * 1.12)
    ndec = sum(est[m]["decisoes"] for m in est)
    ax.set_title(f"(b) Controle da RDL: {ndec} decisões, {sum(conf.values())} conflitos", loc="left",
                 fontsize=10.5, fontweight="bold", pad=8)
    ax.grid(axis="y", visible=False)
    ax.legend(handles=[plt.Line2D([], [], marker="s", linestyle="", markersize=8, color=c, label=f"{r} ({nexec[m]} execuções)") for m, r, c in GRUPOS], loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2, fontsize=7.8, frameon=False)

    # (c) falhas e barreiras
    ax = eixos["c"]
    tot = lambda k: sum(est[m][k] for m in est)
    itens = [
        ("propostas que perderam a arbitragem", tot("nao_sel") - seguranca, AQUA, "barreira"),
        ("propostas barradas pelo Safety Guard (rogue, S7)", seguranca, AQUA, "barreira"),
        ("ações selecionadas sem controle no NORI", tot("nao_atuadas"), AMARELO, "lacuna"),
        ("Controls redundantes (repetem a cota)", tot("efeito") - tot("mudam"), LARANJA, "lacuna"),
        ("Controls a ≤ 1 s simulado do anterior", tot("curtos"), LARANJA, "lacuna"),
        ("Controls recusados (NACK) ou sem resposta", tot("nacks") + tot("controls") - tot("acks"), CINZA, "falha"),
        ("execuções com falha ou cadeia E2 incompleta", tot("falhas_exec") + tot("incompletas"), CINZA, "falha"),
    ]
    y = np.arange(len(itens))
    ax.barh(y, [i[1] for i in itens], color=[i[2] for i in itens], height=0.62)
    for yy, i in zip(y, itens):
        ax.text(i[1] + 2, yy, str(i[1]), va="center", fontsize=7.8, color=TINTA, fontweight="bold" if i[1] == 0 else None)
    ax.set_yticks(y, [i[0] for i in itens]); ax.invert_yaxis()
    ax.set_xlim(0, max(i[1] for i in itens) * 1.12)
    ax.set_xlabel("ocorrências (57 execuções)")
    ax.set_title("(c) Falhas: nenhuma no protocolo; as lacunas estão na atuação", loc="left", fontsize=10.5,
                 fontweight="bold", pad=8)
    ax.grid(axis="y", visible=False)
    ax.legend(handles=[Patch(color=AQUA, label="barreira da RDL que funcionou"),
                       Patch(color=AMARELO, label="ação sem controle no NORI"),
                       Patch(color=LARANJA, label="Control sem efeito ou sem trava"),
                       Patch(color=CINZA, label="falha de protocolo ou execução")],
              loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=2, fontsize=7.8, frameon=False)

    # (d) intervenção na RAN: cota da URLLC × vazão entregue durante a cota (modelo: dispersão + densidade)
    ax = eixos["d"]
    pts = {m: [] for m, _, _ in GRUPOS}
    sem = 0
    for m, rs in por.items():
        for r in rs:
            for c in r.get("effect_per_control") or []:
                d = c["slices"]["2"]["during"]
                if d is None:
                    sem += 1
                else:
                    pts[m].append((c["quotas"]["2"], d))
    for m, rot, cor in GRUPOS:
        ax.scatter([q + espalhar(k, 1.6) for k, (q, _) in enumerate(pts[m])],
                   [v + espalhar(k + 7, 3.0) for k, (_, v) in enumerate(pts[m])],
                   s=26, alpha=0.6, color=cor, edgecolor="white", linewidth=0.5)
    todos = [p for v in pts.values() for p in v]
    sub = [p for p in todos if p[0] <= 36]
    k = sum(v for _, v in sub) / sum(q for q, _ in sub)
    teto = max(v for _, v in todos)
    xs = np.linspace(0, 100, 200)
    ax.plot(xs, np.minimum(k * xs, teto), color=TINTA, linewidth=1, linestyle="--")
    ax.text(41, k * 22, f"vazão ≈ {br(k, 2)} Mb/s por ponto de cota,\naté a oferta de {br(teto, 0)} Mb/s",
            fontsize=7.8, color=TINTA)
    ax.set_xlim(0, 100); ax.set_ylim(0, 185)
    ax.set_xlabel("cota de PRB aplicada à URLLC (%)")
    ax.set_ylabel("vazão URLLC na vigência (Mb/s)")
    nmud = tot("mudam")
    marg = eixos["m"]
    marg.sharex(ax)
    marg.set_title("(d) Na RAN: abaixo de 40 % a cota corta a URLLC", loc="left", fontsize=10.5,
                   fontweight="bold", pad=8)
    marg.text(0.0, 0.92, "densidade (KDE) da cota aplicada", transform=marg.transAxes, fontsize=7.5, color=TINTA2)
    for m, rot, cor in GRUPOS:
        qs = [q for q, _ in pts[m]]
        d = kde(qs, xs, log=False)
        marg.fill_between(xs, 0, d, color=cor, alpha=0.3, linewidth=0)
        marg.plot(xs, d, color=cor, linewidth=1.2)
    marg.set_yticks([]); marg.tick_params(labelbottom=False, bottom=False); marg.grid(False)
    for lado in ("left", "top", "right"):
        marg.spines[lado].set_visible(False)
    ax.legend(handles=[plt.Line2D([], [], marker="o", linestyle="", color=c, label=f"{r} ({len(pts[m])} Controls)")
                       for m, r, c in GRUPOS], loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2,
              fontsize=7.8, frameon=False)

    fig.suptitle("Da proposta à RAN: o que a RDL decidiu, onde falhou e o que mudou no NORI (campanha de 2/12, "
                 "RIC Release J, RDL no SDL)", x=0.01, ha="left", fontsize=11, fontweight="bold", color=TINTA)
    fig.supxlabel(f"Fonte: dados/execucoes.json (eventos das xApps e da kpm-probe; Controls e ACKs do PCAP "
             f"E2; vazão do NORI na vigência de cada Control). Em (d), {sem} Controls sem amostra de vazão na vigência "
             f"ficam de fora; densidade no topo: KDE da cota aplicada.", x=0.01, ha="left", fontsize=7, color=TINTA2)
    salvar(fig, args.out, "rdl_ran")
    return {"estatisticas": est, "safety": seguranca, "k_mbps_por_ponto": round(k, 3), "sem_amostra": sem,
            "pontos": {m: collections.Counter(q for q, _ in v) for m, v in pts.items()}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default=str(AQUI / "dados"))
    ap.add_argument("--out", default=str(AQUI / "figuras"))
    args = ap.parse_args()
    Path(args.out).mkdir(parents=True, exist_ok=True)
    res = {"series": fig_series(args), "linha_tempo": fig_linha_tempo(args), "kpm_ran": fig_kpm_ran(args),
           "acoes": fig_acoes(args), "rdl_ran": fig_rdl_ran(args)}
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str)[:4000])


if __name__ == "__main__":
    main()
