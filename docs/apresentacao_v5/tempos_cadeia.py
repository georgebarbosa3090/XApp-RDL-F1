#!/usr/bin/env python3
"""Tempo de cada etapa da percepção à ação na RAN, por Control, casando o PCAP do E2 com os eventos da xApp.

Para cada RIC Control da campanha:
  t_kpm_fio    Indication (KPM) que disparou a decisão, no PCAP (casada por sha256 com trigger_kpm_sha256)
  t_kpm_xapp   chegada dessa Indication à kpm-probe (evento kpm com o mesmo sha256)
  t_ctrl_xapp  envio do Control pela kpm-probe (evento control_request)
  t_ctrl_fio   Control no PCAP (sha256 do PDU) = chegada à RAN; com o patch 0004 o NORI aplica na hora
  t_ack_fio    ACK no PCAP (primeiro control_ack depois do Control)
  t_ack_xapp   ACK na kpm-probe (control_outcome do mesmo control_seq)
Etapas: percepção (fio→xApp), decisão na xApp (KPM→Control, inclui a RDL), despacho (xApp→fio),
aplicação + ACK no NORI (Control→ACK no fio), retorno do ACK (fio→xApp). Total: KPM no fio → Control no fio.
O PCAP é capturado no nó do NORI; o cluster tem um nó só, então os relógios são o mesmo.

Uso: python tempos_cadeia.py --repo ~/XApp-RDL-F1 --dados dados
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path


def ts(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--dados", required=True, type=Path)
    a = ap.parse_args()
    rows = json.loads((a.dados / "execucoes.json").read_text(encoding="utf-8"))
    out = []
    for r in rows:
        run = r["run_id"]
        dis = json.loads((a.repo / "experiments" / "e2_dissection" / run / "e2_messages.json").read_text())
        msgs = dis["messages"]
        by_sha = {}
        for m in msgs:
            by_sha.setdefault(m.get("sha256"), m)
        ev = [json.loads(l) for l in (a.repo / "experiments" / "xapp_logs" / run / "kpm_probe_events.jsonl").read_text().splitlines() if l.strip()]
        kpm_ev = [e for e in ev if e.get("event") == "kpm" and e.get("sha256")]
        kpm_x = {e.get("sha256"): ts(e["t_utc"]) for e in kpm_ev}
        outs = {e.get("control_seq"): ts(e["t_utc"]) for e in ev if e.get("event") == "control_outcome"}
        decs = [e for e in ev if e.get("event") == "control_request"]
        acks = [m for m in msgs if m.get("role") == "control_ack"]
        # messages.tsv tem todas as mensagens (o e2_messages.json detalha só algumas Indications), com a coluna
        # received_by_xapp: a Indication da subscrição da kpm-probe que ela de fato recebeu (casada por sha256)
        import csv
        tsv = a.repo / "experiments" / "e2_dissection" / run / "messages.tsv"
        with tsv.open() as h:
            todas = [{**m, "time_epoch": float(m["time_epoch"])} for m in csv.DictReader(h, delimiter="\t")]
        ind_x = [m for m in todas if m["role"] == "indication" and m.get("received_by_xapp", "").lower() in ("1", "true", "yes", "sim")]
        lote_ms = None
        for e in decs:
            cx = ts(e["t_utc"])
            # Control no fio: Controls com o mesmo conteúdo têm o mesmo sha256; vale o primeiro igual depois do envio
            cf = next((m for m in msgs if m.get("role") == "control_request" and m.get("sha256") == e.get("sha256")
                       and m["time_epoch"] >= cx - 0.05), None)
            if not cf:
                continue
            # gatilho no fio: a última Indication recebida pela kpm-probe antes do Control
            kf = next((m for m in reversed(ind_x) if m["time_epoch"] <= cf["time_epoch"]), None)
            # a mesma Indication na xApp: o último KPM recebido antes do envio do Control
            kx = max((ts(k["t_utc"]) for k in kpm_ev if ts(k["t_utc"]) <= cx + 1e-3), default=None)
            if not kf:
                continue
            ack = next((m for m in acks if m["time_epoch"] >= cf["time_epoch"]), None)
            ax = outs.get(e.get("control_seq"))
            dec = e.get("decision") or {}
            item = {
                "run_id": run, "mode": r["mode"], "scenario": r["scenario"], "control_seq": e.get("control_seq"),
                "decision_wall_ms": dec.get("decision_wall_ms"),
                "n_proposals": len(dec.get("proposals") or []),
                "n_conflicts": len([x for x in dec.get("resolutions") or [] if x.get("conflict_type")]),
                "percepcao_ms": None if kx is None else (kx - kf["time_epoch"]) * 1e3,
                "decisao_xapp_ms": None if kx is None else (cx - kx) * 1e3,
                "despacho_ms": (cf["time_epoch"] - cx) * 1e3,
                "nori_ack_ms": None if not ack else (ack["time_epoch"] - cf["time_epoch"]) * 1e3,
                "retorno_ack_ms": None if (not ack or ax is None) else (ax - ack["time_epoch"]) * 1e3,
                "kpm_a_ran_ms": (cf["time_epoch"] - kf["time_epoch"]) * 1e3,
                "lote_kpm_ms": lote_ms,
                "kpm_a_ack_xapp_ms": None if ax is None else (ax - kf["time_epoch"]) * 1e3,
            }
            out.append(item)
    (a.dados / "tempos_cadeia.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    import statistics as st
    print(len(out), "Controls casados")
    for k in ("lote_kpm_ms", "percepcao_ms", "decisao_xapp_ms", "decision_wall_ms", "despacho_ms", "nori_ack_ms", "retorno_ack_ms", "kpm_a_ran_ms", "kpm_a_ack_xapp_ms"):
        v = sorted(x[k] for x in out if isinstance(x.get(k), (int, float)))
        if v:
            print(f"{k:20s} n={len(v):3d} mediana={st.median(v):8.2f} p95={v[int(0.95 * (len(v) - 1))]:8.2f} min={v[0]:8.2f} max={v[-1]:8.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
