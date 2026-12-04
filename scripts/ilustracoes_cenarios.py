#!/usr/bin/env python3
"""Ilustrações dos cenários S0–S15, G1 e G2, para entendimento (fora de escala, tema claro).

Diferente de figuras_topologia_cenarios.py (topologia exata), aqui cada cenário vira uma cena:
gNBs com ícone do tipo de nó, UEs com ícone do tipo de dispositivo, as propostas das xApps e a
decisão da RDL desenhadas sobre a cena e num painel do Near-RT RIC.

Nada é inventado:
- posições e alturas das gNBs e áreas dos UEs: TOPOLOGIA_NATIVA (S0–S8) e --gnbs/--ueGroups do
  catalog.json (S9–S15, G1, G2), as mesmas de figuras_topologia_cenarios.py;
- propostas: catalog.json (primeira ocorrência por xApp, gNB e parâmetro);
- decisão: o motor da RDL-N1 rodado agora sobre o catálogo. S0–S7 e S9–G2 pelo cronograma do B3
  (scripts/certification/run_conflict_experiment.decide, EEVS aditivo, com a topologia do cenário);
  S8 por src/closed_loop/catalog_loop.decide_catalog (bancada NORI).
- os UEs aparecem dentro da área configurada em posições de uma sequência fixa (R2), sem sorteio;
  no ns-3 a posição exata de cada UE vem do gerador do simulador.

Uso: python3 scripts/ilustracoes_cenarios.py [--out docs/figures/02_cenarios_e_topologias/ilustracoes]
"""
import argparse
import hashlib
import json
import logging
import math
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import (Circle, ConnectionPatch, Ellipse, FancyArrowPatch,  # noqa: E402
                                FancyBboxPatch, Polygon, Rectangle)

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "scripts" / "certification"))
os.environ.setdefault("RDL_METRICS_PORT", "0")

from figuras_topologia_cenarios import TOPOLOGIA_NATIVA, topologia_catalogo  # noqa: E402

CATALOGO = RAIZ / "simulations/ns3/conflicts/catalog.json"
OUT_PADRAO = RAIZ / "docs/figures/02_cenarios_e_topologias/ilustracoes"

TINTA, CINZA, CINZA_CLARO = "#1f2933", "#8a94a3", "#d5dae1"
VERDE_OK, VERMELHO = "#1e8e3e", "#d62828"
COR_XAPP = {"xslice": "#1f6fd1", "energy_saving": "#2e9e4f", "traffic_steering": "#e07b00",
            "load_balancer": "#7b4fc9", "beamformer": "#0e9aa7", "isac_radar": "#c2378b",
            "rogue_xapp": "#d62828", "fault_injector": "#8b1e1e", "embb_throughput": "#b8860b",
            "ranslicer": "#1f4fa0", "energy_saving_ru0": "#2e9e4f", "energy_saving_ru1": "#5cb85c"}
NOME_XAPP = {"xslice": "xSlice", "energy_saving": "Energy Saving", "traffic_steering": "Traffic Steering",
             "load_balancer": "Load Balancer", "beamformer": "Beamformer", "isac_radar": "ISAC Radar",
             "rogue_xapp": "xApp maliciosa", "fault_injector": "Injetor de falhas",
             "embb_throughput": "Vazão eMBB", "ranslicer": "RANSlicer",
             "energy_saving_ru0": "EnergySaver RU 0", "energy_saving_ru1": "EnergySaver RU 1"}

