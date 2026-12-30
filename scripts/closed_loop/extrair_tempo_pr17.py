#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Séries no tempo das 160 execuções da campanha 1 (pré-registro 17), para os gráficos por cenário. Roda no WSL e só lê.

Uso: extrair_tempo_pr17.py <árvore da campanha> <resultado registrado .json> <pasta de saída> <cenário> [...]
Vazão medida no UE (raw/rdl_kpi_por_ue.csv), nunca a do KPM (achado 122). A satisfação refeita aqui tem de ser a registrada.
"""
import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from scripts.closed_loop.comparar_n1_bracos import FATIAS, INTERVALO_S, aplicados, servico  # noqa: E402
from src.closed_loop.ric_xapps import profile_mbps, ue_profiles  # noqa: E402

PASSO = 0.5


def ts(e):
    return datetime.fromisoformat(e["t_utc"].replace("Z", "+00:00")).timestamp() * 1000


def mede(run, cen):
    cfg = json.load(open(run / "raw/cenario_resolvido.json", encoding="utf-8"))
    ev = [json.loads(x) for x in gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8")]
    linhas = list(csv.DictReader(open(run / "raw/rdl_kpi_por_ue.csv", encoding="utf-8")))
    perfis = ue_profiles(cfg)
    fim = float(cfg["simTime"])
    sv = servico(linhas, perfis, *INTERVALO_S.get(cen, (2.0, fim)))
    imsis = sorted({int(r["imsi"]) for r in linhas})
    fatia = {i: FATIAS[int(p.get("sst", 1))] for i, p in zip(imsis, perfis)}
    oferta = Counter()
    for i, p in zip(imsis, perfis):
        oferta[fatia[i]] += profile_mbps(p)
    # vazão por fatia e por célula: soma dos UEs em cada amostra de 0,1 s, média em cada meio segundo
    amostras = defaultdict(set); soma_f, soma_c, ues = Counter(), Counter(), defaultdict(Counter)
    atr = defaultdict(lambda: [0.0, 0])
    trilha = defaultdict(list)
    for r in linhas:
        t, i, c, v = float(r["t_end_s"]), int(r["imsi"]), int(r["cell_id"]), float(r["throughput_mbps"])
        b = int((t - 1e-6) / PASSO)
        amostras[b].add(round(t, 3)); soma_f[fatia[i], b] += v; soma_c[c, b] += v
        ues[b][c] += 1
        n = int(r["rx_packets"])
        atr[fatia[i], b][0] += float(r["mean_delay_ms"]) * n; atr[fatia[i], b][1] += n
        if c and (not trilha[i] or trilha[i][-1][1] != c):
            trilha[i].append((round(t, 3), c))
    B = sorted(amostras)
    vf = {f: [round(soma_f[f, b] / len(amostras[b]), 3) for b in B] for f in oferta}
    vc = {c: [round(soma_c[c, b] / len(amostras[b]), 3) for b in B] for c in range(1, len(cfg["gnbs"]) + 1)}
    uc = {c: [round(ues[b][c] / len(amostras[b]), 2) for b in B] for c in vc}
    da = {f: [round(atr[f, b][0] / atr[f, b][1], 2) if atr[f, b][1] else None for b in B] for f in oferta}
    trocas = [[t, i, a[1], c] for i, tr in trilha.items() for a, (t, c) in zip(tr, tr[1:])]
    cmds = [[e["t_ms"], e["cell_id"], e["parameter"], e["value"], e["ue_id"], e["target_cell_id"], e["xapp_id"]] for e in aplicados(ev)]
    jan = [e for e in ev if e["event"] == "window_decision"]
    prop = []
    for w in jan:
        sel = set(w["decision"].get("selected") or []); rec = {r["action_id"]: r["reason"] for r in w["decision"].get("rejections") or []}
        for p in w["proposals"]:
            prop.append([w["t_ms"], p["gnb"] + 1, p["parameter"], p["value"], p["xapp_id"], "ACEITA" if p["id"] in sel else rec.get(p["id"], "SEM_DESTINO"),
                         p.get("ue"), p.get("target_cell_id"), p.get("priority")])
    ini = next(e for e in ev if e["event"] == "window_run_start")["ran_state"]
    campos = ("tx_power_dbm", "prb_quota", "a3_offset_db", "scheduler_weight")
    estado = [[0, {k: [v[c] for c in campos] for k, v in ini.items()}]] + \
             [[e["t_ms"], {k: [v[c] for c in campos] for k, v in e["cells"].items()}] for e in ev if e["event"] == "ran_state"]
    # marcos de cada janela, em ms desde o primeiro KPM dela
    marcos, kpm, pr, i = [], [], [], 0
    req, ack, fimd = defaultdict(list), defaultdict(list), defaultdict(list)
    for e in ev:
        if e["event"] == "control_request":
            req[e["t_ms"]].append(ts(e))
        elif e["event"] == "control_outcome":
            ack[e["t_ms"]].append(ts(e))
        elif e["event"] == "decision_end_outcome":
            fimd[e["t_ms"]].append(ts(e))
    for e in ev:
        if e["event"] == "kpm":
            kpm.append(ts(e))
        elif e["event"] == "proposal":
            pr.append(ts(e))
        elif e["event"] == "window_decision":
            t, w = ts(e), e["t_ms"]
            if i and kpm and w in ack:
                z = kpm[0]
                marcos.append([w, round(kpm[-1] - z, 1), round(max(pr) - z, 1) if pr else None, round(t - e["decision_ms"] - z, 1), round(t - z, 1),
                               round(min(req[w]) - z, 1), round(max(req[w]) - z, 1), round(min(ack[w]) - z, 1), round(max(ack[w]) - z, 1),
                               round(max(fimd[w]) - z, 1) if w in fimd else None, len(kpm), len(req[w])])
            kpm, pr, i = [], [], i + 1
    return {"t_s": [round((b + 1) * PASSO, 2) for b in B], "oferta_mbps": {f: round(v, 4) for f, v in oferta.items()}, "atendida": sv["atendida"], "vazao_media": sv["vazao_mbps"],
            "satisfacao": sv["satisfacao"], "vazao_fatia": vf, "vazao_celula": vc, "ues_celula": uc, "atraso_fatia": da, "trocas": sorted(trocas), "comandos": cmds,
            "propostas": prop, "estado": estado, "marcos": marcos}, cfg


arv, reg, saida = Path(sys.argv[1]), json.load(open(sys.argv[2], encoding="utf-8")), Path(sys.argv[3])
for cen in sys.argv[4:]:
    out, cfg = [], None
    for e in reg["execucoes"]:
        if e["cenario"] == cen:
            m, cfg = mede(arv / "experiments/runs" / e["execucao"], cen)
            assert abs(m["satisfacao"] - e["satisfacao"]) < 1e-9 and len(m["comandos"]) == e["comandos"] and len(m["propostas"]) == e["propostas"], (e["execucao"], m["satisfacao"], e["satisfacao"])
            out.append({k: e[k] for k in ("execucao", "cenario", "braco", "semente")} | m)
    json.dump({"cenario": cfg, "execucoes": out}, open(saida / f"tempo_{cen}.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(cen, len(out), "execuções conferidas", flush=True)
