#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Medidas da campanha 1 (pré-registro 17) para os gráficos. Roda no WSL, só lê as execuções.

Uso: extrair_medidas_pr17.py <árvore da campanha> <resultado registrado .json> <saida.json> [cenários...]
Confere, execução a execução, os totais com os do resultado registrado e para se algum divergir.
"""
import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from scripts.closed_loop.comparar_n1_bracos import REVERSAO_MS, aplicados, decisoes, reversoes  # noqa: E402


def ts(e):
    return datetime.fromisoformat(e["t_utc"].replace("Z", "+00:00")).timestamp() * 1000


def detalhes(cmds, recusas):
    """As mesmas reversões da análise registrada, com quem pediu o 2º e o 3º valor e se o 3º já tinha sido recusado."""
    valores, saltos, out = defaultdict(list), defaultdict(list), []

    def junta(par, alvo, b, d):
        chave = (d["xapp_id"], par, d["cell_id"], d["ue_id"], d["target_cell_id"] if par == "HANDOVER" else d["value"])
        antes = sorted({m for t, m, k in recusas if k == chave and b["t_ms"] <= t < d["t_ms"]})
        out.append({"parametro": par, "alvo": alvo, "t_ms": d["t_ms"], "de": b["xapp_id"], "por": d["xapp_id"],
                    "acao_de": b["action_id"], "acao_por": d["action_id"], "recusado_antes": antes,
                    "valor_de": b["value"], "valor_por": d["value"], "intervalo_ms": d["t_ms"] - b["t_ms"]})
    for c in cmds:
        if c["parameter"] == "HANDOVER":
            v = saltos[c["ue_id"]]
            if v and (v[-1]["cell_id"], v[-1]["target_cell_id"]) == (c["target_cell_id"], c["cell_id"]) \
                    and c["t_ms"] - v[-1]["t_ms"] <= REVERSAO_MS:
                junta("HANDOVER", c["ue_id"], v[-1], c)
            v.append(c)
            continue
        s = valores[c["cell_id"], c["parameter"]]
        if s and s[-1]["value"] == c["value"]:
            continue
        s.append(c)
        if len(s) >= 3:
            a, b, d = s[-3:]
            if (b["value"] - a["value"]) * (d["value"] - b["value"]) < 0 and d["t_ms"] - a["t_ms"] <= REVERSAO_MS:
                junta(c["parameter"], c["cell_id"], b, d)
    return out


def mede(run):
    ev = [json.loads(x) for x in gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8")]
    jan = [e for e in ev if e["event"] == "window_decision"]
    recusas, prop_xapp, desfecho_xapp, tipos = [], Counter(), Counter(), Counter()
    linha7 = []
    for w in jan:
        d, sel = w["decision"], set(w["decision"].get("selected") or [])
        rec = {r["action_id"]: r["reason"] for r in d.get("rejections") or []}
        for r in d.get("resolutions") or []:
            tipos[r["conflict_type"]] += 1
        for p in w["proposals"]:
            cel = p["gnb"] + 1
            alvo = p.get("target_cell_id") if p["parameter"] == "HANDOVER" else p["value"]
            ue = p["ue"] if p["parameter"] == "HANDOVER" else None
            m = "ACEITA" if p["id"] in sel else rec.get(p["id"], "SEM_DESTINO")
            prop_xapp[p["xapp_id"]] += 1
            desfecho_xapp[f"{p['xapp_id']}|{m}"] += 1
            if m != "ACEITA":
                recusas.append((w["t_ms"], m, (p["xapp_id"], p["parameter"], cel, ue, alvo)))
            if "_S7_" in run.name:
                linha7.append([w["t_ms"], p["xapp_id"], p["parameter"], p["value"], m])
    req = {e["control_seq"]: e for e in ev if e["event"] == "control_request"}
    resp = {e["control_seq"]: e for e in ev if e["event"] == "control_outcome"}
    fim = {}
    for e in ev:
        if e["event"] in ("control_outcome", "decision_end_outcome"):
            fim[e["t_ms"]] = max(fim.get(e["t_ms"], 0), ts(e))
    kpm, etapas, i = [], [], 0
    for e in ev:
        if e["event"] == "kpm":
            kpm.append(ts(e))
        elif e["event"] == "window_decision":
            t = ts(e)
            if kpm and i and e["t_ms"] in fim:
                etapas.append({"t_ms": e["t_ms"], "propostas": len(e["proposals"]), "comandos": len(e["controls"]),
                               "coleta": round(kpm[-1] - kpm[0], 3), "espera": round(t - e["decision_ms"] - kpm[-1], 3),
                               "decisao": e["decision_ms"], "envio_resposta": round(fim[e["t_ms"]] - t, 3),
                               "total": round(fim[e["t_ms"]] - kpm[0], 3)})
            kpm, i = [], i + 1
    sync = [float(r["espera_ms"]) for r in csv.DictReader(open(run / "raw/rdl_sync.csv", encoding="utf-8"))]
    inicio = next(e for e in ev if e["event"] == "window_run_start")
    cmds, base = aplicados(ev), decisoes(ev)
    det, reg = detalhes(cmds, recusas), reversoes(cmds)
    assert len(det) == reg["total"], run.name
    return {"janela_s": inicio["window_s"], "janelas": len(jan), "janelas_com_proposta": sum(bool(w["proposals"]) for w in jan),
            "janelas_com_comando": len({e["t_ms"] for e in req.values()}),
            "propostas": base["propostas"], "aceitas": base["aceitas"], "recusas": base["recusas_por_motivo"],
            "sem_destino": base["propostas_sem_destino_registrado"], "propostas_xapp": prop_xapp, "desfecho_xapp": desfecho_xapp,
            "conflitos": tipos, "comandos": len(req), "por_parametro": Counter(e["parameter"] for e in req.values()),
            "respostas": Counter(e["outcome"] for e in resp.values()), "sem_resposta": len(set(req) - set(resp)),
            "ack_ms": [e["latency_ms"] for e in resp.values() if e.get("latency_ms") is not None],
            "decisao_ms": [w["decision_ms"] for w in jan[1:] if w["proposals"]], "decisao_primeira_ms": jan[0]["decision_ms"],
            "etapas": etapas, "sync_ms": sync, "reversoes": det, "linha_s7": linha7}


arv, reg, saida, so = Path(sys.argv[1]), json.load(open(sys.argv[2], encoding="utf-8")), sys.argv[3], set(sys.argv[4:])
out = []
for e in reg["execucoes"]:
    if so and e["cenario"] not in so:
        continue
    m = mede(arv / "experiments/runs" / e["execucao"])
    for a, b in (("propostas", "propostas"), ("aceitas", "aceitas"), ("comandos", "comandos"), ("recusas", "recusas_por_motivo")):
        assert m[a] == e[b], (e["execucao"], a, m[a], e[b])
    assert len(m["reversoes"]) == e["reversoes"]["total"], e["execucao"]
    out.append({k: e[k] for k in ("execucao", "cenario", "braco", "semente", "satisfacao", "comandos_inseguros_na_captura", "inseguros_na_captura", "nao_codificaveis")} | m)
json.dump(out, open(saida, "w", encoding="utf-8"), ensure_ascii=False)
print(len(out), "execuções conferidas com o resultado registrado")