# Cena de cada cenário: ambiente, tipo de cada gNB, ícone e rótulo de cada grupo de UEs, título e frase.
# Os tipos seguem a configuração (altura e papel declarados no .cc ou no catálogo).
CENA = {
    "S0": dict(amb="cidade", gnb=["macro", "macro"], ue=[("celular", None)],
               tit="S0 · Sem conflito (controle)",
               sub="Duas xApps agem em gNBs diferentes: a RDL deixa as duas passarem."),
    "S1": dict(amb="cidade", gnb=["macro"], ue=[("celular", None)],
               tit="S1 · Conflito direto de PRB",
               sub="xSlice e Energy Saving pedem cotas de PRB opostas na mesma célula saturada."),
    "S2": dict(amb="cidade", gnb=["macro", "small"], ue=[("fatias", None), ("fatias", None)],
               tit="S2 · Conflito indireto: fatiamento × Traffic Steering",
               sub="xSlice reserva PRB na macro enquanto o Traffic Steering leva UEs dela para a small cell."),
    "S3": dict(amb="cidade", gnb=["small", "small"], ue=[("fatias2", None), ("fatias2", None)],
               tit="S3 · Conflito direto de potência: energia × QoS",
               sub="xSlice exige 40 dBm e Energy Saving pede 10 dBm na mesma célula."),
    "S4": dict(amb="cidade", gnb=["macro", "small"], ue=[("celular", None)],
               tit="S4 · Conflito entre células: Traffic Steering × Energy Saving",
               sub="Os UEs vão para a small cell no mesmo momento em que ela teria a potência cortada."),
    "S5": dict(amb="cidade", gnb=["macro", "macro"], ue=[("celular", None)],
               tit="S5 · Ping-pong de handover",
               sub="Traffic Steering e Load Balancer empurram os mesmos UEs de um lado para o outro."),
    "S6": dict(amb="cidade", gnb=["macro"] * 4, ue=[("celular", None)],
               tit="S6 · Tempestade de conflitos",
               sub="Cinco xApps disputam PRB e potência nas quatro gNBs na mesma janela de decisão."),
    "S7": dict(amb="cidade", gnb=["macro", "macro"], ue=[("celular", None)],
               tit="S7 · Injeção de falhas: xApp maliciosa",
               sub="Pedidos fora dos limites físicos param no Safety Guard antes da arbitragem."),
    "S8": dict(amb="bancada", gnb=["small"], ue=[("embb", "UE 0 · eMBB (SST 1)"), ("urllc", "UE 1 · URLLC (SST 2)")],
               tit="S8 · Malha fechada com E2 real (bancada NORI)",
               sub="KPM do ns-3 pela E2, decisão da RDL no SDL e cota de PRB de volta por Control E2SM-RC."),
    "S9": dict(amb="ntn", gnb=["sat", "sat"], ue=[("sensor", None), ("sensor", None)],
               tit="S9 · NTN direct-to-cell: sensores rurais via LEO",
               sub="Traffic Steering passa os sensores para o feixe 1 enquanto o Energy Saving quer desligá-lo."),
    "S10": dict(amb="cidade", gnb=["macro", "uav"], ue=[("celular", None), ("celular", None)],
                tit="S10 · gNB em UAV com bateria limitada",
                sub="Traffic Steering alivia a macro no UAV enquanto o Energy Saving reduz a potência dele."),
    "S11": dict(amb="rodovia", gnb=["macro", "macro", "macro"], ue=[("carro", None), ("celular", None)],
                tit="S11 · Rodovia (V2X por Uu, 120 km/h)",
                sub="Traffic Steering antecipa o handover e o Load Balancer devolve: ping-pong entre células."),
    "S12": dict(amb="fabrica", gnb=["indoor"], ue=[("sensor", "20 sensores críticos (2 ms)"),
                                                     ("camera", "10 câmeras (1 ms)")],
                tit="S12 · Fábrica (IIoT)",
                sub="Sensores críticos e câmeras numa célula indoor: xSlice × Energy Saving na cota de PRB."),
    "S13": dict(amb="rural", gnb=["macro", "macro", "macro"], ue=[("celular", None)] * 3,
                tit="S13 · Desastre rural",
                sub="A gNB0 falha; os UEs dela precisam da gNB1, que o Energy Saving quer desligar."),
    "S14": dict(amb="cidade", gnb=["small"], ue=[("celular", None)],
                tit="S14 · ISAC como disputa de recursos",
                sub="O radar quer reservar PRB para sensoriamento; o xSlice quer 80 % para comunicação."),
    "S15": dict(amb="ntn", gnb=["sat", "sat"], ue=[("sensor", None), ("sensor", None)],
                tit="S15 · xApp maliciosa em NTN",
                sub="Handover para célula inexistente e 90 dBm, misturados a propostas legítimas."),
    "G1": dict(amb="campus", gnb=["ru", "ru"], ue=[("camera", "6 câmeras HD (5 Mb/s)"), ("sensor", "30 sensores")],
               tit="G1 · GreenRAN campus: câmeras × sensores",
               sub="RANSlicer reserva a RU 0 para as câmeras; o EnergySaver quer cortar a cota."),
    "G2": dict(amb="noite", gnb=["ru", "ru"], ue=[("celular", None), ("celular", None)],
               tit="G2 · GreenRAN noite: UEs na borda de duas RUs",
               sub="Os dois EnergySavers querem dormir as RUs vizinhas enquanto os UEs vão de uma para a outra."),
}
ALTURA_ICONE = {"macro": 2.6, "small": 1.9, "ru": 1.7, "indoor": 0.0, "uav": 4.2, "sat": 6.5}
SHEAR, ACHATA = 0.38, 0.55


def proj(x, y):
    return x + SHEAR * y, ACHATA * y


def r2(k):
    """Sequência R2 (Roberts): pontos bem espalhados em [0, 1)², fixos para cada k."""
    return (0.5 + k * 0.7548776662466927) % 1.0, (0.5 + k * 0.5698402909980532) % 1.0


def pontos_grupo(g, k0=0):
    pts = []
    for k in range(g["n"]):
        u, v = r2(k + k0)
        if g["tipo"] == "caixa":
            pts.append((g["x"][0] + u * (g["x"][1] - g["x"][0]), g["y"][0] + v * (g["y"][1] - g["y"][0])))
        elif g["tipo"] == "anel":
            r = math.sqrt(g["r"][0] ** 2 + v * (g["r"][1] ** 2 - g["r"][0] ** 2))
            pts.append((g["c"][0] + r * math.cos(2 * math.pi * u), g["c"][1] + r * math.sin(2 * math.pi * u)))
        else:
            pts.append(g["p"])
    return pts


# ------------------------------------------------------------------ decisão (motor real)
def decisoes(cat):
    logging.disable(logging.CRITICAL)
    import run_conflict_experiment as rce
    from src.closed_loop import catalog_loop as cl
    res = {}
    for cid, spec in cat["scenarios"].items():
        props, vistos = [], set()
        for p in spec["proposals"]:
            chave = (p["xapp_id"], int(p["gnb"]), p["parameter"])
            if chave not in vistos:
                vistos.add(chave)
                props.append({"xapp": p["xapp_id"], "gnb": int(p["gnb"]), "par": p["parameter"],
                              "valor": p["value"], "prio": p["priority"], "estado": "nao"})
        if cid == "S8":
            r = cl.decide_catalog("S8", "gnb_268_341_00000001", {"RRU.PrbUsedDl": 236, "RRU.PrbAvailDl": 139},
                                  [{"ue_id": 1, "measurements": {"DRB.NetworkSlicing.SST": 1}},
                                   {"ue_id": 2, "measurements": {"DRB.NetworkSlicing.SST": 2}}],
                                  cl.load_catalog(CATALOGO))
            sel = {(a["xapp_id"], a["parameter"]) for a in r["selected"]}
            estrat = sorted({x.get("strategy") for x in r.get("resolutions") or [] if x.get("strategy")})
            for p in props:
                p["estado"] = "ok" if (p["xapp"], p["par"]) in sel else "nao"
            fonte = "catalog_loop.decide_catalog (NORI)"
        else:
            _, _, sched, log = rce.decide(cid, "B3", cat)
            sel = {(a["xapp_id"], int(a["gnb"]), a["parameter"]) for a in sched}
            rej = {}
            for e in log:
                for j in e.get("rejections") or []:
                    rej.setdefault(j["action_id"].rsplit("-", 1)[0], []).append((j.get("reason", ""), str(j.get("detail", ""))))
            estrat = sorted({x.get("strategy") for e in log for x in e.get("resolutions") or [] if x.get("strategy")})
            for p in props:
                if (p["xapp"], p["gnb"], p["par"]) in sel:
                    p["estado"] = "ok"
                    continue
                motivos = rej.get(f'{p["xapp"]}-g{p["gnb"]}-{p["par"]}', [])
                razoes = {r for r, _ in motivos}
                detalhe = " ".join(d for _, d in motivos)
                if "SAFETY" in razoes:
                    p["estado"] = "safety"
                    p["motivo"] = "fora da topologia" if "topology" in detalhe else "fora dos limites"
                elif "LOST_ARBITRATION" in razoes:
                    p["estado"] = "arbitragem"
                    p["motivo"] = ("ping-pong" if "ping-pong" in detalhe else
                                   "entre células" if "INTER_CELL" in detalhe else "")
            fonte = "run_conflict_experiment.decide (B3, EEVS aditivo)"
        if not estrat and any(p["estado"] == "ok" for p in props):
            estrat = ["sem conflito: passa direto"]
        res[cid] = {"props": props, "estrategias": estrat, "fonte": fonte}
    logging.disable(logging.NOTSET)
    return res


