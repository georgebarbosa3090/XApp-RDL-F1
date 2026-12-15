#!/usr/bin/env python3
"""Aba RDL: o pipeline de decisão da RDL ao vivo, a partir do stdout da xApp kpm-probe (stdin).

A kpm-probe escreve no stdout dois tipos de linha JSON:
  - eventos da xApp (chave "t_utc"): kpm, proposal, control_decision, control_request, control_outcome,
    action_result, control_blocked, a1_policy;
  - mensagens do decisor src/rdl_xapp.py (chave "logger": "rdl_xapp"): Conflito Detectado/Resolvido,
    Safety Guard, Resolucao Rejeitada, Ping-pong evitado, Valor atual mantido, RDLDecision Formalizada.

Cada linha formatada leva a etapa: PERCEPÇÃO, PROPOSTA, CONFLITO, SAFETY, REFINAMENTO, DECISÃO, CORTE, AÇÃO RAN,
ACK, A1. "percepção→ação" é o tempo entre o último KPM recebido e o RIC Control enviado. Só lê; não altera nada.
Uso: kubectl -n ricxapp logs -f deploy/kpm-probe | python3 format_rdl_pipeline.py [--kpm-cada 1.0]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime

COR = {"PERCEPÇÃO": "36", "PROPOSTA": "37", "CONFLITO": "33", "SAFETY": "31;1", "REFINAMENTO": "35",
       "DECISÃO": "32;1", "CORTE": "90", "AÇÃO RAN": "34;1", "ACK": "32", "FALHA": "31", "A1": "96", "RDL": "37"}


def hora(ts: str | None) -> str:
    if not ts:
        return datetime.now().strftime("%H:%M:%S.%f")[:-3]
    return ts[11:23] if "T" in ts else ts


def epoch(ts: str | None) -> float | None:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() if ts else None
    except ValueError:
        return None


def out(ts, etapa: str, texto: str) -> None:
    print(f"{hora(ts)} \033[{COR.get(etapa, '0')}m{etapa:<11}\033[0m {texto}", flush=True)


def mbps(kbps) -> str:
    return "?" if kbps is None else f"{float(kbps) / 1000:.1f} Mb/s"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kpm-cada", type=float, default=1.0, help="intervalo mínimo entre linhas de PERCEPÇÃO (s)")
    a = ap.parse_args()
    ult_kpm_print = 0.0
    ult_kpm_t: float | None = None
    for linha in sys.stdin:
        linha = linha.strip()
        if not linha.startswith("{"):
            continue
        try:
            e = json.loads(linha)
        except json.JSONDecodeError:
            continue
        # --- mensagens do decisor (src/rdl_xapp.py) ---
        if e.get("logger") == "rdl_xapp":
            msg, ts = e.get("event", ""), e.get("timestamp")
            extra = {k: v for k, v in e.items() if k not in ("event", "level", "logger", "timestamp")}
            if "Safety Guard" in msg:
                out(ts, "SAFETY", f"{msg}: {extra.get('reason', '')} {extra.get('param', '')}".strip())
            elif msg.startswith("Conflito Detectado"):
                out(ts, "CONFLITO", f"detectado tipo {extra.get('type')} ({str(extra.get('conflict_id'))[:8]})")
            elif msg.startswith("Conflito Resolvido"):
                out(ts, "CONFLITO", f"resolvido por {extra.get('strategy')} em {extra.get('action')}")
            elif msg.startswith(("Resolucao Rejeitada", "Ping-pong", "Valor atual mantido", "Acao Limpa")):
                out(ts, "REFINAMENTO", f"{msg} {json.dumps(extra, ensure_ascii=False)[:160]}")
            elif msg.startswith("RDLDecision"):
                out(ts, "RDL", f"decisão {extra.get('decision_id')} formalizada: {extra.get('strategy')}, "
                               f"{extra.get('selected_count')} selecionada(s)")
            elif e.get("level") in ("warning", "error"):
                out(ts, "REFINAMENTO", f"{msg} {json.dumps(extra, ensure_ascii=False)[:160]}")
            continue
        ev, ts = e.get("event"), e.get("t_utc")
        if ev == "kpm":
            ult_kpm_t = epoch(ts)
            now = ult_kpm_t or 0.0
            if now - ult_kpm_print < a.kpm_cada:
                continue
            ult_kpm_print = now
            if e.get("format") == 1:
                n = e.get("node") or {}
                out(ts, "PERCEPÇÃO", f"nó: PRB {n.get('RRU.PrbUsedDl')}/{n.get('RRU.PrbAvailDl')}"
                                     f"  UEs {n.get('DRB.MeanActiveUeDl')}"
                                     + (f"  PEE {n['PEE.AvgPower']:.1f} W" if isinstance(n.get('PEE.AvgPower'), (int, float)) else ""))
            else:
                partes = []
                for u in e.get("ues") or []:
                    p = f"UE{u.get('ue_id')} sst{u.get('DRB.NetworkSlicing.SST')} PRB {u.get('RRU.PrbUsedDl')} {mbps(u.get('DRB.UEThpDl'))}"
                    if u.get("DRB.RlcSduDelayDl") is not None:
                        p += f" atraso {u['DRB.RlcSduDelayDl'] / 10:.2f} ms"
                    if u.get("DRB.RlcPacketDropRateDl") is not None:
                        p += f" desc {u['DRB.RlcPacketDropRateDl']:.1f}%"
                    if u.get("RF.serving.RSRP") is not None:
                        p += f" RSRP {u['RF.serving.RSRP']:.1f} RSRQ {u.get('RF.serving.RSRQ', float('nan')):.1f}"
                    partes.append(p)
                out(ts, "PERCEPÇÃO", " | ".join(partes))
        elif ev == "proposal":
            ok = "aceita" if e.get("accepted") else f"RECUSADA ({e.get('reason', '')})"
            out(ts, "PROPOSTA", f"{e.get('xapp_id')}: {e.get('parameter')}={e.get('value')} prio {e.get('priority')} — {ok}")
        elif ev in ("control_request", "control_decision"):
            d = e.get("decision") or {}
            st = d.get("state") or {}
            props = d.get("proposals") or []
            if props:
                out(ts, "DECISÃO", f"estado: PRB {st.get('prb_used_dl')}/{st.get('prb_avail_dl')} "
                                   f"congestionado={st.get('congested')} ({st.get('congestion_ratio')}); "
                                   f"{len(props)} proposta(s): " + ", ".join(f"{p['xapp_id']}={p['value']:g}" for p in props))
            for r in d.get("resolutions") or []:
                out(ts, "CONFLITO", f"{r.get('conflict_type')} entre {len(r.get('involved') or [])}: estratégia "
                                    f"{r.get('strategy')}, nível {r.get('level')}, família {r.get('family')}, "
                                    f"complexidade {r.get('complexity')} ({r.get('route_reason')})"
                                    + (f", fallback: {r['fallback_reason']}" if r.get("fallback_reason") else ""))
            for s in d.get("selected") or []:
                out(ts, "DECISÃO", f"SELECIONADA {s.get('xapp_id')}: {s.get('parameter')}={s.get('value')}"
                                   f" (atuável={s.get('actuable')})")
            for c in d.get("not_selected") or []:
                out(ts, "CORTE", f"cortada {c if isinstance(c, str) else c.get('action_id')}")
            for c in d.get("not_actuated") or []:
                out(ts, "REFINAMENTO", f"não atuada {json.dumps(c, ensure_ascii=False)[:120]}")
            if d:
                out(ts, "RDL", f"motivo: {d.get('reason')} | decisão em {d.get('decision_wall_ms')} ms"
                               f" | nível {(d.get('rdl') or {}).get('level')}")
            if ev == "control_request":
                q = e.get("quotas") or d.get("quotas") or []
                cotas = ", ".join(f"SST{x.get('sst')} máx {x.get('max_prb_ratio')}%" for x in q)
                pa = ""
                t = epoch(ts)
                if t and ult_kpm_t:
                    pa = f" | percepção→ação {1000 * (t - ult_kpm_t):.1f} ms"
                out(ts, "AÇÃO RAN", f"RIC Control #{e.get('control_seq')} (RC {e.get('ran_function_id')}, "
                                    f"req {e.get('ric_requestor_id')}/{e.get('ric_instance_id')}): {cotas}{pa}"
                                    + ("" if e.get("rmr_ok") else " [RMR FALHOU]"))
        elif ev == "control_outcome":
            etapa = "ACK" if e.get("outcome") == "ACK" else "FALHA"
            out(ts, etapa, f"Control #{e.get('control_seq')} {e.get('outcome')} em {e.get('latency_ms')} ms"
                           + (f" causa {e.get('cause_raw')}" if e.get("cause_raw") else ""))
        elif ev == "action_result":
            out(ts, "CORTE", f"aviso à xApp {e.get('xapp_id')}: {e.get('reason')} ({e.get('action_id')})")
        elif ev == "control_blocked":
            out(ts, "SAFETY", f"Control bloqueado: {e.get('reason')}")
        elif ev == "a1_policy":
            out(ts, "A1", f"política {e.get('policy_type_id')}/{e.get('policy_instance_id')} {e.get('status')}: "
                          f"{json.dumps(e.get('effective'), ensure_ascii=False)[:160]}")
        elif ev in ("e2_node_status", "e2_node_disconnected", "subscription_request", "submgr_notification"):
            out(ts, "RDL", f"{ev} {e.get('meid', '')}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, BrokenPipeError):
        sys.exit(0)
