#!/usr/bin/env python3
"""Topologias dos cenários S0–S15, G1 e G2 em tema claro, a partir da configuração do projeto.

Nada é sorteado: os gNBs ficam nas coordenadas do código e os UEs aparecem como a região onde o ns-3 os
posiciona (caixa, disco ou anel), com a quantidade e a carga. As fontes são:

- S0–S7: as constantes de ``simulations/ns3/scenario_rdl_*.cc`` (citadas em ``TOPOLOGIA_NATIVA``);
  S2 e S3 usam o ``GridScenarioHelper`` do 5G-LENA, que põe cada UE em [x_bs, x_bs + comprimento] ×
  [y_bs, y_bs + altura] do gNB que lhe cabe (UE i → gNB i mod n);
- S8: ``nori-rc-slicing-flowmon`` (variante de ``.nori-dev/base/examples/nori-rc-slicing-demo.cc``): 1 gNB e 2 UEs;
- S9–S15, G1 e G2: os argumentos ``--gnbs`` e ``--ueGroups`` de ``simulations/ns3/conflicts/catalog.json``;
- propostas: ``conflicts/catalog.json``; Control aplicado no NORI (S0–S8): ``docs/apresentacao_v5/dados/resumo.json``.

S0–S8 formam a campanha avaliada (RIC Release J, 2/12). S9–S15, G1 e G2 não estão nela: as figuras os marcam como
cenários de generalização para a Fase 2 (CA-RDL, hoje RDL-N2).

Uso: python3 scripts/figuras_topologia_cenarios.py [--out docs/figures/02_cenarios_e_topologias]
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Patch, Rectangle, Wedge  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
CATALOGO = RAIZ / "simulations/ns3/conflicts/catalog.json"
RESUMO = RAIZ / "docs/apresentacao_v5/dados/resumo.json"

TINTA, TINTA2, GRADE, FUNDO = "#1f2430", "#5b6170", "#e3e6eb", "#ffffff"
NAVY, AZUL, LARANJA, AQUA, AMARELO, MAGENTA, ROXO, CINZA = (
    "#19355d", "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#8f6bd1", "#9aa0a6")
CORES_GRUPO = [AZUL, LARANJA, AQUA, ROXO, AMARELO]
FASE2 = "#7a4fbf"

NOME_XAPP = {"xslice": "xSlice", "energy_saving": "Energy Saving", "traffic_steering": "Traffic Steering",
             "load_balancer": "Load Balancer", "beamformer": "Beamformer", "isac_radar": "ISAC Radar",
             "rogue_xapp": "xApp rogue", "embb_throughput": "eMBB throughput", "fault_injector": "injetor de falhas",
             "ranslicer": "RANSlicer", "energy_saving_ru0": "EnergySaver RU 0",
             "energy_saving_ru1": "EnergySaver RU 1"}

# S0–S7: constantes do código (arquivo: linha) e carga de docs/03 §2.1.
TOPOLOGIA_NATIVA = {
    "S0": {"fonte": "scenario_rdl_no_conflict.cc:182-191", "banda": "3,5 GHz, 100 MHz",
           "gnbs": [(0, 0, 25), (250, 0, 25)],
           "ues": [{"tipo": "caixa", "x": (10, 240), "y": (-60, 60), "n": 30, "rot": "30 UEs, 256 B / 20 ms"}]},
    "S1": {"fonte": "scenario_rdl_direct_prb_conflict.cc:162-170", "banda": "3,5 GHz, 100 MHz",
           "gnbs": [(0, 0, 25)],
           "ues": [{"tipo": "anel", "c": (0, 0), "r": (10, 150), "n": 20,
                    "rot": "20 UEs, 1024 B / 200 µs (saturada)"}]},
    "S2": {"fonte": "scenario_rdl_tvs_conflict.cc:186-195 (GridScenarioHelper)", "banda": "3,5 GHz, 100 MHz",
           "gnbs": [(0, 0, 25), (80, 0, 25)], "nomes": ["gNB0 macro", "gNB1 small cell"],
           "ues": [{"tipo": "caixa", "x": (0, 200), "y": (0, 120), "n": 15, "rot": "15 UEs da gNB0"},
                   {"tipo": "caixa", "x": (80, 280), "y": (0, 120), "n": 15, "rot": "15 UEs da gNB1"}],
           "nota": "fatias por índice: 10 URLLC (128 B / 1 ms), 10 eMBB, 10 mMTC"},
    "S3": {"fonte": "scenario_rdl_energy_vs_qos.cc:176-186 (GridScenarioHelper)", "banda": "3,5 GHz, 50 MHz",
           "gnbs": [(0, 0, 15), (50, 0, 15)],
           "ues": [{"tipo": "caixa", "x": (0, 100), "y": (0, 80), "n": 10, "rot": "10 UEs da gNB0"},
                   {"tipo": "caixa", "x": (50, 150), "y": (0, 80), "n": 10, "rot": "10 UEs da gNB1"}],
           "nota": "UEs 0–9 URLLC, 10–19 eMBB"},
    "S4": {"fonte": "scenario_rdl_ts_vs_energy.cc:160-170", "banda": "3,5 GHz, 100 MHz",
           "gnbs": [(0, 0, 25), (200, 0, 15)], "nomes": ["gNB0 macro", "gNB1 small cell"],
           "ues": [{"tipo": "anel", "c": (0, 0), "r": (10, 80), "n": 40,
                    "rot": "40 UEs: 30 pesados (1024 B / 8 ms), 10 leves"}]},
    "S5": {"fonte": "scenario_rdl_temporal_pingpong.cc:84-85, 187-196", "banda": "3,5 GHz, 100 MHz",
           "gnbs": [(0, 0, 25), (150, 0, 25)],
           "ues": [{"tipo": "caixa", "x": (65, 85), "y": (-30, 30), "n": 24, "rot": "24 UEs no meio, 512 B / 10 ms"}]},
    "S6": {"fonte": "scenario_rdl_conflict_storm.cc:144, 164-174", "banda": "3,5 GHz, 100 MHz",
           "gnbs": [(0, 0, 25), (200, 0, 25), (0, 200, 25), (200, 200, 25)],
           "ues": [{"tipo": "caixa", "x": (-20, 220), "y": (-20, 220), "n": 30,
                    "rot": "30 UEs (--loadLevel=0), 512 B / 5 ms"}]},
    "S7": {"fonte": "scenario_rdl_fault_injection.cc:155-163", "banda": "3,5 GHz, 100 MHz",
           "gnbs": [(0, 0, 25), (200, 0, 25)],
           "ues": [{"tipo": "caixa", "x": (0, 200), "y": (-50, 50), "n": 20, "rot": "20 UEs, 512 B / 15 ms"}]},
    "S8": {"fonte": "nori-rc-slicing-demo.cc:229-236 (variante nori-rc-slicing-flowmon)",
           "banda": "3,5 GHz, 100 MHz; 300 Mb/s por UE",
           "gnbs": [(0, 0, 10)],
           "ues": [{"tipo": "ponto", "p": (20, 0), "n": 1, "rot": "UE 0: eMBB (SST 1)"},
                   {"tipo": "ponto", "p": (40, 0), "n": 1, "rot": "UE 1: URLLC (SST 2)"}]},
}

TEMA = {"S0": "sem conflito (controle)", "S1": "conflito direto de PRB", "S2": "conflito indireto (TVS)",
        "S3": "conflito direto de potência", "S4": "conflito entre células", "S5": "ping-pong temporal",
        "S6": "tempestade de conflitos", "S7": "injeção de falhas (xApp maliciosa)",
        "S8": "malha fechada E2 real (NORI)", "S9": "NTN direct-to-cell (LEO)", "S10": "gNB em UAV com bateria",
        "S11": "rodovia V2X por Uu (120 km/h)", "S12": "fábrica IIoT", "S13": "desastre rural",
        "S14": "ISAC como disputa de recursos", "S15": "xApp maliciosa em NTN",
        "G1": "GreenRAN campus: câmeras × sensores", "G2": "GreenRAN noite: sleep de vizinhas"}

AVALIADOS = [f"S{i}" for i in range(9)]
FASE_2 = [f"S{i}" for i in range(9, 16)] + ["G1", "G2"]


def argumento(args, nome):
    for a in args:
        if a.startswith(f"--{nome}="):
            return a.split("=", 1)[1]
    return None


def tabela(texto, colunas):
    return [[float(v) for v in item.split(",")][:colunas] for item in texto.split(";") if item]


def topologia_catalogo(cid, c):
    """S9–S15, G1, G2: --gnbs e --ueGroups do catálogo (n, cx, cy, rmin, rmax, intervalo_ms, vx, vy, z)."""
    args = c["args"]
    gnbs = tabela(argumento(args, "gnbs"), 3)
    grupos = tabela(argumento(args, "ueGroups"), 9)
    canal = argumento(args, "channel") or "padrão"
    bw = argumento(args, "bandwidth")
    freq = argumento(args, "centralFreq")
    banda = f"{canal}; {float(freq) / 1e9:.1f} GHz".replace(".", ",") if freq else f"{canal}; 3,5 GHz"
    banda += f", {float(bw) / 1e6:.0f} MHz" if bw else ", 100 MHz"
    geo = canal.startswith("NTN")
    if geo:  # lat, lon, alt -> km no plano local, a partir do centro dos feixes
        lat0 = sum(g[0] for g in gnbs) / len(gnbs)
        lon0 = sum(g[1] for g in gnbs) / len(gnbs)

        def plano(lat, lon):
            return ((lon - lon0) * 111.32 * math.cos(math.radians(lat0)), (lat - lat0) * 110.57)

        pos = [(*plano(g[0], g[1]), g[2] / 1000) for g in gnbs]
        ues = [{"tipo": "anel", "c": plano(g[1], g[2]), "r": (g[3] / 1000, g[4] / 1000), "n": int(g[0]),
                "rot": f"{int(g[0])} sensores, {g[5]:.0f} ms"} for g in grupos]
        banda += f"; feixes a {gnbs[0][2] / 1000:.0f} km de altitude sobre Belém"
    else:
        pos = [tuple(g) for g in gnbs]
        ues = []
        for g in grupos:
            vel = math.hypot(g[6], g[7])
            rot = f"{int(g[0])} UEs, {g[5]:g} ms".replace(".", ",")
            if vel:
                rot += f", {vel:.0f} m/s ({vel * 3.6:.0f} km/h)"
            ues.append({"tipo": "anel", "c": (g[1], g[2]), "r": (g[3], g[4]), "n": int(g[0]), "rot": rot,
                        "vel": (g[6], g[7]) if vel else None})
    return {"fonte": f"conflicts/catalog.json ({cid}: --gnbs, --ueGroups)", "banda": banda, "gnbs": pos,
            "ues": ues, "km": geo, "vizinhos": (c.get("topology") or {}).get("neighbors")}


def fmt_proposta(p):
    v = p["value"]
    par = {"PRB_QUOTA": f"PRB ≤ {v:g} %", "TX_POWER": f"potência {v:g} dBm",
           "HANDOVER": f"handover → gNB{int(v)}", "CELL_STATE": "desligar a célula" if v == 0 else f"estado {v}"}
    texto = par.get(p["parameter"], f"{p['parameter']} {v}")
    return f"{NOME_XAPP.get(p['xapp_id'], p['xapp_id'])}: {texto} (p{p['priority']})"


def controle_nori(resumo, cid):
    r = resumo.get(f"catalog:{cid}") or {}
    q = r.get("first_control_quotas") or {}
    if not r:
        return None
    if not q:
        return "NORI (catálogo, 2/12): sem Control; ação não atuável no NORI"
    cota = list(q)[0].replace("[(1, ", "").replace("), (2, ", "/").replace(")]", "")
    texto = f"NORI (catálogo, 2/12): Control eMBB/URLLC {cota} nas {r.get('runs')} execuções"
    if cid == "S8":
        mf = resumo.get("xapps:S8") or {}
        texto += f"; malha fechada: {mf.get('controls')} Controls em {mf.get('runs')} execuções"
    return texto


def desenhar(ax, cid, topo, props, controle, detalhe=True):
    escala = 1.0
    unid = "km" if topo.get("km") else "m"
    xs, ys = [], []
    legenda = []
    gx = [g[0] for g in topo["gnbs"]]
    gy = [g[1] for g in topo["gnbs"]]
    vao = max(max(gx) - min(gx), max(gy) - min(gy), 100.0)
    for i, u in enumerate(topo["ues"]):
        cor = CORES_GRUPO[i % len(CORES_GRUPO)]
        if u["tipo"] == "caixa":
            (x0, x1), (y0, y1) = u["x"], u["y"]
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor=cor, alpha=0.13, edgecolor=cor,
                                   linewidth=1.2, linestyle="--"))
            xs += [x0, x1]; ys += [y0, y1]
            lx, ly = x0 + 0.02 * (x1 - x0), y1 - 0.04 * (y1 - y0) - i * 0.0
        elif u["tipo"] == "anel":
            (cx, cy), (r0, r1) = u["c"], u["r"]
            ax.add_patch(Wedge((cx, cy), r1, 0, 360, width=r1 - r0, facecolor=cor, alpha=0.13, edgecolor=cor,
                               linewidth=1.2, linestyle="--"))
            xs += [cx - r1, cx + r1]; ys += [cy - r1, cy + r1]
            lx, ly = cx - 0.95 * r1, cy + 1.02 * r1
            if u.get("vel"):
                vx, vy = u["vel"]
                n = math.hypot(vx, vy)
                comp = max(0.9 * r1, 0.25 * vao)
                ax.add_patch(FancyArrowPatch((cx, cy + 0.05 * vao), (cx + comp * vx / n, cy + 0.05 * vao + comp * vy / n),
                                             arrowstyle="-|>", mutation_scale=14, color=cor, linewidth=1.8,
                                             zorder=6))
                ax.text(cx + 0.5 * comp * vx / n, cy + 0.08 * vao, f"{n:g} m/s ≈ {n * 3.6:.0f} km/h", fontsize=7, color=cor,
                        ha="center", va="bottom", fontweight="bold")
        else:
            (px, py) = u["p"]
            ax.plot(px, py, "o", color=cor, markersize=9, markeredgecolor="white", zorder=5)
            xs.append(px); ys.append(py)
            lx, ly = px, py + 2.2 + 2.2 * i
        if detalhe:
            legenda.append(Patch(facecolor=cor, alpha=0.35 if u["tipo"] != "ponto" else 1.0, edgecolor=cor,
                                 linestyle="--", label=u["rot"]))
        elif u["tipo"] == "ponto":
            ax.text(lx, ly, u["rot"].split(": ")[-1], fontsize=7.6, color=cor, va="bottom", fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75), zorder=6)
    nomes = topo.get("nomes") or [f"gNB{i}" for i in range(len(topo["gnbs"]))]
    for i, g in enumerate(topo["gnbs"]):
        x, y, h = g
        ax.plot(x, y, marker="^", color=NAVY, markersize=13 if detalhe else 10, markeredgecolor="white", zorder=7)
        alt = f"{h:.0f} km" if topo.get("km") else f"{h:g} m".replace(".", ",")
        ax.text(x, y, f"  {nomes[i]}\n  h = {alt}", fontsize=7.4 if detalhe else 6.4, color=NAVY,
                va="top", ha="left", zorder=8)
        xs.append(x); ys.append(y)
    # desligar célula e potência proposta: marca na gNB alvo
    for p in props:
        if p["gnb"] >= len(topo["gnbs"]):
            continue
        x, y, _ = topo["gnbs"][p["gnb"]]
        if p["parameter"] == "CELL_STATE" and p["value"] == 0:
            ax.plot(x, y, marker="o", markersize=22 if detalhe else 16, markerfacecolor="none",
                    markeredgecolor="#d03b3b", markeredgewidth=1.8, zorder=6)
        elif p["parameter"] == "TX_POWER" and detalhe:
            ax.annotate(f"{p['value']:g} dBm ({NOME_XAPP.get(p['xapp_id'], p['xapp_id'])})", (x, y),
                        xytext=(6, 10 + 11 * sum(1 for q in props[:props.index(p)] if q["gnb"] == p["gnb"]
                                                  and q["parameter"] == "TX_POWER")),
                        textcoords="offset points", fontsize=7, color="#9a6a00", fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85), zorder=9)
    # handover proposto: seta entre gNBs
    for p in props:
        if p["parameter"] == "HANDOVER":
            a, b = p["gnb"], int(p["value"])
            if a < len(topo["gnbs"]) and b < len(topo["gnbs"]) and a != b:
                (xa, ya, _), (xb, yb, _) = topo["gnbs"][a], topo["gnbs"][b]
                cor = MAGENTA if p["xapp_id"] == "load_balancer" else LARANJA
                ax.add_patch(FancyArrowPatch((xa, ya), (xb, yb), connectionstyle="arc3,rad=0.25" if a < b
                                             else "arc3,rad=0.25", arrowstyle="-|>", mutation_scale=13,
                                             color=cor, linewidth=1.5, zorder=4))
    dx = (max(xs) - min(xs)) or 50
    dy = (max(ys) - min(ys)) or 50
    m = 0.12 * max(dx, dy)
    ax.set_xlim(min(xs) - m, max(xs) + m * (2.2 if detalhe else 1.4))
    ax.set_ylim(min(ys) - m, max(ys) + m * 1.6)
    ax.set_aspect("equal", adjustable="datalim")
    ax.set_xlabel(f"x ({unid})", fontsize=8); ax.set_ylabel(f"y ({unid})", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.grid(color=GRADE, linewidth=0.6)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    ax.set_facecolor(FUNDO)
    if legenda:
        ax.legend(handles=legenda, loc="upper center", bbox_to_anchor=(0.5, -0.11), ncol=2, fontsize=8,
                  frameon=False, title="UEs (região de posicionamento no ns-3)", title_fontsize=8)


def figura_individual(cid, topo, c, controle, out):
    fase2 = cid in FASE_2
    props = c.get("proposals") or []
    fig = plt.figure(figsize=(11, 6.2))
    ax = fig.add_axes([0.07, 0.25, 0.55, 0.6])
    desenhar(ax, cid, topo, props, controle)
    cor_tit = FASE2 if fase2 else NAVY
    fig.text(0.015, 0.955, f"{cid}: {TEMA[cid]}", fontsize=14, fontweight="bold", color=cor_tit)
    fig.text(0.015, 0.905, topo["banda"], fontsize=9, color=TINTA2)
    if fase2:
        fig.text(0.985, 0.955, "Fase 2 (CA-RDL / RDL-N2): generalização", fontsize=9.5, color="white",
                 ha="right", fontweight="bold", bbox=dict(boxstyle="round,pad=0.35", fc=FASE2, ec="none"))
        fig.text(0.985, 0.91, "não avaliado na campanha S0–S8", fontsize=8.5, color=FASE2, ha="right")
    else:
        fig.text(0.985, 0.955, "campanha S0–S8 (RIC Release J)", fontsize=9.5, color="white", ha="right",
                 fontweight="bold", bbox=dict(boxstyle="round,pad=0.35", fc=NAVY, ec="none"))
    # quadro lateral: propostas (catálogo) e o que se mede
    y = 0.84
    fig.text(0.65, y, "Propostas das xApps (conflicts/catalog.json)", fontsize=9.5, fontweight="bold",
             color=TINTA)
    y -= 0.045
    for p in props:
        janela = f"{p['start']:g}–{p['end']:g} s".replace(".", ",")
        per = f", a cada {p['period']:g} s".replace(".", ",") if p.get("period") else ""
        fig.text(0.65, y, f"• {fmt_proposta(p)}", fontsize=8.2, color=TINTA)
        fig.text(0.665, y - 0.03, f"gNB{p['gnb']}, {janela}{per}", fontsize=7.4, color=TINTA2)
        y -= 0.068
        if y < 0.3 and props.index(p) < len(props) - 1:
            fig.text(0.65, y, f"… e mais {len(props) - props.index(p) - 1} propostas", fontsize=7.6,
                     color=TINTA2)
            y -= 0.04
            break
    y -= 0.01
    resumo_txt = c.get("summary", "")
    fig.text(0.65, y, "Conflito", fontsize=9.5, fontweight="bold", color=TINTA)
    import textwrap
    linhas = textwrap.wrap(resumo_txt, 62)[:6]
    for k, linha in enumerate(linhas):
        fig.text(0.65, y - 0.04 - 0.032 * k, linha, fontsize=7.6, color=TINTA2)
    if topo.get("nota"):
        fig.text(0.015, 0.87, topo["nota"], fontsize=8, color=TINTA2)
    rod = f"Topologia: {topo['fonte']}. UEs: região onde o ns-3 os posiciona (sem pontos sorteados)."
    if controle:
        fig.text(0.015, 0.045, controle, fontsize=8.5, color=NAVY, fontweight="bold")
    fig.text(0.015, 0.015, rod, fontsize=7, color=TINTA2)
    nome = f"{cid.lower()}_topologia{'_fase2' if fase2 else ''}_claro"
    for ext in ("png",):
        fig.savefig(Path(out) / f"{nome}.{ext}", dpi=170, facecolor="white")
    plt.close(fig)
    return f"{nome}.png"


def figura_grade(ids, topos, cat, resumo, titulo, sub, nome, out, cor):
    n = len(ids)
    cols = 3
    rows = math.ceil(n / cols)
    fig, axs = plt.subplots(rows, cols, figsize=(13.5, 4.05 * rows), layout="constrained")
    for ax in axs.flat[n:]:
        ax.axis("off")
    for ax, cid in zip(axs.flat, ids):
        props = cat[cid].get("proposals") or []
        desenhar(ax, cid, topos[cid], props, None, detalhe=False)
        ax.set_title(f"{cid}: {TEMA[cid]}", loc="left", fontsize=9.5, fontweight="bold", color=cor)
        n_ue = sum(u["n"] for u in topos[cid]["ues"])
        conf = "; ".join(sorted({f"{NOME_XAPP.get(p['xapp_id'], p['xapp_id'])}" for p in props}))
        ax.text(0.0, -0.2, f"{len(topos[cid]['gnbs'])} gNB, {n_ue} UEs; {topos[cid]['banda']}"[:95],
                transform=ax.transAxes, fontsize=6.6, color=TINTA2)
        ax.text(0.0, -0.26, f"xApps: {conf}"[:100], transform=ax.transAxes, fontsize=6.6, color=TINTA2)
        ctl = controle_nori(resumo, cid)
        if ctl:
            ax.text(0.0, -0.32, ctl.replace("NORI (catálogo, 2/12): ", "NORI: ")[:100], transform=ax.transAxes,
                    fontsize=6.6, color=NAVY, fontweight="bold")
        ax.set_xlabel("km" if topos[cid].get("km") else "m", fontsize=7, labelpad=1)
        ax.set_ylabel("")
    fig.suptitle(titulo, x=0.01, ha="left", fontsize=13, fontweight="bold", color=cor)
    fig.supxlabel(sub, x=0.01, ha="left", fontsize=7.5, color=TINTA2)
    for ext in ("png",):
        fig.savefig(Path(out) / f"{nome}.{ext}", dpi=170, facecolor="white")
    plt.close(fig)
    return f"{nome}.png"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(RAIZ / "docs/figures/02_cenarios_e_topologias"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cat = json.loads(CATALOGO.read_text(encoding="utf-8"))["scenarios"]
    resumo = json.loads(RESUMO.read_text(encoding="utf-8"))
    topos = {}
    for cid in AVALIADOS:
        topos[cid] = TOPOLOGIA_NATIVA[cid]
    for cid in FASE_2:
        topos[cid] = topologia_catalogo(cid, cat[cid])
    gerados = []
    for cid in AVALIADOS + FASE_2:
        gerados.append(figura_individual(cid, topos[cid], cat[cid], controle_nori(resumo, cid), out))
    gerados.append(figura_grade(
        AVALIADOS, topos, cat, resumo, "Topologias S0–S8: cenários da campanha avaliada (RIC Release J, 2/12)",
        "▲ gNB; área tracejada: região dos UEs; seta: handover proposto; círculo vermelho: célula que uma xApp quer desligar.\n"
        "S0–S7: topologia da pilha nativa (ns-3.48 + 5G-LENA), coordenadas do código; no NORI todos rodam sobre "
        "1 gNB e 2 UEs (S8). UEs: região de posicionamento do ns-3. Control: dados/resumo.json.",
        "topologias_s0_s8_claro", out, NAVY))
    gerados.append(figura_grade(
        FASE_2, topos, cat, resumo,
        "Fase 2 (CA-RDL / RDL-N2): cenários de generalização S9–S15, G1 e G2, fora da campanha S0–S8",
        "▲ gNB; área tracejada: região dos UEs; seta: handover proposto; círculo vermelho: célula que uma xApp quer desligar.\n"
        "Coordenadas de --gnbs e --ueGroups em simulations/ns3/conflicts/catalog.json (scenario_rdl_multicell). "
        "Compilados e com teste curto exploratório (docs/03 §2.4); campanha pareada pendente.",
        "topologias_fase2_s9_s15_g1_g2_claro", out, FASE2))
    manifesto = {"gerador": "scripts/figuras_topologia_cenarios.py",
                 "fontes": ["simulations/ns3/scenario_rdl_*.cc", "simulations/ns3/conflicts/catalog.json",
                            ".nori-dev/base/examples/nori-rc-slicing-demo.cc",
                            "docs/apresentacao_v5/dados/resumo.json"],
                 "natureza": "ilustração da configuração (topologia e propostas); não contém medidas",
                 "files_sha256": {}}
    for arq in sorted(out.glob("*_claro.*")):
        manifesto["files_sha256"][arq.name] = hashlib.sha256(arq.read_bytes()).hexdigest()
    (out / "manifesto_proveniencia.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n",
                                                     encoding="utf-8")
    print("\n".join(gerados))


if __name__ == "__main__":
    main()