# ------------------------------------------------------------------ ícones
def caixa_iso(ax, x0, y0, w, d, h, cor, z=2):
    """Prédio: caixa sobre o chão (x0, y0, largura w, profundidade d), altura h na tela."""
    a, b, c, dd = proj(x0, y0), proj(x0 + w, y0), proj(x0 + w, y0 + d), proj(x0, y0 + d)
    ax.add_patch(Polygon([a, b, (b[0], b[1] + h), (a[0], a[1] + h)], fc=cor, ec="#9aa5b1", lw=0.6, zorder=z))
    ax.add_patch(Polygon([b, c, (c[0], c[1] + h), (b[0], b[1] + h)], fc=sombra(cor), ec="#9aa5b1", lw=0.6, zorder=z))
    ax.add_patch(Polygon([(p[0], p[1] + h) for p in (a, b, c, dd)], fc="#f4f6f8", ec="#9aa5b1", lw=0.6, zorder=z))


def sombra(cor, f=0.85):
    cor = cor.lstrip("#")
    r, g, b = (int(cor[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % (int(r * f), int(g * f), int(b * f))


def arvore(ax, X, Y, u, z=3):
    ax.plot([X, X], [Y, Y + 0.35 * u], color="#8b6b4a", lw=1.2, zorder=z)
    ax.add_patch(Circle((X, Y + 0.55 * u), 0.28 * u, fc="#7cb87c", ec="#5d9a5d", lw=0.6, zorder=z))


def torre(ax, X, Y, h, tipo, cor="#4a5563", z=6):
    if tipo == "macro":
        for s in (-1, 1):
            ax.plot([X + s * 0.22 * h / 2.6, X], [Y, Y + h], color=cor, lw=1.6, zorder=z)
        for f in (0.25, 0.5, 0.75):
            w = 0.22 * h / 2.6 * (1 - f)
            ax.plot([X - w, X + w], [Y + f * h, Y + f * h], color=cor, lw=0.8, zorder=z)
        for dx in (-0.16, 0, 0.16):
            ax.add_patch(Rectangle((X + dx * h / 2.6 - 0.05 * h / 2.6, Y + 0.86 * h), 0.1 * h / 2.6, 0.2 * h / 2.6,
                                   fc="#e9edf2", ec=cor, lw=0.8, zorder=z + 1))
    else:
        ax.plot([X, X], [Y, Y + h], color=cor, lw=2.2, zorder=z)
        ax.add_patch(Rectangle((X - 0.09 * h / 1.9, Y + 0.82 * h), 0.18 * h / 1.9, 0.26 * h / 1.9,
                               fc="#e9edf2", ec=cor, lw=0.9, zorder=z + 1))
    topo = (X, Y + h * 1.08)
    for r in (0.18, 0.3):
        ax.add_patch(matplotlib.patches.Arc(topo, r * h, r * h * 0.8, theta1=20, theta2=160, color=cor, lw=0.8, zorder=z))
    return topo


def teto_indoor(ax, X, Y, u, z=6):
    ax.add_patch(FancyBboxPatch((X - 0.45 * u, Y + 2.1 * u), 0.9 * u, 0.35 * u, boxstyle="round,pad=0.02",
                                fc="#ffffff", ec="#4a5563", lw=1.0, zorder=z))
    ax.plot([X, X], [Y + 2.45 * u, Y + 2.75 * u], color="#4a5563", lw=1.0, zorder=z)
    ax.plot([X, X], [Y, Y + 2.1 * u], color=CINZA, lw=0.6, ls=":", zorder=z - 1)
    return (X, Y + 2.8 * u)


def drone(ax, X, Y, u, z=8):
    for dx, dy in ((-0.5, 0.18), (0.5, 0.18), (-0.35, -0.12), (0.35, -0.12)):
        ax.add_patch(Ellipse((X + dx * u, Y + dy * u), 0.42 * u, 0.12 * u, fc="#cfd6de", ec="#4a5563", lw=0.7, zorder=z))
        ax.plot([X, X + dx * u], [Y, Y + dy * u], color="#4a5563", lw=1.0, zorder=z - 1)
    ax.add_patch(FancyBboxPatch((X - 0.2 * u, Y - 0.12 * u), 0.4 * u, 0.24 * u, boxstyle="round,pad=0.02",
                                fc="#4a5563", ec="#4a5563", zorder=z + 1))
    ax.add_patch(Rectangle((X - 0.1 * u, Y - 0.42 * u), 0.2 * u, 0.28 * u, fc="#e9edf2", ec="#4a5563", lw=0.8, zorder=z))
    return (X, Y + 0.35 * u)


def satelite(ax, X, Y, u, z=8):
    ax.add_patch(Rectangle((X - 0.25 * u, Y - 0.2 * u), 0.5 * u, 0.4 * u, fc="#d9a441", ec="#7a5a1e", lw=0.8, zorder=z))
    for s in (-1, 1):
        x0 = X + s * 0.3 * u - (0.9 * u if s < 0 else 0)
        ax.add_patch(Rectangle((x0, Y - 0.14 * u), 0.9 * u, 0.28 * u, fc="#2f5d9e", ec="#1d3b66", lw=0.8, zorder=z))
        for f in (0.33, 0.66):
            ax.plot([x0 + f * 0.9 * u] * 2, [Y - 0.14 * u, Y + 0.14 * u], color="#9fbfe8", lw=0.5, zorder=z + 1)
    return (X, Y + 0.3 * u)


def dispositivo(ax, X, Y, u, tipo, cor, z=5):
    s = 0.27 * u
    if tipo == "carro":
        ax.add_patch(FancyBboxPatch((X - 1.6 * s, Y), 3.2 * s, 1.0 * s, boxstyle="round,pad=0.02,rounding_size=0.3",
                                    fc=cor, ec=sombra(cor, 0.6), lw=0.6, zorder=z))
        for dx in (-0.9, 0.9):
            ax.add_patch(Circle((X + dx * s, Y), 0.32 * s, fc="#333", zorder=z + 1))
    elif tipo == "sensor":
        ax.plot([X, X], [Y, Y + 1.2 * s], color="#6b7280", lw=0.8, zorder=z)
        ax.add_patch(Circle((X, Y + 1.4 * s), 0.45 * s, fc=cor, ec=sombra(cor, 0.6), lw=0.6, zorder=z + 1))
    elif tipo == "camera":
        ax.plot([X, X], [Y, Y + 1.6 * s], color="#6b7280", lw=0.9, zorder=z)
        ax.add_patch(Rectangle((X - 0.3 * s, Y + 1.5 * s), 1.2 * s, 0.6 * s, fc=cor, ec=sombra(cor, 0.6), lw=0.6, zorder=z + 1))
        ax.add_patch(Circle((X + 0.95 * s, Y + 1.8 * s), 0.22 * s, fc="#222", zorder=z + 2))
    else:
        ax.add_patch(FancyBboxPatch((X - 0.38 * s, Y), 0.76 * s, 1.3 * s, boxstyle="round,pad=0.02,rounding_size=0.15",
                                    fc=cor, ec=sombra(cor, 0.6), lw=0.6, zorder=z))
        ax.add_patch(Rectangle((X - 0.26 * s, Y + 0.25 * s), 0.52 * s, 0.85 * s, fc="#f4f8ff", lw=0, zorder=z + 1))


def selo(ax, X, Y, texto, cor, u, ok=True, z=12):
    ax.text(X, Y, texto, fontsize=8.2, color=cor if ok else "#6b7280", zorder=z, ha="left", va="center",
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=cor if ok else "#b8c0cc", lw=1.0,
                      ls="-" if ok else "--"))


def marcador(ax, X, Y, p, u, z=16):
    """Círculo numerado: cheio com a cor da xApp se aplicada; vazado e tracejado se não; borda vermelha se barrada."""
    cor = COR_XAPP.get(p["xapp"], TINTA)
    ok = p["estado"] == "ok"
    borda = VERMELHO if p["estado"] == "safety" else cor
    ax.add_patch(Circle((X, Y), 0.3 * u, fc=cor if ok else "white", ec=borda, lw=2.0 if ok else 1.6,
                        ls="-" if ok else (0, (2, 1.5)), zorder=z))
    ax.text(X, Y, str(p["n"]), color="white" if ok else borda, fontsize=10, weight="bold", ha="center", va="center",
            zorder=z + 1)


def alerta(ax, X, Y, u, z=13):
    ax.add_patch(Polygon([(X, Y + 0.42 * u), (X - 0.26 * u, Y - 0.02 * u), (X + 0.26 * u, Y - 0.02 * u)],
                         fc=VERMELHO, ec="white", lw=1.0, zorder=z))
    ax.text(X, Y + 0.13 * u, "!", color="white", fontsize=9, ha="center", va="center", weight="bold", zorder=z + 1)


# ------------------------------------------------------------------ texto das propostas
def nome_no(cid, g):
    if CENA[cid]["amb"] == "ntn":
        return f"feixe {g}"
    if cid in ("G1", "G2"):
        return f"RU {g}"
    return f"gNB{g}"


def texto_acao(cid, p):
    v = p["valor"]
    if p["par"] == "PRB_QUOTA":
        return f"cota de PRB {v:g} %"
    if p["par"] == "TX_POWER":
        return f"potência {v:g} dBm"
    if p["par"] == "HANDOVER":
        destino = nome_no(cid, int(v)) + (" (inexistente)" if int(v) >= len(CENA[cid]["gnb"]) else "")
        return f"handover → {destino}"
    if p["par"] == "CELL_STATE":
        return "desligar a célula" if v == 0 else f"estado {v:g}"
    return f"{p['par']} {v:g}"


ESTADO = {"ok": ("✓ aplicada", VERDE_OK), "nao": ("✗ não selecionada", "#6b7280"),
          "arbitragem": ("✗ perdeu a arbitragem", "#6b7280"), "safety": ("✗ barrada no Safety Guard", VERMELHO)}


def rotulo_estado(p):
    rot, cor = ESTADO[p["estado"]]
    if p.get("motivo"):
        rot += f"\n   ({p['motivo']})"
    return rot, cor


# ------------------------------------------------------------------ cena
def desenhar_cena(ax, cid, topo, dec):
    cena = CENA[cid]
    gnbs = topo["gnbs"]
    grupos = topo["ues"]
    if cena["amb"] == "ntn":  # norte para a direita: os dois feixes lado a lado na cena
        gnbs = [(g[1], -g[0], g[2]) for g in gnbs]
        grupos = [dict(g, c=(g["c"][1], -g["c"][0])) for g in grupos]
    xs, ys = [g[0] for g in gnbs], [g[1] for g in gnbs]
    for g in grupos:
        if g["tipo"] == "caixa":
            xs += list(g["x"]); ys += list(g["y"])
        elif g["tipo"] == "anel":
            xs += [g["c"][0] - g["r"][1], g["c"][0] + g["r"][1]]; ys += [g["c"][1] - g["r"][1], g["c"][1] + g["r"][1]]
        else:
            xs.append(g["p"][0]); ys.append(g["p"][1])
    sx, sy = max(xs) - min(xs), max(ys) - min(ys)
    m = 0.12 * max(sx, sy, 1)
    x0, x1, y0, y1 = min(xs) - m, max(xs) + m, min(ys) - max(m, 0.25 * sx * 0 + m), max(ys) + m
    if (y1 - y0) < 0.35 * (x1 - x0):  # cena muito alongada: abre o chão para caber a profundidade
        c = (y0 + y1) / 2
        y0, y1 = c - 0.175 * (x1 - x0), c + 0.175 * (x1 - x0)
    W = proj(x1, y1)[0] - proj(x0, y0)[0]
    u = 0.045 * W

    # chão e ambiente
    amb = cena["amb"]
    chao = {"cidade": "#eef1f4", "rodovia": "#e8f0e3", "fabrica": "#f3efe7", "rural": "#e9f1e1",
            "ntn": "#e6f0dc", "campus": "#edf2ea", "noite": "#e4e8f0", "bancada": "#f1f3f6"}[amb]
    ax.add_patch(Polygon([proj(x0, y0), proj(x1, y0), proj(x1, y1), proj(x0, y1)], fc=chao, ec="#c9d1db", lw=1.0, zorder=0))
    L, P = x1 - x0, y1 - y0
    if amb in ("cidade", "campus", "noite"):
        n = 9
        for i in range(n):
            f, g = r2(i + 40)
            w = L / n * 0.7
            caixa_iso(ax, x0 + i * L / n + 0.15 * L / n, y1 + 0.02 * P, w, 0.1 * P, (1.2 + 2.2 * g) * u,
                      "#dfe6ee" if amb != "noite" else "#cdd5e2", z=1)
        if amb == "campus":
            for i in range(7):
                f, g = r2(i + 70)
                X, Y = proj(x0 + (0.05 + 0.9 * f) * L, y0 + 0.06 * P)
                arvore(ax, X, Y, u)
    elif amb == "rodovia":
        for yy, w, cor in ((0, 0.16 * P, "#b9c0c8"),):
            ax.add_patch(Polygon([proj(x0, yy - w / 2), proj(x1, yy - w / 2), proj(x1, yy + w / 2), proj(x0, yy + w / 2)],
                                 fc=cor, ec="#9aa3ad", lw=0.8, zorder=0.5))
        for i in range(int(L / (0.04 * L))):
            xa = x0 + i * 0.04 * L
            ax.plot(*zip(proj(xa, 0), proj(xa + 0.02 * L, 0)), color="white", lw=1.4, zorder=0.6)
        for i in range(12):
            f, _ = r2(i + 90)
            for yy in (0.3 * P, -0.3 * P):
                X, Y = proj(x0 + (0.03 + 0.94 * f) * L, yy)
                arvore(ax, X, Y, u * 0.8)
    elif amb in ("rural", "ntn"):
        for i in range(6):
            ya = y0 + i * P / 6
            ax.add_patch(Polygon([proj(x0, ya), proj(x1, ya), proj(x1, ya + P / 6), proj(x0, ya + P / 6)],
                                 fc="#dcebcf" if i % 2 else "#e9f2df", lw=0, zorder=0.3))
        for i in range(8):
            f, g = r2(i + 120)
            X, Y = proj(x0 + (0.03 + 0.94 * f) * L, y1 - 0.06 * P)
            arvore(ax, X, Y, u * 0.9)
    elif amb == "fabrica":
        for (xa, ya, w, d) in ((0.08, 0.72, 0.22, 0.12), (0.62, 0.72, 0.28, 0.12), (0.1, 0.08, 0.3, 0.1)):
            caixa_iso(ax, x0 + xa * L, y0 + ya * P, w * L, d * P, 0.9 * u, "#e3d9c6", z=1)
        ax.add_patch(Polygon([proj(x0, y0), proj(x1, y0), proj(x1, y1), proj(x0, y1)], fc="none", ec="#8c7b62", lw=3.0, zorder=1.5))
        ax.text(*proj(x0 + 0.02 * L, y0 + 0.02 * P), "chão de fábrica (InH-OfficeMixed)", fontsize=8, color="#8c7b62", zorder=2)

    # áreas e UEs
    paleta = ["#3d7bd9", "#e58a1f", "#8a5cd6", "#2fa37a", "#d6457a"]
    k0 = 0
    ancoras = {}
    for gi, g in enumerate(grupos):
        tipo_ue, rot = cena["ue"][min(gi, len(cena["ue"]) - 1)]
        cor = paleta[gi % len(paleta)]
        if g["tipo"] == "caixa":
            ax.add_patch(Polygon([proj(g["x"][0], g["y"][0]), proj(g["x"][1], g["y"][0]), proj(g["x"][1], g["y"][1]),
                                  proj(g["x"][0], g["y"][1])], fc=cor, alpha=0.07, ec=cor, lw=0.8, ls="--", zorder=1))
        elif g["tipo"] == "anel":
            c = proj(*g["c"])
            ax.add_patch(Ellipse(c, 2 * g["r"][1], 2 * g["r"][1] * ACHATA, fc=cor, alpha=0.07, ec=cor, lw=0.8, ls="--", zorder=1))
        pts = pontos_grupo(g, k0)
        k0 += g["n"]
        for k, (x, y) in enumerate(sorted(pts, key=lambda p: -p[1])):
            X, Y = proj(x, y)
            if tipo_ue == "fatias":
                cor_k = ["#d62828", "#3d7bd9", "#2fa37a"][(k + gi) % 3]
                dispositivo(ax, X, Y, u, "celular", cor_k)
            elif tipo_ue == "fatias2":
                dispositivo(ax, X, Y, u, "celular", "#d62828" if gi == 0 else "#3d7bd9")
            elif tipo_ue in ("embb", "urllc"):
                dispositivo(ax, X, Y, u * 2.2, "celular", "#3d7bd9" if tipo_ue == "embb" else "#d62828")
                ax.text(X, Y - 0.5 * u, rot, fontsize=9, ha="center", va="top", color=TINTA, zorder=14)
            else:
                dispositivo(ax, X, Y, u, tipo_ue, cor)
        if g.get("vel"):
            cx, cy = g["c"]
            a, b = proj(cx + g["r"][1] * 0.4, cy - 0.12 * P), proj(cx + g["r"][1] * 0.4 + 0.18 * L, cy - 0.12 * P)
            ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=14, color=TINTA, lw=1.6, zorder=9))
        rot_final = rot or g.get("rot", "")
        if tipo_ue not in ("embb", "urllc") and rot_final:
            if g["tipo"] == "caixa":
                X, Y = proj(g["x"][0], g["y"][0])
            elif g["tipo"] == "anel":
                X, Y = proj(g["c"][0] - g["r"][1] * 0.2, g["c"][1] - g["r"][1])
            else:
                X, Y = proj(*g["p"])
            chave = (round(X, 3), round(Y, 3))
            ancoras[chave] = ancoras.get(chave, -1) + 1
            ax.text(X, Y - (0.35 + 0.5 * ancoras[chave]) * u, rot_final, fontsize=8, color=sombra(cor, 0.7), ha="left", va="top", zorder=14)
    if cid == "S2":
        legenda_fatias(ax, proj(x0, y0), u, [("URLLC", "#d62828"), ("eMBB", "#3d7bd9"), ("mMTC", "#2fa37a")])
    if cid == "S3":
        legenda_fatias(ax, proj(x0, y0), u, [("URLLC (UEs 0–9)", "#d62828"), ("eMBB (UEs 10–19)", "#3d7bd9")])

    # gNBs
    topos, bases = {}, {}
    altura_ceu = 0
    for gi, (g, tipo) in enumerate(zip(gnbs, cena["gnb"])):
        X, Y = proj(g[0], g[1])
        bases[gi] = (X, Y)
        h = ALTURA_ICONE[tipo] * u
        if tipo == "sat":
            ax.plot([X, X], [Y, Y + h], color=CINZA_CLARO, lw=0.8, ls=":", zorder=2)
            top = satelite(ax, X, Y + h, u * 1.6)
            r = max(gg["r"][1] for gg in grupos)
            ax.add_patch(Polygon([(X, Y + h - 0.3 * u), (X - r, Y), (X + r, Y)], fc="#9fc5f8", alpha=0.18, ec="#6aa0e0", lw=0.8, zorder=1.5))
            ax.add_patch(Ellipse((X, Y), 2 * r, 2 * r * ACHATA, fc="#9fc5f8", alpha=0.12, ec="#6aa0e0", lw=0.8, zorder=1.4))
            alt = f"{g[2]:.0f} km (fora de escala)"
        elif tipo == "uav":
            ax.plot([X, X], [Y, Y + h], color=CINZA, lw=0.8, ls=":", zorder=2)
            top = drone(ax, X, Y + h, u * 1.4)
            alt = f"{g[2]:g} m"
        elif tipo == "indoor":
            top = teto_indoor(ax, X, Y, u)
            alt = f"{g[2]:g} m (teto)"
        else:
            top = torre(ax, X, Y, h, "macro" if tipo == "macro" else "small")
            alt = f"{g[2]:g} m"
        topos[gi] = top
        altura_ceu = max(altura_ceu, top[1])
        ax.text(top[0], top[1] + 0.35 * u, f"{nome_no(cid, gi)}", fontsize=10.5, weight="bold", ha="center", va="bottom",
                color=TINTA, zorder=15, bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=CINZA_CLARO, lw=0.6))
        ax.text(X + 0.35 * u, Y - 0.2 * u, alt, fontsize=7.5, color="#6b7280", ha="left", va="top", zorder=14)

    # ações sobre a cena: marcador numerado (o mesmo número do cartão no painel do RIC)
    props = dec["props"]
    for i, p in enumerate(props, 1):
        p["n"] = i
    por_gnb = {}
    for p in props:
        por_gnb.setdefault(p["gnb"], []).append(p)
    destinos = {int(p["valor"]) for p in props if p["par"] == "HANDOVER" and int(p["valor"]) < len(gnbs)}
    for gi, lista in por_gnb.items():
        if gi >= len(gnbs):
            continue
        tx, ty = topos[gi]
        nao_ho = [p for p in lista if p["par"] != "HANDOVER"]
        if len(lista) >= 2 or (gi in destinos and nao_ho):
            alerta(ax, tx - 0.9 * u, ty + 0.75 * u, u)
        for j, p in enumerate(nao_ho):
            marcador(ax, tx + (0.95 + 0.72 * j) * u, ty - 0.35 * u, p, u)
            if p["par"] == "CELL_STATE" and p["estado"] == "ok":
                if p["xapp"] == "fault_injector":
                    bx, by = bases[gi]
                    for s in (-1, 1):
                        ax.plot([bx - 0.55 * u, bx + 0.55 * u], [by + 0.8 * u - 0.55 * u * s, by + 0.8 * u + 0.55 * u * s],
                                color=VERMELHO, lw=3.5, zorder=11, solid_capstyle="round")
                    ax.text(bx, by - 0.45 * u, "em falha", color=VERMELHO, fontsize=9, ha="center", va="top", zorder=15)
                else:
                    ax.text(tx - 0.2 * u, ty - 0.2 * u, "☾", fontsize=18, color="#3b4a6b", ha="right", zorder=15)
    for p in props:
        if p["par"] != "HANDOVER":
            continue
        a = bases.get(p["gnb"])
        dest = int(p["valor"])
        cor = COR_XAPP.get(p["xapp"], TINTA)
        ok = p["estado"] == "ok"
        if dest >= len(gnbs):  # célula inexistente: seta para fora do mapa, com "?"
            b = (a[0] + 3.0 * u, a[1] + 3.2 * u)
            ax.text(b[0] + 0.2 * u, b[1], "célula 7 ?", color=VERMELHO, fontsize=9, va="center", zorder=15)
        else:
            b = bases[dest]
        ida = p["gnb"] < dest
        dy = 0.5 * u if ida else -0.35 * u
        rad = -0.3 if ida else -0.3
        seta = FancyArrowPatch((a[0], a[1] + dy), (b[0], b[1] + dy), connectionstyle=f"arc3,rad={rad}",
                               arrowstyle="-|>", mutation_scale=20, lw=3.0 if ok else 1.8,
                               color=(cor if ok else ("#e08a8a" if p["estado"] == "safety" else "#9aa3ad")),
                               ls="-" if ok else (0, (4, 3)), zorder=10)
        ax.add_patch(seta)
        # ponto médio do arco (arc3: controle a rad * distância, perpendicular à corda)
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + dy
        dx_, dy_ = b[0] - a[0], b[1] - a[1]
        mx, my = mx + rad * dy_ / 2, my - rad * dx_ / 2
        marcador(ax, mx, my, p, u)

    if amb == "ntn":
        ax.text(*proj(x0 + 0.01 * L, y0 - 0.08 * P), "Belém (PA), norte à direita: centros dos feixes a ~39 km, sensores num raio de 15 km",
                fontsize=8, color="#55705a", zorder=14)
    ax.set_aspect("equal", adjustable="datalim")
    ax.autoscale_view()
    ax.axis("off")
    return topos, u


