#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Topologia e ficha de S0 a S8 como rodam no RIC real: a rede vem do JSON que o NORI lê; os pedidos, da campanha 1.

    python scripts/figuras_cenarios_ric_real.py [--out docs/figures/02_cenarios_e_topologias] [--md <arquivo>]

Nada é sorteado: os UEs aparecem como a região onde o simulador os põe. Fontes: ``simulations/nori/cenarios/S*.json`` e
``reports/avaliacao/rdl_n1_pr17_tempo_*.json.gz``. S9 a S15, G1 e G2 seguem em ``figuras_topologia_cenarios.py``.
"""
import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import patheffects  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, Patch, Rectangle  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
CENARIOS = tuple(f"S{i}" for i in range(9))
CELULA = ("#00A087", "#F08C00", "#A0307F", "#3A3A3A")
FATIA = {1: ("eMBB", "#1F5FBF"), 2: ("URLLC", "#D1361F"), 3: ("mMTC", "#7A7A7A")}
CINZA, TINTA = "#5B6170", "#1F2430"
CANAL = {None: "sem perda de propagação", "UMi": "canal UMi", "UMa": "canal UMa"}  # sem o campo "canal", o 5G-LENA não atenua o sinal (achado 123)
TEMA = {"S0": "sem conflito", "S1": "cota e potência numa célula", "S2": "cota e handover", "S3": "energia contra URLLC", "S4": "macro cheia e célula pequena",
        "S5": "handover e margem do A3", "S6": "muitos conflitos", "S7": "xApp maliciosa", "S8": "disputa de cota na célula saturada"}
# xApps em execução em cada cenário da campanha 1 (registros ric/xapp-*_events das execuções). O S4 não fez parte dela.
XAPPS = {"S0": ("EnergySaver", "qSlice"), "S1": ("EnergySaver", "qSlice", "UE Scheduler"), "S2": ("qSlice", "Traffic Steering"), "S3": ("EnergySaver", "qSlice"),
         "S5": ("Load Balancer", "MRO", "Traffic Steering"), "S6": ("Beamformer", "CCO", "EnergySaver", "ISAC Radar", "Load Balancer", "qSlice"), "S7": ("qSlice", "maliciosa"),
         "S8": ("eMBB", "ISAC Radar", "qSlice", "RANSlicer")}
ID = {"beamformer": "Beamformer", "cco": "CCO", "isac_radar": "ISAC Radar", "energysaver_greenran": "EnergySaver", "qslice": "qSlice", "load_balancer": "Load Balancer",
      "ranslicer_greenran": "RANSlicer", "embb_throughput": "eMBB", "traffic_steering": "Traffic Steering", "rogue_xapp": "maliciosa", "mro": "MRO", "ue_scheduler": "UE Scheduler"}
PARAM = {"TX_POWER": "potência", "PRB_QUOTA": "cota de PRB", "HANDOVER": "handover", "A3_OFFSET": "margem do A3", "SCHEDULER_WEIGHT": "peso do escalonador"}


def n(x, casas=1):
    s = f"{x:,.{casas}f}".replace(",", "@").replace(".", ",").replace("@", ".")
    return s.rstrip("0").rstrip(",") if "," in s else s


def mbps(t):
    return sum(8 * x["bytes"] / x["intervaloUs"] for x in t)


def perfis(cfg):
    """[(sst, UEs, Mb/s por UE, texto do tráfego)] na ordem do arquivo."""
    r = []
    for g in cfg["ues"]:
        ps = g["perfis"]
        for i, p in enumerate(ps):
            q = p.get("quantidade") or len(range(i, g["quantidade"], len(ps)))
            t = p["trafego"][0]
            iv = t["intervaloUs"]
            quando = f", de {n(t['inicio'])} a {n(t['fim'])} s" if t.get("inicio", 0) >= 5 else ""
            r.append((p["sst"], q, mbps(p["trafego"]), f"{t['bytes']} B a cada {n(iv / 1000) + ' ms' if iv >= 1000 else n(iv) + ' µs'}{quando}"))
    return r


def pedidos():
    """Média por execução dos pedidos de cada xApp, por parâmetro, com a prioridade estática e com a RDL."""
    f = sorted((RAIZ / "reports/avaliacao").glob("rdl_n1_pr17_tempo_*.json.gz"))[-1]
    c = {}
    for e in json.loads(gzip.decompress(f.read_bytes())):
        if e["braco"] in ("B2", "B3"):
            for p in e["propostas"]:
                c.setdefault(e["cenario"], Counter())[ID[p[4]], p[2], e["braco"]] += 1
    return c


def mapa(ax, cid, cfg, nomes=True):
    gs = [g["posicao"] for g in cfg["gnbs"]]
    xs, ys = [g[0] for g in gs], [g[1] for g in gs]
    for g in cfg["ues"]:
        p = g["posicao"]
        if p["tipo"] == "lista":
            for (x, y, _), pf in zip(p["pontos"], g["perfis"]):
                nome, cor = FATIA[pf["sst"]]
                ax.plot(x, y, "o", color=cor, ms=9, mec="white", zorder=4)
                ax.annotate(f"UE {nome}", (x, y), xytext=(0, 9), textcoords="offset points", ha="center", fontsize=8.5, color=cor)
                xs.append(x); ys.append(y)
            continue
        bases = gs if p.get("relativaAoGnb") else [(0, 0, 0)]
        for i, b in enumerate(bases):
            cor = CELULA[i] if len(bases) > 1 else "#1F5FBF"
            if p["tipo"] == "caixa":
                x0, x1, y0, y1 = p["x"][0] + b[0], p["x"][1] + b[0], p["y"][0] + b[1], p["y"][1] + b[1]
                ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=cor, ec=cor, alpha=.13, lw=0, zorder=1))
                ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec=cor, lw=1, ls="--", zorder=2))
                xs += [x0, x1]; ys += [y0, y1]
            else:
                c, (r0, r1) = p.get("centro", (0, 0)), p["raio"]
                ax.add_patch(Circle(c, r1, fc=cor, alpha=.13, lw=0, zorder=1)); ax.add_patch(Circle(c, r1, fill=False, ec=cor, lw=1, ls="--", zorder=2))
                ax.add_patch(Circle(c, r0, fc="white", ec=cor, lw=.8, ls="--", zorder=2))
                xs += [c[0] - r1, c[0] + r1]; ys += [c[1] - r1, c[1] + r1]
        m = g.get("mobilidade")
        if m:
            y = max(ys) + 9
            ax.add_patch(FancyArrowPatch((m["x"][0], y), (m["x"][1], y), arrowstyle="<|-|>", mutation_scale=11, color="#7B3FA0", lw=1.6, zorder=3))
            ax.text(sum(m["x"]) / 2, y + 3, f"{n(100 * m['fracao'], 0)} % dos UEs andam a {n(m['velocidade'])} m/s", ha="center", va="bottom", fontsize=8, color="#7B3FA0")
            ys.append(y + 14)
    for i, (x, y, z) in enumerate(gs):
        ax.plot(x, y, "^", color=CELULA[i], ms=13, mec="white", mew=1.2, zorder=5)
        cima = len(gs) > 2 and y > 0
        ax.annotate(f"célula {i + 1}" + (f"\n{n(z)} m de altura" if nomes else ""), (x, y), xytext=(0, 9 if cima else -10), textcoords="offset points", ha="center", va="bottom" if cima else "top",
                    fontsize=8.5, color=CELULA[i], fontweight="bold", linespacing=1.1, zorder=6, path_effects=[patheffects.withStroke(linewidth=2.5, foreground="white")])
    dx, dy = max(xs) - min(xs), max(ys) - min(ys)
    f = .16 * max(dx, dy, 1)
    ax.set_xlim(min(xs) - f, max(xs) + f)
    ax.set_ylim(min(ys) - 1.35 * f, max(ys) + f)
    if cid == "S8":
        ax.set_ylim(-16, 16)
    ax.set_aspect("equal", adjustable="box")
    ax.grid(color="#EAEAEA", lw=.6); ax.set_axisbelow(True); ax.tick_params(labelsize=8, colors=CINZA)
    ax.set_xlabel("metros", fontsize=8.5, color=CINZA)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def ficha(cid, cfg, ped):
    r = cfg["radio"]
    rede = [f"{len(cfg['gnbs'])} {'célula' if len(cfg['gnbs']) == 1 else 'células'}, {sum(g['quantidade'] for g in cfg['ues'])} UEs, {CANAL[r.get('canal')]}",
            f"{n(r['frequenciaHz'] / 1e9)} GHz, {n(r['larguraHz'] / 1e6)} MHz; SRS {'desligado' if r.get('srs') is False else 'ligado'}",
            f"{n(cfg['simTime'])} s de simulação, janela de {n(cfg['janelaDecisao'])} s"]
    if r.get("canal") and "UpdatePeriod" in json.dumps(cfg.get("atributos", {})):
        rede.append("canal sorteado de novo a cada 100 ms")
    if cfg.get("handover"):
        rede.append("handover automático (A3), com margem ajustável")
    if cfg.get("fatiamento"):
        rede.append("PRB dividido entre as fatias, com teto por fatia")
    carga = [(FATIA[s][1], f"{FATIA[s][0]}: {q} UE{'s' if q > 1 else ''}, {t}; {n(q * m, 2 if q * m < 1 else 1)} Mb/s no total") for s, q, m, t in perfis(cfg)]
    p, xs = ped.get(cid, Counter()), []
    for x in XAPPS.get(cid, ()):
        pares = [f"{PARAM[k]} ({n(p[x, k, 'B2'] / 5)} e {n(p[x, k, 'B3'] / 5)})" for k in PARAM if p[x, k, "B2"] + p[x, k, "B3"]]
        xs.append((x, "; ".join(pares) or "nenhum pedido"))
    return rede, carga, xs


def individual(cid, cfg, ped, out):
    fig = plt.figure(figsize=(10.4, 4.5), layout="constrained")
    a, b = fig.subplots(1, 2, width_ratios=(1, 1.02))
    mapa(a, cid, cfg)
    b.axis("off"); b.set_xlim(0, 1); b.set_ylim(0, 1)
    y = .98

    def tit(t):
        nonlocal y
        b.text(0, y, t, fontsize=10.5, fontweight="bold", color=TINTA, va="top"); y -= .072

    rede, carga, xs = ficha(cid, cfg, ped)
    tit("Rede")
    for t in rede:
        b.text(.02, y, t, fontsize=9.5, color=TINTA, va="top"); y -= .058
    y -= .025
    tit("Tráfego até os UEs")
    for cor, t in carga:
        b.plot(.028, y - .02, "o", color=cor, ms=6); b.text(.06, y, t, fontsize=9, color=TINTA, va="top"); y -= .058
    y -= .025
    tit("xApps e pedidos por execução (prioridade estática e RDL)" if xs else "xApps")
    for x, t in xs:
        b.text(.02, y, x, fontsize=9.5, color=TINTA, va="top", fontweight="bold"); b.text(.34, y, t, fontsize=9.5, color=CINZA if t.startswith("nenhum") else TINTA, va="top"); y -= .058
    if not xs:
        b.text(.02, y, "fora da campanha 1: antes dela, as xApps não disputaram nada", fontsize=9.5, color=CINZA, va="top")
    fig.suptitle(f"{cid}: {TEMA[cid]}", x=.01, ha="left", fontsize=13, fontweight="bold", color=TINTA)
    fig.savefig(out / f"{cid.lower()}_topologia_claro.png", dpi=150, facecolor="white", metadata={"Software": None}); plt.close(fig)


def grade(cfgs, ped, out):
    fig, axs = plt.subplots(3, 3, figsize=(13, 12.6), layout="constrained")
    for ax, cid in zip(axs.flat, CENARIOS):
        mapa(ax, cid, cfgs[cid], nomes=False)
        rede, carga, xs = ficha(cid, cfgs[cid], ped)
        ax.set_title(f"{cid}: {TEMA[cid]}", loc="left", fontsize=11, fontweight="bold", color=TINTA)
        quem = [x for x, t in xs if not t.startswith("nenhum")]
        fatias = "; ".join(f"{t.split(':')[0]} {t.rsplit('; ', 1)[1].replace(' no total', '')}" for _, t in carga)
        linha = ("pedem: " + ", ".join(quem)) if quem else "nenhuma xApp pede" if xs else "fora da campanha 1"
        ax.set_xlabel(f"{rede[0]}\n{fatias if len(fatias) < 62 else fatias.replace(' Mb/s;', ';')}\n{linha if len(linha) < 58 else linha.replace(', EnergySaver', ',' + chr(10) + 'EnergySaver')}", fontsize=9, color=TINTA, loc="left", linespacing=1.35)
    fig.legend(handles=[Line2D([], [], marker="^", color=CELULA[i], lw=0, ms=10, label=f"célula {i + 1}") for i in range(4)] + [Patch(fc="#1F5FBF", alpha=.2, label="onde os UEs ficam"),
               Patch(fc=CELULA[0], alpha=.2, label="UEs postos em relação à célula 1"), Patch(fc=CELULA[1], alpha=.2, label="UEs postos em relação à célula 2"), Line2D([], [], color="#7B3FA0", lw=1.6, label="UEs em movimento")],
               ncol=4, loc="outside upper left", frameon=False, fontsize=9.5)
    fig.savefig(out / "topologias_s0_s8_claro.png", dpi=130, facecolor="white", metadata={"Software": None}); plt.close(fig)


def tabela(cfgs, ped):
    linhas = ["| Cenário | Células | Canal | UEs e tráfego | Oferta | Duração e janela | xApps que pedem algo |", "| :-- | :-- | :-- | :-- | :-- | :-- | :-- |"]
    for cid in CENARIOS:
        c = cfgs[cid]
        g = [x["posicao"] for x in c["gnbs"]]
        cel = "1" if len(g) == 1 else f"{len(g)}, a {n(max(abs(g[1][0] - g[0][0]), abs(g[1][1] - g[0][1])))} m"
        pf = perfis(c)
        xs = ficha(cid, c, ped)[2]
        quem = ", ".join(x for x, t in xs if not t.startswith("nenhum")) or ("nenhuma" if xs else "fora da campanha 1")
        linhas.append(f"| [{cid}](figures/02_cenarios_e_topologias/{cid.lower()}_topologia_claro.png): {TEMA[cid]} | {cel} | {CANAL[c['radio'].get('canal')].replace('canal ', '')} | {'<br>'.join(f'{q} {FATIA[s][0]}, {t}' for s, q, _, t in pf)} | "
                      f"{'<br>'.join(n(q * m, 2 if q * m < 1 else 1) + ' Mb/s' for _, q, m, _ in pf)} | {n(c['simTime'])} s, {n(c['janelaDecisao'])} s | {quem} |")
    return "\n".join(linhas) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=RAIZ / "docs/figures/02_cenarios_e_topologias")
    ap.add_argument("--md", type=Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["DejaVu Sans"]})
    cfgs = {c: json.loads((RAIZ / f"simulations/nori/cenarios/{c}.json").read_text(encoding="utf-8")) for c in CENARIOS}
    ped = pedidos()
    assert all(ID.keys() and {x for x, *_ in ped.get(c, {})} <= set(XAPPS.get(c, ())) for c in CENARIOS), "xApp que pediu e não está na lista do cenário"
    for c in CENARIOS:
        individual(c, cfgs[c], ped, a.out)
    grade(cfgs, ped, a.out)
    arqs = [f"{c.lower()}_topologia_claro.png" for c in CENARIOS] + ["topologias_s0_s8_claro.png"]
    (a.out / "manifesto_s0_s8.json").write_text(json.dumps({
        "gerador": "scripts/figuras_cenarios_ric_real.py", "fontes": ["simulations/nori/cenarios/S0.json a S8.json", "reports/avaliacao/rdl_n1_pr17_tempo_*.json.gz"],
        "natureza": "configuração lida pelo NORI e contagem de pedidos da campanha 1 (pré-registro 17)",
        "files_sha256": {x: hashlib.sha256((a.out / x).read_bytes()).hexdigest() for x in arqs}}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    if a.md:
        a.md.write_text(tabela(cfgs, ped), encoding="utf-8", newline="\n")
    print(tabela(cfgs, ped))


if __name__ == "__main__":
    main()
