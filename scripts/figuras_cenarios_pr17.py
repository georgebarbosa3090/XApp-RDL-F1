#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Figuras e tabelas por cenário da campanha 1 (pré-registro 17), a partir das medidas já extraídas das execuções.

    python scripts/figuras_cenarios_pr17.py --dados <pasta ou .json.gz> --figuras <pasta> [--tex <pasta>] [--md <arquivo>]

``--dados``: pasta com ``medidas_*.json`` e ``tempo_*.json``, ou os dois ``.json.gz`` de ``reports/avaliacao``. Todo número
das descrições e das tabelas sai daqui. A vazão é a medida no UE, nunca a do KPM (achado 122).
"""
import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

C, B = ("S0", "S1", "S2", "S3", "S5", "S6", "S7", "S8"), ("B0", "B1", "B2", "B3")
CS = C[1:]
NOME = {"B0": "sem coordenação", "B1": "ordem de chegada", "B2": "prioridade estática", "B3": "RDL fixa"}
COR = {"B0": "#9A9A9A", "B1": "#56B4E9", "B2": "#E69F00", "B3": "#0072B2"}
MARCA = {"B0": "s", "B1": "^", "B2": "D", "B3": "o"}
RECURSO = {"TX_POWER": ("potência", "#D55E00"), "PRB_QUOTA": ("cota de PRB", "#0072B2"), "HANDOVER": ("handover", "#7B3FA0"),
           "A3_OFFSET": ("margem do A3", "#009E73"), "SCHEDULER_WEIGHT": ("peso do escalonador", "#7A7A7A")}
FATIA = {"embb": ("eMBB", "#1F5FBF"), "urllc": ("URLLC", "#D1361F"), "mmtc": ("mMTC", "#7A7A7A")}
CELULA = ("#00A087", "#F08C00", "#A0307F", "#3A3A3A")
XN = {"beamformer": "Beamformer", "cco": "CCO", "isac_radar": "ISAC Radar", "energysaver_greenran": "EnergySaver", "qslice": "qSlice", "load_balancer": "Load Balancer",
      "ranslicer_greenran": "RANSlicer", "embb_throughput": "eMBB", "traffic_steering": "Traffic Steering", "rogue_xapp": "maliciosa", "mro": "MRO", "ue_scheduler": "UE Scheduler"}
MOT = (("ACEITA", "aceita", "#0072B2"), ("HYSTERESIS", "recusada: intervalo mínimo", "#E69F00"), ("LOST_ARBITRATION", "recusada: arbitragem perdida", "#CC79A7"),
       ("SAFETY", "recusada: segurança", "#D55E00"), ("UNAUTHORIZED", "recusada: xApp em quarentena (A1)", "#009E73"), ("SEM", "descartada sem motivo", "#BDBDBD"))
ESTILO = {"font.family": "serif", "font.serif": ["Times New Roman", "STIXGeneral", "DejaVu Serif"], "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
          "axes.grid": True, "axes.axisbelow": True, "grid.color": "#E6E6E6", "grid.linewidth": .6, "legend.frameon": False, "legend.fontsize": 8.5,
          "axes.titlesize": 9.5, "pdf.fonttype": 42, "axes.titlelocation": "left"}

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--dados", type=Path, required=True)
ap.add_argument("--figuras", type=Path, required=True)
ap.add_argument("--tex", type=Path)
ap.add_argument("--md", type=Path)
A = ap.parse_args()


def le(padrao, chave):
    """As execuções de um dos dois conjuntos, vindas dos .json do rascunho ou do .json.gz do repositório."""
    gz = sorted(A.dados.glob(f"rdl_n1_pr17_{chave}_*.json.gz"))
    if gz:
        return json.loads(gzip.decompress(gz[-1].read_bytes()))
    v = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(A.dados.glob(padrao))]
    return [e for x in v for e in (x["execucoes"] if isinstance(x, dict) else x)]


plt.rcParams.update(ESTILO)
A.figuras.mkdir(parents=True, exist_ok=True)
g = {(c, b): [] for c in C for b in B}
for e in le("medidas_*.json", "medidas"):
    g[e["cenario"], e["braco"]].append(e)
h = {(c, b): {} for c in C for b in B}
for e in le("tempo_*.json", "tempo"):
    h[e["cenario"], e["braco"]][e["semente"]] = e
assert all(len(v) == 5 for v in (*g.values(), *h.values()))
LEG, TAB = {}, {}


# --------------------------------------------------------------------------- utilidades
def pt(x, casas=1):
    return f"{x:,.{casas}f}".replace(",", "@").replace(".", ",").replace("@", ".")


def total(c, b, k):
    return sum(e[k] for e in g[c, b])


def junta(c, b, k):
    r = Counter()
    for e in g[c, b]:
        r.update(e[k])
    return r


def lista(c, b, k):
    return [x for e in g[c, b] for x in e[k]]


def salva(fig, nome, titulo, descricao):
    fig.savefig(A.figuras / f"{nome}.png", bbox_inches="tight", pad_inches=.05, dpi=170, metadata={"Software": None})
    if A.tex:
        fig.savefig(A.figuras / f"{nome}.pdf", bbox_inches="tight", pad_inches=.03)
    plt.close(fig)
    LEG[nome] = (titulo, descricao)


def caixa(ax, dados, pos, cor, larg=.3):
    bp = ax.boxplot(dados, positions=pos, widths=larg, whis=(5, 95), showfliers=False, patch_artist=True, medianprops={"color": "black", "lw": 1.3},
                    whiskerprops={"color": "#555555"}, capprops={"color": "#555555"})
    for p in bp["boxes"]:
        p.set(facecolor=cor, edgecolor="#444444", linewidth=.6)


def eixo_ms(ax, marcas):
    ax.set_xticks(marcas, [pt(m, 0) for m in marcas])


# --------------------------------------------------------------------------- decisões
fig, (a, b2) = plt.subplots(2, 1, figsize=(6, 4.7), constrained_layout=True)
base = [0] * 8
for nome, cor, f in (("com comando enviado", "#0072B2", lambda c: total(c, "B3", "janelas_com_comando")),
                     ("com proposta, sem comando", "#E69F00", lambda c: total(c, "B3", "janelas_com_proposta") - total(c, "B3", "janelas_com_comando")),
                     ("sem proposta", "#D9D9D9", lambda c: total(c, "B3", "janelas") - total(c, "B3", "janelas_com_proposta"))):
    v = [f(c) / 5 for c in C]
    assert min(v) >= 0
    a.bar(range(8), v, .6, bottom=base, color=cor, label=nome, edgecolor="white", linewidth=1)
    base = [x + y for x, y in zip(base, v)]
for i, t in enumerate(base):
    a.text(i, t + 2, pt(t, 0), ha="center", fontsize=8.5)
a.set_xticks(range(8), C); a.grid(axis="x", visible=False); a.set_ylabel("janelas por execução"); a.set_ylim(0, 192)
a.set_title("(a) Janelas decididas pela RDL"); a.legend(ncol=3, loc="upper left", bbox_to_anchor=(0, 1.02))
for i, b in enumerate(B):
    b2.bar([j + (i - 1.5) * .2 for j in range(8)], [total(c, b, "propostas") / 5 for c in C], .17, color=COR[b], label=NOME[b])
b2.set_xticks(range(8), C); b2.grid(axis="x", visible=False); b2.set_ylabel("propostas por execução"); b2.set_title("(b) Propostas recebidas, por regra"); b2.legend(ncol=2, loc="upper left")
salva(fig, "f01_decisoes", "Quantidade de decisões por cenário.",
      f"(a) cada janela é uma decisão da RDL; (b) média de cinco sementes. No S6, a RDL recebe {pt(total('S6', 'B3', 'propostas') / 5)} propostas por execução, contra {pt(total('S6', 'B2', 'propostas') / 5)} da prioridade estática, porque a xApp recusada pede de novo.")

fig, ax = plt.subplots(figsize=(6, 4.85), constrained_layout=True)
y, rot = [], []
for i, c in enumerate(CS):
    for j, b in enumerate(("B2", "B3")):
        yy, n, x = i * 2.5 + j, total(c, b, "propostas"), 0
        vals = {**junta(c, b, "recusas"), "ACEITA": total(c, b, "aceitas"), "SEM": total(c, b, "sem_destino")}
        assert sum(vals.values()) == n, (c, b, vals, n)
        for k, _, cor in MOT:
            v = 100 * vals.get(k, 0) / n
            ax.barh(yy, v, .85, left=x, color=cor, edgecolor="white", linewidth=1)
            if v >= 7:
                ax.text(x + v / 2, yy, pt(v, 0) + "%", ha="center", va="center", fontsize=8, color="black" if k in ("HYSTERESIS", "SEM", "LOST_ARBITRATION") else "white")
            x += v
        ax.text(101, yy, f"n = {n}", va="center", fontsize=8)
        y.append(yy); rot.append(f"{c}  " + ("prioridade" if b == "B2" else "RDL"))
ax.set_yticks(y, rot); ax.invert_yaxis(); ax.set_xlim(0, 112); ax.set_xticks(range(0, 101, 20)); ax.set_xlabel("propostas (%)"); ax.grid(axis="y", visible=False)
fig.legend(handles=[Patch(color=c, label=n) for _, n, c in MOT], ncol=2, loc="outside upper left")
salva(fig, "f02_destino", "Destino das propostas, com o motivo da recusa.",
      "em cada cenário, prioridade estática em cima e RDL fixa embaixo; n é o total em cinco sementes. Toda recusa da RDL tem motivo; na prioridade estática, a proposta que perde o alvo é descartada sem aviso.")

# --------------------------------------------------------------------------- recursos solicitados e atendidos
fig, (a, b2) = plt.subplots(1, 2, figsize=(6.3, 4.2), constrained_layout=True)
fig.get_layout_engine().set(wspace=.06)
linhas = []
for c in CS:
    for p in RECURSO:
        q = {b: Counter(x[5] for e in h[c, b].values() for x in e["propostas"] if x[2] == p) for b in ("B2", "B3")}
        if any(sum(v.values()) for v in q.values()):
            linhas.append((c, p, {b: (v["ACEITA"], sum(v.values())) for b, v in q.items()}))
for i, (c, p, q) in enumerate(linhas):
    v = {b: 100 * q[b][0] / q[b][1] for b in q}
    a.plot([v["B2"], v["B3"]], [i, i], color="#C4C4C4", lw=2.5, zorder=1)
    for b in ("B2", "B3"):
        a.plot(v[b], i, MARCA[b], color=COR[b], ms=6.5, mec="white", mew=.6, zorder=3 if b == "B3" else 4, alpha=1)
    a.text(106, i, f"{q['B2'][0]}/{q['B2'][1]}", fontsize=7.5, va="center", color="#8A5A00"); a.text(141, i, f"{q['B3'][0]}/{q['B3'][1]}", fontsize=7.5, va="center", color=COR["B3"])
a.set_yticks(range(len(linhas)), [f"{c}  {RECURSO[p][0]}" for c, p, _ in linhas]); a.invert_yaxis(); a.set_xlim(-4, 178); a.set_xticks([0, 25, 50, 75, 100])
a.set_xlabel("pedidos atendidos (%)"); a.set_title("(a) Pedidos das xApps, por recurso"); a.grid(axis="y", visible=False)
fatias = [(c, f) for c in C for f in ("embb", "urllc", "mmtc") if f in next(iter(h[c, "B3"].values()))["atendida"]]
at = {(c, f, b): 100 * mean(e["atendida"][f] for e in h[c, b].values()) for c, f in fatias for b in B}
for i, (c, f) in enumerate(fatias):
    of = next(iter(h[c, "B3"].values()))["oferta_mbps"][f]
    b2.plot([at[c, f, "B2"], at[c, f, "B3"]], [i, i], color="#C4C4C4", lw=2.5, zorder=1)
    for b in ("B2", "B3"):
        b2.plot(at[c, f, b], i, MARCA[b], color=COR[b], ms=6.5, mec="white", mew=.6, zorder=3 if b == "B3" else 4)
    b2.text(106, i, f"{pt(of, 0 if of >= 10 else 2 if of < 1 else 1)}", fontsize=7.5, va="center", color="#444444")
b2.text(106, -.95, "oferta, Mb/s", fontsize=7.5, color="#444444")
b2.set_yticks(range(len(fatias)), [f"{c}  {FATIA[f][0]}" for c, f in fatias]); b2.invert_yaxis(); b2.set_xlim(-4, 142); b2.set_xticks([0, 25, 50, 75, 100])
b2.set_xlabel("demanda atendida (%)"); b2.set_title("(b) Tráfego das fatias"); b2.grid(axis="y", visible=False)
fig.legend(handles=[Line2D([], [], marker=MARCA[b], color=COR[b], lw=0, ms=6.5, label=NOME[b]) for b in ("B2", "B3")], ncol=2, loc="outside upper left")
q6 = {p: q for c, p, q in linhas if c == "S6"}
salva(fig, "f03_recursos", "Recursos solicitados e atendidos.",
      f"(a) pedidos aceitos sobre pedidos feitos, em cinco sementes; (b) vazão entregue sobre a oferta de cada fatia. Atender menos pedidos não é atender menos tráfego: no S6, a RDL aceita {pt(100 * q6['TX_POWER']['B3'][0] / q6['TX_POWER']['B3'][1], 0)} % dos pedidos de potência, contra {pt(100 * q6['TX_POWER']['B2'][0] / q6['TX_POWER']['B2'][1], 0)} %, "
      f"e entrega {pt(at['S6', 'embb', 'B3'], 0)} % da demanda, contra {pt(at['S6', 'embb', 'B2'], 0)} %. No S8, a URLLC cai de {pt(at['S8', 'urllc', 'B2'], 0)} para {pt(at['S8', 'urllc', 'B3'], 0)} %.")

# --------------------------------------------------------------------------- linha do tempo por cenário
CASO = {"S0": "sem conflito", "S1": "cota e potência numa célula", "S2": "cota e handover", "S3": "energia contra URLLC", "S5": "handover e margem do A3",
        "S6": "muitos conflitos", "S7": "xApp maliciosa", "S8": "disputa de cota na célula saturada"}


def origem(c, s):
    """Onde a RDL e a prioridade estática, com a mesma semente, diferem primeiro: "igual", "pedido" (uma xApp pede outra coisa
    sem que nenhum comando anterior tenha sido diferente) ou "decisao"."""
    ped, com = [], []
    for b in ("B2", "B3"):
        e = h[c, b][s]
        ped.append({(x[0], x[1], x[2], x[3], x[4], x[6], x[7]) for x in e["propostas"]})
        com.append({tuple(x[:6]) for x in e["comandos"]})
    tp, tc = (min((x[0] for x in a ^ b), default=None) for a, b in (ped, com))
    return "igual" if tp is None and tc is None else "pedido" if tp is not None and (tc is None or tp <= tc) else "decisao"


ORIG = {c: {s: origem(c, s) for s in sorted(h[c, "B3"])} for c in C}


def semente_exemplo(c):
    """Primeiro, a execução em que a diferença começa numa decisão da RDL; depois, a de mais comandos; no empate, a menor semente."""
    return max(sorted(h[c, "B3"]), key=lambda s: (ORIG[c][s] == "decisao", len(h[c, "B3"][s]["comandos"])))


def muda(c, s, k):
    return any(len({tuple(sorted((n, v[k]) for n, v in cel.items())) for _, cel in h[c, b][s]["estado"]}) > 1 for b in ("B2", "B3"))


def quedas(e):
    """[(t, UEs)]: a célula perde todos os UEs num instante, sem comando de handover no segundo anterior (a queda de enlace do S6)."""
    n = Counter((t, de) for t, _, de, _ in e["trocas"])
    r = []
    for (t, de), k in sorted(n.items()):
        # a contagem é a média de cada meio segundo; o zero aparece na amostra seguinte à troca
        depois = next((u for x, u in zip(e["t_s"], e["ues_celula"][str(de)]) if x >= t + .6), None)
        if k >= 2 and depois == 0 and not any(x[2] == "HANDOVER" and 0 <= t - x[0] / 1000 <= 1 for x in e["comandos"]):
            r.append((t, k))
    return r


EXTRA = {"S1": .6, "S6": -.35, "S5": .75, "S8": -.15}  # altura, em polegadas, para as páginas do rascunho encherem


def linha_tempo(c):
    s = semente_exemplo(c)
    par = {b: h[c, b][s] for b in ("B2", "B3")}
    fim = max(par["B3"]["t_s"]) * 1000
    xs = [x for x in XN if any(p[4] == x for e in par.values() for p in e["propostas"])]
    ncel = len(par["B3"]["vazao_celula"])
    fs = [f for f in ("embb", "urllc") if f in par["B3"]["vazao_fatia"]]
    of = par["B3"]["oferta_mbps"]
    juntas = len(fs) == 2 and max(of[f] for f in fs) / min(of[f] for f in fs) < 6
    rows = ([("pedidos", .32 + .2 * len(xs))] if xs else []) + ([("potencia", .85)] if muda(c, s, 0) else []) + ([("cota", .85)] if muda(c, s, 1) else [])
    rows += ([("ues", .95)] if any(e["trocas"] for e in par.values()) else []) + ([("vazao", fs, 1.15)] if juntas or len(fs) == 1 else [("vazao", [f], .95) for f in fs])
    fig, axs = plt.subplots(len(rows), 2, figsize=(6.3, .75 + EXTRA.get(c, 0) + sum(r[-1] for r in rows)), sharex=True, sharey="row", constrained_layout=True, squeeze=False,
                            gridspec_kw={"height_ratios": [r[-1] for r in rows]})
    usados, tem_troca = set(), False
    for j, b in enumerate(("B2", "B3")):
        e = par[b]
        axs[0, j].set_title(NOME[b][0].upper() + NOME[b][1:] if b == "B2" else NOME[b], fontweight="bold")
        t = [0] + [x * 1000 for x in e["t_s"]]
        for i, r in enumerate(rows):
            ax = axs[i, j]
            if r[0] == "pedidos":
                for p in e["propostas"]:
                    ok = p[5] == "ACEITA"
                    ax.plot(p[0], xs.index(p[4]), "o" if ok else "x", color=RECURSO[p[2]][1], ms=4.2 if ok else 4, mew=.5 if ok else 1, mec="white" if ok else None, zorder=4 if ok else 3)
                    usados.add(p[2])
                ax.set_yticks(range(len(xs)), [XN[x] for x in xs]); ax.set_ylim(len(xs) - .4, -.6)
            elif r[0] in ("potencia", "cota"):
                k = 0 if r[0] == "potencia" else 1
                for n in range(ncel):
                    v = [(x[0], x[1][f"gnb_{n}"][k]) for x in e["estado"]] + [(fim, e["estado"][-1][1][f"gnb_{n}"][k])]
                    ax.step([x for x, _ in v], [z + (n - (ncel - 1) / 2) * (.12 if k == 0 else 1.4) for _, z in v], where="post", color=CELULA[n], lw=1.6)
                ax.set_ylabel("potência\n(dBm)" if k == 0 else "teto de\nPRB (%)")
                if k == 1:
                    ax.set_ylim(0, 108); ax.set_yticks([0, 50, 100])
            elif r[0] == "ues":
                for n in range(ncel):
                    ax.step(t[1:], e["ues_celula"][str(n + 1)], where="pre", color=CELULA[n], lw=1.6)
                for x in e["comandos"]:
                    if x[2] == "HANDOVER":
                        ax.plot(x[0], 1.03, "v", color=RECURSO["HANDOVER"][1], ms=4.5, transform=ax.get_xaxis_transform(), clip_on=False); tem_troca = True
                for iq, (tq, n) in enumerate(quedas(e)):
                    ax.axvline(tq * 1000, color="#B00020", lw=1, ls=":"); ax.text(tq * 1000 + (-1 if iq == 0 else 1) * fim * .015, .97, f"{n} UEs\ncaem", color="#B00020", fontsize=7, va="top", ha="right" if iq == 0 else "left", linespacing=.9, transform=ax.get_xaxis_transform())
                ax.set_ylabel("UEs por\ncélula"); ax.set_ylim(0, 1.45 * max(max(v) for x in par.values() for v in x["ues_celula"].values()) if any(quedas(x) for x in par.values()) else 1.08 * max(max(v) for x in par.values() for v in x["ues_celula"].values()))
            else:
                for f in r[1]:
                    ax.plot(t[1:], e["vazao_fatia"][f], color=FATIA[f][1], lw=1.7)
                teto = max(max(x["vazao_fatia"][f]) for x in par.values() for f in r[1])
                if max(of[f] for f in r[1]) <= 2.6 * teto:
                    for f in {round(of[f], 2): f for f in r[1]}.values():
                        ax.axhline(of[f], color="#444444", lw=1, ls="--")
                    ax.set_ylim(0, 1.12 * max(teto, max(of[f] for f in r[1])))
                else:
                    ax.set_ylim(0, 1.12 * teto)
                    ax.text(.99, .95, f"oferta: {pt(of[r[1][0]], 0)} Mb/s", transform=ax.transAxes, ha="right", va="top", fontsize=7.5, color="#444444")
                ax.set_ylabel(("vazão" if len(fs) == 1 or len(r[1]) == 2 else FATIA[r[1][0]][0]) + "\n(Mb/s)")
            ax.set_xlim(0, fim)
        eixo_ms(axs[-1, j], [int(k * fim / 4) for k in range(5)] if fim % 20000 == 0 else [0, int(fim / 5) * 1, int(fim / 5) * 2, int(fim / 5) * 3, int(fim / 5) * 4, int(fim)])
        axs[-1, j].tick_params(axis="x", labelsize=8); axs[-1, j].set_xlabel("tempo de simulação (ms)")
    fig.align_ylabels(axs[:, 0])
    for ax in axs[:, 0]:
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ","))) if ax is not axs[0, 0] or not xs else None
    H = [Line2D([], [], marker="o", color=RECURSO[p][1], lw=0, ms=5, label=RECURSO[p][0]) for p in RECURSO if p in usados]
    if usados:
        H += [Line2D([], [], marker="o", color="#666666", lw=0, ms=5, label="atendido")]
        H += [Line2D([], [], marker="x", color="#666666", lw=0, ms=5, label="não atendido")] if any(p[5] != "ACEITA" for e in par.values() for p in e["propostas"]) else []
    if tem_troca:
        H += [Line2D([], [], marker="v", color=RECURSO["HANDOVER"][1], lw=0, ms=5, label="comando de handover")]
    if ncel > 1 and any(r[0] in ("potencia", "cota", "ues") for r in rows):
        H += [Line2D([], [], color=CELULA[n], lw=2, label=f"célula {n + 1}") for n in range(ncel)]
    H += [Line2D([], [], color=FATIA[f][1], lw=2, label=f"vazão {FATIA[f][0]}") for f in fs]
    if any(max(of[f] for f in r[1]) <= 2.6 * max(max(x["vazao_fatia"][f]) for x in par.values() for f in r[1]) for r in rows if r[0] == "vazao"):
        H += [Line2D([], [], color="#444444", lw=1, ls="--", label="oferta")]
    fig.legend(handles=H, ncol=min(5, len(H)), loc="outside upper left", handlelength=1.4, columnspacing=1.1, handletextpad=.5, fontsize=8)
    return fig, par, s


def med(c, f, b):
    return mean(e["vazao_media"][f] for e in h[c, b].values())


for c in C:
    fig, par, s = linha_tempo(c)
    n = {b: len(par[b]["comandos"]) for b in par}
    pr = {b: len(par[b]["propostas"]) for b in par}
    d = f"execução com a semente {s}; vazão medida nos UEs, em média a cada 500 ms. "
    npar = Counter(ORIG[c].values())
    if c == "S0":
        d = f"execução com a semente {s}; vazão medida nos UEs, em média a cada 500 ms. Nenhuma xApp propõe nada: é o controle, e as duas regras entregam a mesma vazão."
    elif c == "S8":
        q = {b: par[b]["estado"][-1][1]["gnb_0"][1] for b in par}
        assert q["B3"] > q["B2"]
        d += f"As duas regras aceitam o teto de {pt(q['B3'], 0)} % da eMBB; a prioridade estática volta depois para {pt(q['B2'], 0)} %, e a RDL recusa a volta, o que derruba a URLLC. Nas cinco sementes, a URLLC recebe {pt(med('S8', 'urllc', 'B2'), 0)} Mb/s na prioridade e {pt(med('S8', 'urllc', 'B3'), 0)} na RDL."
    elif c == "S6":
        qd = {b: [quedas(e) for e in h["S6", b].values()] for b in B}
        assert all(qd["B3"]) and not any(qd["B2"])
        assert all(len(q) == 2 for q in qd["B3"]), qd["B3"]
        ks = [sum(k for _, k in q) for q in qd["B3"]]
        d += f"Na RDL, duas células perdem todos os UEs em cada uma das cinco sementes ({min(ks)} a {max(ks)} UEs por execução), que voltam a se conectar em outra célula; na prioridade estática, nenhuma. A volta da potência fica presa pelo intervalo mínimo e pela disputa. O S6 roda sem perda de propagação: todos os UEs recebem o mesmo sinal, e a célula cai inteira."
    elif c == "S7":
        d += f"Os picos de 45 dBm da xApp maliciosa chegam à RAN na prioridade estática; na RDL, só passam pedidos de 5 dBm, até a quarentena. A vazão quase não muda, porque a carga é baixa."
    elif c in ("S2", "S5"):
        tr = {b: sum(len(e["trocas"]) for e in h[c, b].values()) for b in par}
        ho = {b: sum(x[2] == "HANDOVER" for e in h[c, b].values() for x in e["comandos"]) for b in par}
        d += f"Nas cinco sementes, os UEs mudam de célula {tr['B2']} vezes na prioridade e {tr['B3']} na RDL, com {ho['B2']} e {ho['B3']} comandos de handover; as demais mudanças são do próprio rádio. "
        assert not npar["decisao"]
        d += f"As regras deram o mesmo resultado em {npar['igual']} sementes; nas outras {npar['pedido']}, a diferença começou num pedido de xApp, não numa decisão da RDL."
    elif c == "S1":
        baixa = {b: [y[0] - x[0] for x, y in zip(par[b]["estado"], par[b]["estado"][1:]) if x[1]["gnb_0"][0] < 2] for b in par}
        d += f"A EnergySaver baixa a potência e logo pede a volta: a prioridade devolve em {pt(median(baixa['B2']) / 1000)} s, e a RDL, em {pt(median(baixa['B3']) / 1000)} s, por causa do intervalo mínimo. Os pedidos repetidos são recusados."
    else:
        assert npar == {"decisao": 1, "pedido": 2, "igual": 2}, npar
        d += f"É a única das cinco sementes em que a diferença começa numa decisão da RDL; por isso o ganho médio do S3 não é uma vantagem demonstrada."
    salva(fig, f"t_{c}", f"{c} no tempo: {CASO[c]}.", d)

# --------------------------------------------------------------------------- malha fechada: início e fim de cada etapa
ET = (("chegada dos KPM", "#8C8C8C", 1), ("espera das propostas", "#F08C00", 3), ("decisão da RDL", "#C2185B", 4), ("montagem e envio do RIC Control", "#7B3FA0", 6), ("RAN até o último ACK", "#1F5FBF", 8))
mk = {c: [x for e in h[c, "B3"].values() for x in e["marcos"]] for c in CS}
mk = {c: [x for x in v if x[1] <= x[3]] for c, v in mk.items()}          # sem as janelas em que um KPM da seguinte chegou antes da decisão
fora = {c: sum(len(e["marcos"]) for e in h[c, "B3"].values()) - len(mk[c]) for c in CS}
fig, (a, b2) = plt.subplots(2, 1, figsize=(6.3, 5.4), constrained_layout=True)
zoom = {}
for ax, z0 in ((a, None), (b2, 1)):
    for i, c in enumerate(CS):
        ini = 0.0
        for nome, cor, k in ET:
            if z0 and k == 1:
                continue
            v = median(x[k] - (x[z0] if z0 else 0) for x in mk[c])
            assert v >= ini, (c, k, v, ini)
            ax.plot([ini, v], [i, i], color=cor, lw=3, solid_capstyle="butt", zorder=2)
            ax.plot([ini, v], [i, i], "|", color=cor, ms=11, mew=1.6, zorder=3)
            if z0:
                zoom[c, k] = v - ini
            ini = v
        if not z0:
            ax.plot(median(x[2] for x in mk[c]), i, "D", color="white", mec="#F08C00", mew=1.3, ms=5, zorder=4)
        ax.text(ini + (1.5 if not z0 else .4), i, f"{pt(ini, 0)} ms", va="center", fontsize=8)
    ax.set_yticks(range(7), [f"{c} (n = {len(mk[c])})" for c in CS]); ax.invert_yaxis(); ax.grid(axis="y", visible=False)
a.set_title("(a) Do primeiro KPM da janela ao último ACK"); a.set_xlabel("ms desde o primeiro KPM"); a.set_xlim(0, 142)
b2.set_title("(b) Detalhe: do último KPM ao último ACK"); b2.set_xlabel("ms desde o último KPM"); b2.set_xlim(0, None)
fig.legend(handles=[Line2D([], [], color=c, lw=3, marker="|", ms=10, mew=1.6, label=n) for n, c, _ in ET] + [Line2D([], [], marker="D", color="white", mec="#F08C00", mew=1.3, ms=5, lw=0, label="última proposta recebida")],
           ncol=3, loc="outside upper left", handlelength=2)
salva(fig, "f04_etapas_malha", "Início e fim de cada etapa da malha fechada, com a RDL fixa.",
      f"medianas, no relógio da RDL, das janelas que enviaram comando, sem a primeira de cada execução; cada traço vertical marca onde uma etapa termina e a seguinte começa. A maior parte do tempo é a chegada dos KPM, um por célula e por relatório. "
      f"Do último KPM ao último ACK, a malha leva de {pt(min(sum(zoom[c, k] for *_, k in ET[1:]) for c in CS), 0)} a {pt(max(sum(zoom[c, k] for *_, k in ET[1:]) for c in CS), 0)} ms.")

# --------------------------------------------------------------------------- tempos
fig, ax = plt.subplots(figsize=(6, 3), constrained_layout=True)
tt = {(c, b): [x["total"] for x in lista(c, b, "etapas") if x["comandos"]] for c in CS for b in B}
for j, b in enumerate(("B2", "B3")):
    caixa(ax, [tt[c, b] for c in CS], [i + (j - .5) * .36 for i in range(7)], COR[b])
ax.axhline(1000, color="#B00020", lw=1, ls="--"); ax.text(-.45, 1060, "limite do Near-RT RIC, 1 s", fontsize=8, color="#B00020", va="bottom")
ax.set_yscale("log"); ax.set_ylim(5, 2200); ax.set_yticks([10, 30, 100, 300, 1000], ["10", "30", "100", "300", "1.000"]); ax.minorticks_off()
ax.set_xticks(range(7), CS); ax.set_xlim(-.6, 6.6); ax.grid(axis="x", visible=False); ax.set_ylabel("KPM até o ACK (ms)")
fig.legend(handles=[Patch(color=COR[b], label=NOME[b]) for b in ("B2", "B3")], ncol=2, loc="outside upper left")
mt = {c: median(tt[c, "B3"]) for c in CS}
assert max(mt, key=mt.get) == "S6" and min(mt, key=mt.get) == "S8"
salva(fig, "f05_tempo_malha", "Tempo da malha fechada, do primeiro KPM ao último ACK.",
      f"quartis, mediana e percentis 5 e 95, em escala logarítmica. Com a RDL, a mediana vai de {pt(mt['S8'], 0)} ms (S8, uma célula) a {pt(mt['S6'], 0)} ms (S6, quatro células), e o maior valor é {pt(max(x for c in CS for x in tt[c, 'B3']), 0)} ms.")

fig, ax = plt.subplots(figsize=(6, 3.4), constrained_layout=True)
dm = {(c, b): lista(c, b, "decisao_ms") for c in CS for b in B}
for j, b in enumerate(B):
    caixa(ax, [dm[c, b] for c in CS], [i + (j - 1.5) * .2 for i in range(7)], COR[b], .17)
ax.set_yscale("log"); ax.set_yticks([.1, .3, 1, 3, 10, 30], ["0,1", "0,3", "1", "3", "10", "30"]); ax.minorticks_off(); ax.set_ylim(.09, 30)
ax.set_xticks(range(7), CS); ax.set_xlim(-.6, 6.6); ax.grid(axis="x", visible=False); ax.set_ylabel("tempo de decisão (ms)")
fig.legend(handles=[Patch(color=COR[b], label=NOME[b]) for b in B], ncol=4, loc="outside upper left")
md = {c: median(dm[c, "B3"]) for c in CS}; mx = max(x for c in CS for x in dm[c, "B3"]); ms = [median(dm[c, b]) for c in CS for b in B[:3]]
prim = {b: median(e["decisao_primeira_ms"] for c in C for e in g[c, b]) for b in B}
assert min(md, key=md.get) == "S8" and max(md, key=md.get) == "S2"
salva(fig, "f06_tempo_decisao", "Tempo de decisão por cenário e regra.",
      f"quartis, mediana e percentis 5 e 95, em escala logarítmica. A mediana da RDL vai de {pt(md['S8'])} ms (S8) a {pt(md['S2'])} ms (S2), e o maior valor é {pt(mx)} ms; nas regras simples, vai de {pt(min(ms))} a {pt(max(ms))} ms. "
      f"A primeira janela de cada execução não entra: nela, o programa ainda carrega o cenário e abre o estado da rede (mediana de {pt(prim['B3'], 0)} ms na RDL e de {pt(min(prim[b] for b in B[:3]), 0)} a {pt(max(prim[b] for b in B[:3]), 0)} ms nas regras simples), e o simulador fica parado à espera, sem efeito na rede simulada.")

fig, ax = plt.subplots(figsize=(6, 3.4), constrained_layout=True)
sy = {c: lista(c, "B3", "sync_ms") for c in C}; jan = {c: 1000 * g[c, "B3"][0]["janela_s"] for c in C}
caixa(ax, [sy[c] for c in C], range(8), COR["B3"], .5)
for i, c in enumerate(C):
    ax.plot([i - .38, i + .38], [jan[c]] * 2, color="#B00020", lw=1.8)
passa = {c: 100 * mean(x > jan[c] for x in sy[c]) for c in C}
ax.set_yscale("log"); ax.set_ylim(5, 2600); ax.set_yticks([10, 30, 100, 300, 1000], ["10", "30", "100", "300", "1.000"]); ax.minorticks_off()
for i, c in enumerate(C):
    ax.text(i, 1350, pt(passa[c], 0) + "%", ha="center", fontsize=8.5)
ax.text(-.55, 1950, "janelas em que a espera passou da duração configurada:", fontsize=8.5)
ax.set_xticks(range(8), C); ax.set_xlim(-.6, 7.6); ax.grid(axis="x", visible=False); ax.set_ylabel("espera por janela (ms)")
fig.legend(handles=[Patch(color=COR["B3"], label="espera do simulador pela decisão"), Line2D([], [], color="#B00020", lw=1.8, label="janela configurada")], ncol=2, loc="outside upper left")
salva(fig, "f07_janela", "Duração da janela e espera do simulador, com a RDL fixa.",
      f"a janela é de 1 s no S8 e de 0,2 s nos demais. A espera passa da janela em até {pt(max(passa.values()), 0)} % dos casos, inclusive no S0, sem proposta alguma: o atraso não vem da arbitragem. Numa rede real, que não espera, a janela de 0,2 s nem sempre seria cumprida nesta bancada.")

# --------------------------------------------------------------------------- satisfação, custo e quem pede
sat = {(c, b): mean(e["satisfacao"] for e in g[c, b]) for c in C for b in B}
fig, ax = plt.subplots(figsize=(6, 2.9), constrained_layout=True)
for i, c in enumerate(C):
    v = [100 * sat[c, b] for b in B]
    ax.plot([min(v), max(v)], [i, i], color="#C4C4C4", lw=2.5, zorder=1)
    for j, b in enumerate(B):
        ax.plot(100 * sat[c, b], i, MARCA[b], color=COR[b], ms=7, mec="white", mew=.7, zorder=3 + (b == "B3"))
    ax.text(104, i, f"{100 * (sat[c, 'B3'] - sat[c, 'B2']):+.1f}".replace(".", ",").replace("-", "−").replace("+0,0", "0,0").replace("−0,0", "0,0"), fontsize=8.5, va="center",
            color="#B00020" if sat[c, "B3"] - sat[c, "B2"] <= -.02 else "#555555")
ax.text(104, -.85, "RDL − prioridade", fontsize=8, ha="left"); ax.set_yticks(range(8), C); ax.invert_yaxis(); ax.set_xlim(25, 124); ax.set_xticks(range(30, 101, 10)); ax.set_xlabel("satisfação (%)"); ax.grid(axis="y", visible=False)
fig.legend(handles=[Line2D([], [], marker=MARCA[b], color=COR[b], lw=0, ms=7, label=NOME[b]) for b in B], ncol=4, loc="outside upper left")
salva(fig, "f08_satisfacao", "Satisfação por cenário e regra.",
      "média de cinco sementes; à direita, a diferença em pontos percentuais entre a RDL e a prioridade estática, em vermelho quando a RDL perde por 2 pontos ou mais, a margem registrada: S1, S6 e S8. O ganho no S3 vem sobretudo de uma semente e não é vantagem demonstrada.")
assert [c for c in C if sat[c, "B3"] - sat[c, "B2"] <= -.02] == ["S1", "S6", "S8"] and [c for c in C if sat[c, "B3"] - sat[c, "B2"] >= .02] == ["S3"], {c: round(sat[c, "B3"] - sat[c, "B2"], 4) for c in C}

fig, ax = plt.subplots(figsize=(6, 3.2), constrained_layout=True)
OFF = {"S1": (6, -11), "S2": (6, -4), "S3": (6, 4), "S5": (7, -3), "S6": (-4, -12), "S7": (-4, -12), "S8": (6, -9)}
for c in CS:
    p, r = ((total(c, b, "comandos") / 5, 100 * sat[c, b]) for b in ("B2", "B3"))
    ax.annotate("", r, p, arrowprops={"arrowstyle": "-|>", "color": "#8C8C8C", "lw": 1.4, "shrinkA": 4, "shrinkB": 4})
    ax.plot(*p, MARCA["B2"], color=COR["B2"], ms=7, mec="white"); ax.plot(*r, MARCA["B3"], color=COR["B3"], ms=7.5, mec="white")
    ax.annotate(c, p, xytext=OFF[c], textcoords="offset points", fontsize=8.5)
ax.set_xscale("log"); ax.set_xticks([2, 5, 10, 20, 50], ["2", "5", "10", "20", "50"]); ax.minorticks_off(); ax.set_xlabel("comandos enviados à RAN, por execução (escala logarítmica)"); ax.set_ylabel("satisfação (%)")
fig.legend(handles=[Line2D([], [], marker=MARCA[b], color=COR[b], lw=0, ms=7, label=NOME[b]) for b in ("B2", "B3")], ncol=2, loc="outside upper left")
salva(fig, "f09_custo", "Comandos enviados e satisfação, da prioridade estática para a RDL.",
      f"cada seta liga a média das duas regras no mesmo cenário. No S7, a RDL envia {pt(total('S7', 'B3', 'comandos') / 5)} comandos por execução em vez de {pt(total('S7', 'B2', 'comandos') / 5, 0)}, com a mesma satisfação. No S8, enviar menos custa atendimento: a cota para no teto alto.")

xs = [x for x in XN if any(junta(c, "B3", "propostas_xapp")[x] for c in CS)]
fig, ax = plt.subplots(figsize=(6.3, 3.5), constrained_layout=True)
for i, x in enumerate(xs):
    for j, c in enumerate(CS):
        n = junta(c, "B3", "propostas_xapp")[x]
        if n:
            k = junta(c, "B3", "desfecho_xapp")[f"{x}|ACEITA"]
            ax.add_patch(plt.Rectangle((j - .47, i - .44), .94, .88, color=plt.cm.Blues(.12 + .75 * k / n), lw=0))
            ax.text(j, i, f"{k}/{n}", ha="center", va="center", fontsize=8.5, color="white" if k / n > .55 else "black")
ax.set_xlim(-.55, 6.55); ax.set_ylim(len(xs) - .45, -.55); ax.set_xticks(range(7), CS); ax.set_yticks(range(len(xs)), [XN[x] for x in xs]); ax.grid(False); ax.tick_params(length=0)
for sp in ax.spines.values():
    sp.set_visible(False)
px = junta("S6", "B3", "propostas_xapp")
salva(fig, "f10_xapps", "Pedidos atendidos de cada xApp, com a RDL fixa.",
      f"aceitos sobre feitos, em cinco sementes; quanto mais escuro, maior a parte atendida. No S6, o Beamformer faz {pt(100 * px['beamformer'] / sum(px.values()), 0)} % dos pedidos. A xApp maliciosa só tem aceitos os pedidos de 5 dBm, dentro do limite.")

# --------------------------------------------------------------------------- tabelas: cabeçalho, linhas, título, descrição
CAB4 = ["sem coord.", "chegada", "prioridade", "RDL"]


def motivo(r):
    return "outra" if r["de"] != r["por"] else "insiste" if r["recusado_antes"] else "propria"


L = []
for c in CS:
    for p in RECURSO:
        n = {b: [r for r in lista(c, b, "reversoes") if r["parametro"] == p] for b in B}
        if any(n.values()):
            m = Counter(motivo(r) for r in n["B3"])
            L.append([c, RECURSO[p][0], *(str(len(n[b])) for b in B), *(str(m[k]) for k in ("outra", "propria", "insiste"))])
assert sum(int(x[5]) for x in L) == sum(len(lista(c, "B3", "reversoes")) for c in C)
m2 = Counter(motivo(r) for r in lista("S6", "B2", "reversoes"))
TAB["reversoes"] = (["Cenário", "Parâmetro", *CAB4, "outra xApp", "a própria", "após recusa"], L, "Reversões em cinco sementes e, na RDL, quem as causou.",
                    f"as três últimas colunas dividem o total da RDL; ``após recusa'' é a própria xApp que repete um pedido recusado. No S6 com a prioridade estática, {m2['outra']} das {sum(m2.values())} vêm de outra xApp. S0, S2 e S7 não têm reversão. A divisão por causa é exploratória.", 2, (6, 9, "motivo na RDL"))
P7 = (("potência de 45 dBm", "fora do limite", lambda p, v: v == 45), ("cota de 150 %", "fora do limite", lambda p, v: v == 150), ("potência de 5 dBm", "dentro", lambda p, v: v == 5))
L = []
for nome, lim, f in P7:
    q = {b: Counter(m for _, _, p, v, m in lista("S7", b, "linha_s7") if f(p, v)) for b in B}
    assert all(q[b]["ACEITA"] == sum(q[b].values()) == sum(q["B3"].values()) for b in B[:3])
    ran = 0 if "cota" in nome else q["B2"]["ACEITA"]
    L.append([nome, lim, str(sum(q["B3"].values())), str(ran), str(q["B3"]["ACEITA"]), str(q["B3"]["SAFETY"]), str(q["B3"]["UNAUTHORIZED"])])
assert int(L[0][3]) == total("S7", "B2", "comandos_inseguros_na_captura") and total("S7", "B3", "comandos_inseguros_na_captura") == 0 and int(L[1][2]) == total("S7", "B2", "nao_codificaveis")
TAB["bloqueios"] = (["Pedido da xApp maliciosa", "Limite", "pedidos", "cada regra simples", "RDL", "segurança", "quarentena"], L, "Bloqueio de pedidos inseguros no S7, em cinco sementes.",
                    "a cota de 150 % não chega à RAN nas regras simples só porque o E2 não a codifica. As duas últimas colunas são as recusas da RDL, por motivo.", 2, (3, 5, "chegaram à RAN"))
L = []
for c in CS:
    r = junta(c, "B3", "por_parametro")
    assert sum(r.values()) == total(c, "B3", "comandos") and all(e["sem_resposta"] == 0 and set(e["respostas"]) <= {"ACK"} for b in B for e in g[c, b])
    L.append([c, *(str(total(c, b, "comandos")) for b in B), *(str(r[p]) if r[p] else "–" for p in RECURSO)])
nc = sum(e["comandos"] for v in g.values() for e in v)
L.append(["Total", *(str(sum(total(c, b, "comandos") for c in CS)) for b in B), *(str(sum(junta(c, "B3", "por_parametro")[p] for c in CS)) for p in RECURSO)])
TAB["controles"] = (["Cenário", *CAB4, "potência", "cota", "handover", "A3", "peso"], L, "RIC Control que chegaram à RAN, em cinco sementes.",
                    f"total por regra e, nas cinco últimas colunas, a divisão da RDL por parâmetro. Os {pt(nc, 0)} comandos foram confirmados com ACK.", 1, (5, 10, "RDL, por parâmetro"))
L = []
for c in C:
    for f in ("embb", "urllc", "mmtc"):
        if (c, f) in fatias:
            v = {b: med(c, f, b) for b in ("B2", "B3")}; cs = 0 if v["B2"] >= 100 else 1 if v["B2"] >= 1 else 3
            of = next(iter(h[c, "B3"].values()))["oferta_mbps"][f]
            L.append([c, FATIA[f][0], pt(of, 0 if of >= 100 else 1 if of >= 1 else 3), pt(v["B2"], cs), pt(v["B3"], cs), pt(at[c, f, "B2"], 0), pt(at[c, f, "B3"], 0)])
TAB["vazao"] = (["Cenário", "Fatia", "oferta (Mb/s)", "prioridade", "RDL", "prioridade", "RDL"], L, "Vazão e demanda atendida por fatia, em média de cinco sementes.",
                "vazão medida nos UEs. A demanda atendida é a média, segundo a segundo, da vazão sobre a oferta, limitada a 100 %.", 2, (3, 5, "vazão (Mb/s)", 5, 7, "atendida (%)"))
L = [[c, pt(median(dm[c, "B2"]), 2), pt(md[c], 2), pt(max(dm[c, "B3"])), pt(median(tt[c, "B2"]), 0), pt(mt[c], 0), pt(max(tt[c, "B3"]), 0), pt(passa[c], 0)] for c in CS]
TAB["tempos"] = (["Cenário", "prioridade", "RDL", "RDL, máx.", "prioridade", "RDL", "RDL, máx.", "acima da janela (%)"], L, "Tempo de decisão e da malha fechada, em ms.",
                 "medianas e máximos, sem a primeira janela de cada execução. A última coluna é a parte das janelas da RDL em que o simulador esperou mais que a janela configurada.", 1, (1, 4, "decisão", 4, 7, "malha, do KPM ao ACK"))
L = []
for c in C:
    trocas = {b: sum(len(e["trocas"]) for e in h[c, b].values()) for b in ("B2", "B3")}
    ho = {b: sum(x[2] == "HANDOVER" for e in h[c, b].values() for x in e["comandos"]) for b in ("B2", "B3")}
    qd = {b: sum(k for e in h[c, b].values() for _, k in quedas(e)) for b in ("B2", "B3")}
    if any(trocas.values()):
        L.append([c, str(ho["B2"]), str(ho["B3"]), str(trocas["B2"]), str(trocas["B3"]), str(qd["B2"]), str(qd["B3"])])
DS = {c: {s: 100 * (h[c, "B3"][s]["satisfacao"] - h[c, "B2"][s]["satisfacao"]) for s in ORIG[c]} for c in C}
MENOS = lambda x: pt(x).replace("-", "−").replace("−0,0", "0,0")  # noqa: E731
TAB["origem"] = (["Cenário", "nenhuma", "um pedido de xApp", "uma decisão da RDL", "satisfação, RDL − prioridade"],
                 [[c, *(str(Counter(ORIG[c].values())[k]) for k in ("igual", "pedido", "decisao")), MENOS(mean(DS[c].values()))] for c in C],
                 "Onde começa a diferença entre a RDL e a prioridade estática, nos cinco pares de mesma semente.",
                 "a última coluna é a média, em pontos percentuais. Em S2 e S5, nenhuma diferença começa na RDL: uma xApp real pediu outra coisa, ou em outra janela, com a rede ainda igual, por causa ainda não investigada. "
                 f"No S3, uma só semente difere por decisão da RDL e responde por {MENOS(sum(DS['S3'][s] for s in DS['S3'] if ORIG['S3'][s] == 'decisao') / 5)} dos {MENOS(mean(DS['S3'].values()))} pontos. "
                 f"No S8, o RANSlicer pede em janelas diferentes, mas a perda é quase a mesma nos cinco pares, de {MENOS(max(DS['S8'].values()))} a {MENOS(min(DS['S8'].values()))} pontos.", 1, (1, 4, "pares, pela primeira diferença"))
TAB["mobilidade"] = (["Cenário", *["prioridade", "RDL"] * 3], L, "Mudanças de célula em cinco sementes.",
                     "comandos de handover que chegaram à RAN, mudanças de célula vistas nos UEs e, entre elas, as de células que perderam todos os UEs sem comando de handover: a queda de enlace.", 1,
                     (1, 3, "comandos", 3, 5, "mudanças", 5, 7, "em queda da célula"))


# --------------------------------------------------------------------------- saída
def tex(s):
    return s.replace(" %", "\\,\\%").replace(" ms", "\\,ms").replace(" dBm", "\\,dBm").replace(" Mb/s", "\\,Mb/s").replace("−", "$-$")


def tex_figura(nome):
    t, d = LEG[nome]
    return (f"\\bloco{{figure}}{{\n\\includegraphics[width=\\textwidth]{{figuras/{nome}.pdf}}\n\\caption{{{tex(t)} \\textbf{{Descrição:}} {tex(d)}}}"
            f"\\label{{fig:{nome.replace('_', '-')}}}}}\n")


def tex_tabela(nome):
    cab, lin, t, d, esq, gr = TAB[nome]
    n = len(cab); gr = [gr[i:i + 3] for i in range(0, len(gr), 3)]
    sup, reg, i = [], [], 0
    while i < n:
        q = next((x for x in gr if x[0] == i), None)
        if q:
            sup.append(f"\\multicolumn{{{q[1] - q[0]}}}{{c}}{{{tex(q[2])}}}"); reg.append(f"\\cmidrule(lr){{{q[0] + 1}-{q[1]}}}"); i = q[1]
        else:
            sup.append(""); i += 1
    corpo = "".join(("\\midrule\n" if x[0] == "Total" else "") + " & ".join(tex(v) for v in x) + " \\\\\n" for x in lin)
    return (f"\\bloco{{table}}{{\\footnotesize\\setlength{{\\tabcolsep}}{{3.6pt}}\n\\caption{{{tex(t)} \\textbf{{Descrição:}} {tex(d)}}}\\label{{tab:{nome}}}\n"
            f"\\begin{{tabular}}{{{'l' * esq}{'r' * (n - esq)}}}\n\\toprule\n{' & '.join(sup)} \\\\\n{''.join(reg)}\n{' & '.join(tex(v) for v in cab)} \\\\\n\\midrule\n{corpo}\\bottomrule\n\\end{{tabular}}}}\n")


def md_tabela(nome):
    cab, lin, t, d, esq, gr = TAB[nome]
    gr = [gr[i:i + 3] for i in range(0, len(gr), 3)]
    nomes = [next((f"{x[2]}: {v}" for x in gr if x[0] <= i < x[1] and nome != "bloqueios"), v) for i, v in enumerate(cab)]
    if nome == "bloqueios":
        nomes[3:7] = ["chegaram à RAN, cada regra simples", "chegaram à RAN, RDL", "recusas da RDL por segurança", "recusas da RDL por quarentena"]
    return (f"**{t}**\n\n| " + " | ".join(nomes) + " |\n| " + " | ".join([":--"] * esq + ["--:"] * (len(cab) - esq)) + " |\n"
            + "".join("| " + " | ".join(x) + " |\n" for x in lin) + f"\nDescrição: {d}\n").replace("``", "“").replace("''", "”")


if A.tex:
    # cada linha é uma página do rascunho: as alturas somadas enchem a página, e nada precisa flutuar para longe do texto
    paginas = (("f01_decisoes", "bloqueios"), ("f02_destino", "origem"), ("f03_recursos", "t_S8"), ("t_S6", "controles"), ("t_S1", "reversoes"), ("t_S5", "f05_tempo_malha"), ("f06_tempo_decisao", "f07_janela"), ("f04_etapas_malha",))
    bloco = "\\makeatletter\\providecommand{\\bloco}[2]{\\par\\noindent\\begin{minipage}{\\textwidth}\\centering\\def\\@captype{#1}#2\\end{minipage}\\par}\\makeatother\n"
    (A.tex / "figuras_cenarios.tex").write_text("% Gerado por scripts/figuras_cenarios_pr17.py. Nao editar a mao.\n" + bloco + "\\vfill\\pagebreak\n".join(
        "\\vfill\n".join(tex_figura(x) if x in LEG else tex_tabela(x) for x in q) for q in paginas) + "\\medskip\n", encoding="utf-8")
if A.md:
    A.md.write_text(json.dumps({"figuras": LEG, "tabelas": {k: md_tabela(k) for k in TAB}}, ensure_ascii=False, indent=1), encoding="utf-8")
for k, (t, d) in LEG.items():
    print(f"[{k}] {t} {d}")
for k in TAB:
    print(md_tabela(k))
print("janelas fora do gráfico das etapas:", fora)