def legenda_fatias(ax, xy, u, itens):
    X, Y = xy
    for i, (n, c) in enumerate(itens):
        dispositivo(ax, X + 0.3 * u + i * 3.4 * u, Y - 1.3 * u, u, "celular", c, z=14)
        ax.text(X + 0.55 * u + i * 3.4 * u, Y - 1.1 * u, n, fontsize=8, va="center", color=TINTA, zorder=14)


# ------------------------------------------------------------------ painel do RIC
def desenhar_ric(ax, cid, dec):
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.0, 0.25), 1.0, 0.72, boxstyle="round,pad=0.01,rounding_size=0.02",
                                fc="#f7f9fc", ec="#9aa5b1", lw=1.2))
    ax.text(0.03, 0.935, "Near-RT RIC (O-RAN SC, Release J)", fontsize=11.5, weight="bold", color=TINTA, va="center")
    props = dec["props"]
    n = len(props)
    topo_y, base_y = 0.86, 0.30
    h = min(0.105, (topo_y - base_y) / n - 0.012)
    passo = (topo_y - base_y) / n
    ys = [topo_y - passo * (i + 0.5) for i in range(n)]
    # RDL
    rx0, rx1 = 0.50, 0.63
    rc = (rx0 + rx1) / 2
    ax.add_patch(FancyBboxPatch((rx0, base_y + 0.01), rx1 - rx0, topo_y - base_y - 0.02, boxstyle="round,pad=0.01",
                                fc="#e8f0fb", ec="#1f4fa0", lw=1.4))
    nomes = {"PINGPONG_GUARD": "guarda de\nping-pong", "PASS_THROUGH": "passa direto",
             "sem conflito: passa direto": "sem conflito:\npassa direto"}
    estr = "\n".join(nomes.get(e, e) for e in dec["estrategias"])
    ax.text(rc, (topo_y + base_y) / 2 + 0.05, "RDL-N1", fontsize=11, weight="bold", ha="center", color="#1f4fa0")
    ax.text(rc, (topo_y + base_y) / 2 - 0.01, "no SDL", fontsize=8.5, ha="center", color="#1f4fa0")
    ax.text(rc, (topo_y + base_y) / 2 - 0.06, estr, fontsize=8, ha="center", va="top", color="#1f4fa0")
    # Safety Guard
    sx = 0.465
    ax.add_patch(Polygon([(sx - 0.016, topo_y - 0.02), (sx + 0.016, topo_y - 0.02), (sx + 0.016, base_y + 0.12),
                          (sx, base_y + 0.06), (sx - 0.016, base_y + 0.12)], fc="#fde8e8", ec=VERMELHO, lw=1.0))
    ax.text(sx, (topo_y + base_y) / 2 + 0.03, "Safety Guard", rotation=90, fontsize=7.5, ha="center", va="center", color=VERMELHO)
    grande = n <= 4
    for p, y in zip(props, ys):
        cor = COR_XAPP.get(p["xapp"], TINTA)
        ok = p["estado"] == "ok"
        ax.add_patch(FancyBboxPatch((0.02, y - h / 2), 0.415, h, boxstyle="round,pad=0.004,rounding_size=0.01",
                                    fc="white", ec=cor, lw=1.2))
        borda = VERMELHO if p["estado"] == "safety" else cor
        ax.add_patch(Circle((0.05, y), 0.022 if grande else 0.017, fc=cor if ok else "white", ec=borda, lw=1.6,
                            ls="-" if ok else (0, (2, 1.5)), transform=ax.transData))
        ax.text(0.05, y, str(p["n"]), color="white" if ok else borda, fontsize=9.5 if grande else 8, weight="bold",
                ha="center", va="center")
        ax.text(0.085, y + (0.02 if grande else 0.012), NOME_XAPP.get(p["xapp"], p["xapp"]), fontsize=9.5 if grande else 8,
                weight="bold", color=cor, va="center")
        ax.text(0.085, y - (0.02 if grande else 0.012), f"{nome_no(cid, p['gnb'])}: {texto_acao(cid, p)} · prio {p['prio']}",
                fontsize=8 if grande else 6.9, color=TINTA, va="center")
        rot, cor_e = rotulo_estado(p)
        fim = sx - 0.017 if p["estado"] == "safety" else rx0
        ax.add_patch(FancyArrowPatch((0.435, y), (fim, y), arrowstyle="-|>", mutation_scale=10,
                                     color=VERMELHO if p["estado"] == "safety" else "#6b7280", lw=1.0))
        if p["estado"] != "safety":
            ax.add_patch(FancyArrowPatch((rx1, y), (rx1 + 0.03, y), arrowstyle="-|>", mutation_scale=10, color=cor_e, lw=1.2))
        ax.text(rx1 + 0.035, y, rot, fontsize=8.2 if grande else 7, color=cor_e, va="center", weight="bold", linespacing=1.1)
    # E2
    e2 = FancyBboxPatch((0.12, 0.04), 0.76, 0.13, boxstyle="round,pad=0.01", fc="#fff8e6", ec="#b8860b", lw=1.2)
    ax.add_patch(e2)
    if cid == "S8":
        txt = "E2 real (bancada NORI)\nKPM ↑ Indication · Control E2SM-RC ↓ · ACK ↑"
    else:
        txt = "E2 → RAN simulada (ns-3 + 5G-LENA)\nações aplicadas pelo cronograma da decisão"
    ax.text(0.5, 0.105, txt, ha="center", va="center", fontsize=9, color="#6b4e00")
    ax.add_patch(FancyArrowPatch((0.565, base_y + 0.01), (0.565, 0.17), arrowstyle="-|>", mutation_scale=12, color="#1f4fa0", lw=1.4))
    return (0.12, 0.105)


