#!/usr/bin/env python3
"""Gráficos da campanha S0–S8 com SDL (v5), a partir de dados/execucoes.json e da série por fatia do NORI.

Uso: python graficos_campanha.py --repo ~/XApp-RDL-F1 --dados dados --out figuras
Paleta: slots validados do guia de visualização (azul, laranja, aqua, amarelo), sempre na mesma ordem;
um eixo por gráfico; rótulos diretos; grade recessiva; texto em tinta neutra (nunca na cor da série).
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

AZUL, LARANJA, AQUA, AMARELO = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
TINTA, TINTA2, GRADE, SUPERFICIE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
CENARIOS = ["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"]

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRADE, "axes.labelcolor": TINTA2,
    "xtick.color": TINTA2, "ytick.color": TINTA2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRADE, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "figure.facecolor": SUPERFICIE, "axes.facecolor": SUPERFICIE, "savefig.facecolor": SUPERFICIE,
    "legend.frameon": False, "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlecolor": TINTA,
})


def salvar(fig, out: Path, nome: str) -> None:
    fig.tight_layout()
    fig.savefig(out / f"{nome}.pdf")
    fig.savefig(out / f"{nome}.png", dpi=160)
    plt.close(fig)


def fmt(v: float, casas: int = 1) -> str:
    return f"{v:.{casas}f}".replace(".", ",")


def tvs_perfis(out: Path) -> None:
    """Notas do TVS no S8 por perfil de política (valores calculados com o código da RDL da bancada)."""
    perfis = [("Padrão (sem A1)", 0.7075, 0.7200), ("A1 diurna (ativa)", 0.8358, 0.8467),
              ("A1 diurna + reforço URLLC", 0.8458, 0.8467), ("A1 'SLA em risco'", 0.9633, 0.9592),
              ("A1 noturna", 0.9150, 0.8225)]
    fig, ax = plt.subplots(figsize=(5.6, 3.0))
    for i, (nome, xs, em) in enumerate(perfis):
        y = len(perfis) - 1 - i
        ax.plot([xs, em], [y, y], color=GRADE, lw=2, zorder=1)
        ax.scatter([xs], [y], s=55, color=AZUL, zorder=3, edgecolor=SUPERFICIE, linewidth=2)
        ax.scatter([em], [y], s=55, color=LARANJA, zorder=3, edgecolor=SUPERFICIE, linewidth=2)
        venc = "xSlice vence" if xs > em else "eMBB vence"
        ax.text(max(xs, em) + 0.008, y, f"{venc} ({fmt(abs(xs - em), 4)})", va="center", fontsize=8, color=TINTA)
    ax.set_yticks(range(len(perfis)), [p[0] for p in reversed(perfis)])
    ax.set_xlim(0.69, 1.1)
    ax.set_xlabel("nota TVS (maior vence)")
    ax.grid(axis="y", visible=False)
    ax.scatter([], [], color=AZUL, label="xSlice: teto eMBB 25 % (protege URLLC)")
    ax.scatter([], [], color=LARANJA, label="eMBB: teto 80 %")
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.0), ncol=2, fontsize=8, handletextpad=0.3)
    salvar(fig, out, "tvs_perfis")


def cadeia_por_cenario(rows, out: Path) -> None:
    grupos = [("catalog", c) for c in CENARIOS] + [("xapps", "S8")]
    rot = [c if m == "catalog" else "S8\nmalha\nfechada" for m, c in grupos]
    tot, comp = [], []
    for m, c in grupos:
        rs = [r for r in rows if r["mode"] == m and r["scenario"] == c]
        tot.append(len(rs)); comp.append(sum(1 for r in rs if r["chain_complete"]))
    fig, ax = plt.subplots(figsize=(6.4, 2.8))
    x = range(len(grupos))
    ax.bar(x, tot, color=GRADE, width=0.62, label="execuções")
    ax.bar(x, comp, color=AZUL, width=0.62, label="cadeia E2 completa no PCAP")
    for i, (t, c) in enumerate(zip(tot, comp)):
        ax.text(i, t + 0.15, f"{c}/{t}", ha="center", fontsize=8, color=TINTA)
    ax.set_xticks(list(x), rot, fontsize=8)
    ax.set_ylabel("execuções")
    ax.set_ylim(0, max(tot + [1]) * 1.25)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", ncol=2, fontsize=8)
    salvar(fig, out, "cadeia_e2")


def funil(rows, out: Path) -> None:
    grupos = [("catalog", c) for c in CENARIOS] + [("xapps", "S8")]
    rot = [c if m == "catalog" else "S8 MF" for m, c in grupos]
    series = {"propostas": [], "conflitos": [], "Controls": [], "ACKs": []}
    for m, c in grupos:
        rs = [r for r in rows if r["mode"] == m and r["scenario"] == c] or [None]
        n = len([r for r in rs if r])
        def media(f):
            return sum(f(r) for r in rs if r) / n if n else 0
        series["propostas"].append(media(lambda r: sum(r["proposals_by_xapp"].values())))
        series["conflitos"].append(media(lambda r: sum(len([x for x in d["conflicts"] if x]) for d in r["decisions"])))
        series["Controls"].append(media(lambda r: r["controls"]))
        series["ACKs"].append(media(lambda r: r["outcomes"].get("ACK", 0)))
    fig, ax = plt.subplots(figsize=(6.6, 2.9))
    cores = [AZUL, LARANJA, AQUA, AMARELO]
    w = 0.2
    for k, (nome, vals) in enumerate(series.items()):
        xs = [i + (k - 1.5) * w for i in range(len(grupos))]
        ax.bar(xs, vals, width=w - 0.02, color=cores[k], label=nome)
    ax.set_xticks(range(len(grupos)), rot, fontsize=8)
    ax.set_ylabel("média por execução")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", ncol=4, fontsize=8)
    salvar(fig, out, "funil_decisao")


def ack_latencia(rows, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(5.2, 2.6))
    for modo, cor, nome in (("catalog", AZUL, "S0–S8, catálogo"), ("xapps", LARANJA, "S8, malha fechada")):
        lat = sorted(x for r in rows if r["mode"] == modo for x in r["ack_latency_ms"])
        if not lat:
            continue
        y = [(i + 1) / len(lat) for i in range(len(lat))]
        ax.step(lat, y, where="post", color=cor, lw=2)
        med = statistics.median(lat)
        ypos = 0.32 if modo == "catalog" else 0.18
        ax.plot([0.30, 0.34], [ypos, ypos], transform=ax.transAxes, color=cor, lw=2)
        ax.text(0.35, ypos, f"{nome}: n={len(lat)}, mediana {fmt(med, 2)} ms", transform=ax.transAxes, fontsize=8, color=TINTA, va="center")
    ax.set_xlabel("Control → ACK (ms)")
    ax.set_ylabel("fração dos Controls")
    ax.set_ylim(0, 1.12)
    salvar(fig, out, "ack_latencia")


def _serie(repo: Path, run_id: str):
    """Vazão (Mb/s) por fatia em passos de 1 s simulado, a partir dos contadores acumulados do NORI."""
    f = repo / "experiments" / "runs" / run_id / "raw" / "slice_series.csv"
    acc = defaultdict(lambda: defaultdict(float))
    wall = {}
    with f.open() as h:
        for row in csv.DictReader(h):
            t = float(row["sim_time_s"]); acc[int(row["sst"])][t] += float(row["rx_bytes"]); wall[t] = float(row["wall_epoch_s"])
    out = {}
    for sst, pts in acc.items():
        ts = sorted(pts)
        xs, ys = [], []
        for a, b in zip(ts, ts[2:]):
            xs.append(b); ys.append((pts[b] - pts[a]) * 8 / (b - a) / 1e6)
        out[sst] = (xs, ys)
    return out, sorted(wall.items())


def _wall_to_sim(pares, w):
    for (t0, w0), (t1, w1) in zip(pares, pares[1:]):
        if w0 <= w <= w1:
            return t0 + (t1 - t0) * (w - w0) / max(w1 - w0, 1e-9)
    return None


def sequencia_malha_fechada(repo: Path, rows, out: Path) -> None:
    rs = [r for r in rows if r["mode"] == "xapps" and r["scenario"] == "S8" and "_xapps_" in r["run_id"]]
    if not rs:
        return
    r = rs[0]
    serie, pares = _serie(repo, r["run_id"])
    ev = [json.loads(l) for l in (repo / "experiments" / "xapp_logs" / r["run_id"] / "kpm_probe_events.jsonl").read_text().splitlines() if l.strip()]
    ctrls = []
    for e in ev:
        if e.get("event") == "control_request":
            w = datetime.fromisoformat(e["t_utc"].replace("Z", "+00:00")).timestamp()
            t = _wall_to_sim(pares, w)
            q = {qq["sst"]: qq["max_prb_ratio"] for qq in e.get("quotas") or []}
            if t is not None:
                ctrls.append((t, q.get(1), q.get(2)))
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(6.6, 3.6), sharex=True, gridspec_kw={"height_ratios": [1, 1.4]})
    if ctrls:
        ts = [c[0] for c in ctrls] + [40]
        a1.step(ts, [c[1] for c in ctrls] + [ctrls[-1][1]], where="post", color=AZUL, lw=2)
        a1.step(ts, [c[2] for c in ctrls] + [ctrls[-1][2]], where="post", color=LARANJA, lw=2)
        a1.text(40, ctrls[-1][1], " eMBB", color=TINTA, fontsize=8, va="center")
        a1.text(40, ctrls[-1][2], " URLLC", color=TINTA, fontsize=8, va="center")
        a1.scatter([c[0] for c in ctrls], [0] * len(ctrls), marker="|", s=40, color=TINTA2)
    a1.set_ylabel("teto de PRB (%)")
    a1.set_ylim(-5, 105)
    for sst, cor, nome in ((1, AZUL, "eMBB"), (2, LARANJA, "URLLC")):
        if sst in serie:
            a2.plot(*serie[sst], color=cor, lw=2, label=nome)
    if 2 in serie and ctrls:
        xs, ys = serie[2]
        depois = [(x, y) for x, y in zip(xs, ys) if x > ctrls[0][0] + 0.5 and x < ctrls[0][0] + 5]
        if depois:
            xm, ym = min(depois, key=lambda p: p[1])
            a2.annotate(f"URLLC cai a {fmt(ym, 0)} Mb/s com o teto de {ctrls[0][2]} %\ne volta com o Control seguinte",
                        xy=(xm, ym), xytext=(xm + 4, ym + 10), fontsize=8, color=TINTA,
                        arrowprops={"arrowstyle": "-", "color": TINTA2, "lw": 0.8})
    a2.set_ylabel("vazão (Mb/s)")
    a2.set_xlabel("tempo simulado (s)")
    a2.legend(loc="lower right", ncol=2, fontsize=8)
    a1.set_title(f"{r['run_id']}: {r['controls']} Controls (traços no eixo), {r['outcomes'].get('ACK', 0)} ACKs", loc="left", fontsize=9)
    salvar(fig, out, "malha_fechada_sequencia")


def vazao_antes_depois(rows, out: Path) -> None:
    grupos = [("catalog", c) for c in CENARIOS] + [("xapps", "S8")]
    rot, linhas = [], []
    for m, c in grupos:
        rs = [r for r in rows if r["mode"] == m and r["scenario"] == c and (r["effect_v6"] or {}).get("slices")]
        if not rs:
            continue
        for sst, nome in (("1", "eMBB"), ("2", "URLLC")):
            b = [r["effect_v6"]["slices"][sst]["before"] for r in rs if sst in r["effect_v6"]["slices"] and r["effect_v6"]["slices"][sst]["before"] is not None]
            a = [r["effect_v6"]["slices"][sst]["after"] for r in rs if sst in r["effect_v6"]["slices"] and r["effect_v6"]["slices"][sst]["after"] is not None]
            if b and a:
                linhas.append((f"{c}{' MF' if m == 'xapps' else ''} {nome}", statistics.mean(b), statistics.mean(a), len(b)))
    if not linhas:
        return
    fig, ax = plt.subplots(figsize=(6.0, 0.28 * len(linhas) + 0.9))
    for i, (nome, b, a, n) in enumerate(reversed(linhas)):
        ax.plot([b, a], [i, i], color=GRADE, lw=2, zorder=1)
        ax.scatter([b], [i], s=40, color=TINTA2, zorder=3, edgecolor=SUPERFICIE, linewidth=1.5)
        ax.scatter([a], [i], s=40, color=AZUL, zorder=3, edgecolor=SUPERFICIE, linewidth=1.5)
        ax.text(max(a, b) + 3, i, f"{fmt(b)} → {fmt(a)} (n={n})", va="center", fontsize=7, color=TINTA)
    ax.set_yticks(range(len(linhas)), [l[0] for l in reversed(linhas)], fontsize=8)
    ax.set_xlim(0, 185)
    ax.set_xlabel("vazão média da fatia (Mb/s)")
    ax.grid(axis="y", visible=False)
    ax.scatter([], [], color=TINTA2, label="antes do Control")
    ax.scatter([], [], color=AZUL, label="depois do Control")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, fontsize=8)
    salvar(fig, out, "vazao_antes_depois")


def teto_vs_vazao(rows, out: Path) -> None:
    """Cada Control da campanha: teto de PRB da fatia × vazão da fatia enquanto a cota vigorou (≥ 1,5 s)."""
    pts = {"1": [], "2": []}
    for r in rows:
        for c in r.get("effect_per_control") or []:
            if c["hold_s"] < 1.5:
                continue
            for sst in ("1", "2"):
                v = (c["slices"].get(sst) or {}).get("during")
                cap = c["quotas"].get(sst) if isinstance(c["quotas"], dict) else None
                if v is not None and cap is not None:
                    pts[sst].append((float(cap), v))
    if not any(pts.values()):
        return
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    for sst, cor, nome in (("1", AZUL, "eMBB"), ("2", LARANJA, "URLLC")):
        if pts[sst]:
            ax.scatter([p[0] for p in pts[sst]], [p[1] for p in pts[sst]], s=26, color=cor, alpha=0.8,
                       edgecolor=SUPERFICIE, linewidth=1, label=f"{nome} (n={len(pts[sst])})")
    ax.plot([0, 100], [151.5, 151.5], color=TINTA2, lw=0.8, ls="--")
    ax.text(101, 151.5, " tráfego oferecido", fontsize=7, color=TINTA2, va="center")
    ax.set_xlim(0, 118)
    ax.set_ylim(0, 175)
    ax.set_xlabel("teto de PRB da fatia no Control (%)")
    ax.set_ylabel("vazão enquanto vigorou (Mb/s)")
    ax.legend(loc="lower right", fontsize=8)
    salvar(fig, out, "teto_vs_vazao")


def atraso_tempo_real(rows, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(5.6, 2.5))
    grupos = [("catalog", c) for c in CENARIOS] + [("xapps", "S8")]
    for i, (m, c) in enumerate(grupos):
        v = [(r["effect_v6"] or {}).get("realtime_lag_end_s") for r in rows if r["mode"] == m and r["scenario"] == c]
        v = [x for x in v if isinstance(x, (int, float))]
        ax.scatter([i] * len(v), v, s=22, color=AZUL if m == "catalog" else LARANJA, alpha=0.85, edgecolor=SUPERFICIE, linewidth=1)
    ax.set_xticks(range(len(grupos)), [c if m == "catalog" else "S8 MF" for m, c in grupos], fontsize=8)
    ax.set_ylabel("atraso ao fim (s)")
    ax.set_title("40 s simulados: quanto a simulação ficou atrás do relógio", loc="left", fontsize=9)
    ax.grid(axis="x", visible=False)
    salvar(fig, out, "atraso_tempo_real")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--dados", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    rows = json.loads((a.dados / "execucoes.json").read_text(encoding="utf-8"))
    tvs_perfis(a.out)
    cadeia_por_cenario(rows, a.out)
    funil(rows, a.out)
    ack_latencia(rows, a.out)
    sequencia_malha_fechada(a.repo, rows, a.out)
    vazao_antes_depois(rows, a.out)
    teto_vs_vazao(rows, a.out)
    atraso_tempo_real(rows, a.out)
    print("figuras em", a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