def figura(cid, topo, dec, out):
    fig = plt.figure(figsize=(16, 9), dpi=130)
    fig.patch.set_facecolor("white")
    fig.text(0.02, 0.955, CENA[cid]["tit"], fontsize=21, weight="bold", color=TINTA, va="center")
    fig.text(0.02, 0.912, CENA[cid]["sub"], fontsize=12.5, color="#4a5563", va="center")
    ax = fig.add_axes([0.01, 0.09, 0.63, 0.80])
    painel = fig.add_axes([0.655, 0.12, 0.335, 0.76])
    ax.patch.set_visible(False)
    topos, u = desenhar_cena(ax, cid, topo, dec)
    e2 = desenhar_ric(painel, cid, dec)
    alvos = {p["gnb"] for p in dec["props"] if p["estado"] == "ok" and p["gnb"] in topos}
    for g in sorted(alvos):
        con = ConnectionPatch(xyA=e2, coordsA=painel.transData, xyB=topos[g], coordsB=ax.transData,
                              color="#b8860b", lw=1.0, ls=(0, (2, 3)), alpha=0.85, zorder=3)
        fig.add_artist(con)
    fig.text(0.02, 0.035,
             "Ilustração para entendimento, fora de escala. Posições e alturas das gNBs, áreas e quantidades de UEs: "
             f"configuração do cenário ({topo['fonte']}). Os UEs aparecem em posições fixas dentro da área configurada.",
             fontsize=8.5, color="#6b7280")
    fig.text(0.02, 0.015,
             f"Propostas: catalog.json. Decisão: motor da RDL-N1 rodado sobre o catálogo ({dec['fonte']}). "
             "Topologia exata e legenda completa: " + (f"{cid.lower()}_topologia_claro.png" if cid in TOPOLOGIA_NATIVA
                                                       else f"{cid.lower()}_topologia_fase2_claro.png") + ".",
             fontsize=8.5, color="#6b7280")
    caminho = out / f"{cid.lower()}_ilustracao.png"
    fig.savefig(caminho, facecolor="white")
    plt.close(fig)
    return caminho


def grade(caminhos, titulo, nome, out):
    imgs = [plt.imread(c) for c in caminhos]
    cols = 3
    linhas = math.ceil(len(imgs) / cols)
    fig, axs = plt.subplots(linhas, cols, figsize=(cols * 8, linhas * 4.5 + 0.8), dpi=100)
    for a in axs.flat:
        a.axis("off")
    for a, im in zip(axs.flat, imgs):
        a.imshow(im)
    fig.suptitle(titulo, fontsize=20, weight="bold", color=TINTA)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    caminho = out / nome
    fig.savefig(caminho, facecolor="white")
    plt.close(fig)
    return caminho


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT_PADRAO))
    ap.add_argument("--so", nargs="*", help="gera só estes cenários")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cat = json.loads(CATALOGO.read_text(encoding="utf-8"))
    dec = decisoes(cat)
    ids = [f"S{i}" for i in range(16)] + ["G1", "G2"]
    feitos = {}
    for cid in ids:
        if args.so and cid not in args.so:
            continue
        topo = TOPOLOGIA_NATIVA[cid] if cid in TOPOLOGIA_NATIVA else topologia_catalogo(cid, cat["scenarios"][cid])
        feitos[cid] = figura(cid, topo, dec[cid], out)
        print(cid, [(p["xapp"], p["gnb"], p["par"], p["valor"], p["estado"]) for p in dec[cid]["props"]], dec[cid]["estrategias"])
    if not args.so:
        g1 = grade([feitos[c] for c in ids[:9]], "Cenários S0–S8 (campanha avaliada): ilustrações", "ilustracoes_s0_s8.png", out)
        g2 = grade([feitos[c] for c in ids[9:]], "Fase 2 (CA-RDL / RDL-N2): S9–S15, G1 e G2, ilustrações",
                   "ilustracoes_fase2.png", out)
        manifesto = {"gerador": "scripts/ilustracoes_cenarios.py", "catalogo_sha256":
                     hashlib.sha256(CATALOGO.read_bytes()).hexdigest(),
                     "decisoes": {c: {"fonte": dec[c]["fonte"], "estrategias": dec[c]["estrategias"],
                                      "propostas": dec[c]["props"]} for c in ids},
                     "arquivos": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                  for p in list(feitos.values()) + [g1, g2]}}
        (out / "manifesto_ilustracoes.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
