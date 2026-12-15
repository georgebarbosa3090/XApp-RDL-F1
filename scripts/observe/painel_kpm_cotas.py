#!/usr/bin/env python3
"""Aba KPM e cotas: quadro redesenhado a cada N s com as medidas KPM mais recentes do nó (formato 1) e de cada UE
(formato 3), as cotas de PRB em vigor na RAN (último RIC Control com ACK) e o histórico curto de Controls.
Lê o stdout da xApp kpm-probe (stdin). Só lê; não altera nada.
Uso: kubectl -n ricxapp logs -f deploy/kpm-probe | python3 painel_kpm_cotas.py [--cada 2]
"""
from __future__ import annotations

import argparse
import json
import queue
import sys
import threading
import time
from collections import deque

# Ordem e unidade de exibição; o resto das medidas vai em ordem alfabética
UE_PRIM = [("DRB.NetworkSlicing.SST", "SST", 1, "{:.0f}"), ("RRU.PrbUsedDl", "PRB usados", 1, "{:.0f}"),
           ("DRB.UEThpDl", "vazão PDCP (Mb/s)", 1e-3, "{:.1f}"), ("DRB.RlcSduDelayDl", "atraso RLC (ms)", 0.1, "{:.2f}"),
           ("DRB.RlcPacketDropRateDl", "descarte RLC (%)", 1, "{:.1f}"), ("DRB.BufferSize.Qos", "fila RLC (bytes)", 1, "{:.0f}"),
           ("RF.serving.RSRP", "RSRP (dBm)", 1, "{:.1f}"), ("RF.serving.RSRQ", "RSRQ (dB)", 1, "{:.1f}"),
           ("RF.serving.RSSINR", "SINR L3 (dB)", 1, "{:.1f}")]
NO_PRIM = [("RRU.PrbUsedDl", "PRB usados"), ("RRU.PrbAvailDl", "PRB disponíveis"), ("RRU.PrbTotDl", "ocupação (%)"),
           ("DRB.MeanActiveUeDl", "UEs ativos"), ("PEE.AvgPower", "potência (W)"), ("DRB.BufferSize.Qos", "fila RLC (bytes)"),
           ("DRB.PdcpSduVolumeDL", "volume PDCP (kbit)")]


def fmt(v, esc=1.0, f="{:.2f}"):
    if not isinstance(v, (int, float)):
        return "—" if v is None else str(v)
    return f.format(v * esc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cada", type=float, default=2.0)
    a = ap.parse_args()
    no, ues, no_t, ue_t = {}, {}, "", ""
    cotas, cotas_t, pend = [], "", {}
    hist = deque(maxlen=6)
    prox = time.monotonic()
    fila: queue.Queue = queue.Queue()
    def leitor() -> None:
        for x in sys.stdin:
            fila.put(x)
        fila.put(None)

    threading.Thread(target=leitor, daemon=True).start()
    while True:
        try:
            linha = fila.get(timeout=0.5)
        except queue.Empty:
            linha = ""
        if linha is None:
            break
        if linha:
            if linha.startswith('{"t_utc"'):
                try:
                    e = json.loads(linha)
                except json.JSONDecodeError:
                    e = {}
                ev = e.get("event")
                if ev == "kpm" and e.get("format") == 1:
                    no, no_t = e.get("node") or {}, e["t_utc"][11:23]
                elif ev == "kpm":
                    ues, ue_t = {u.get("ue_id"): u for u in e.get("ues") or []}, e["t_utc"][11:23]
                elif ev == "control_request":
                    q = e.get("quotas") or (e.get("decision") or {}).get("quotas") or []
                    pend[e.get("control_seq")] = (e["t_utc"][11:23], q,
                                                  ((e.get("decision") or {}).get("actuated") or {}).get("xapp_id"))
                elif ev == "control_outcome":
                    t, q, quem = pend.pop(e.get("control_seq"), ("?", [], None))
                    hist.append(f"{t} #{e.get('control_seq')} {e.get('outcome')} {e.get('latency_ms')} ms  "
                                + ", ".join(f"SST{x.get('sst')}≤{x.get('max_prb_ratio')}%" for x in q)
                                + (f"  (proposta de {quem})" if quem else ""))
                    if e.get("outcome") == "ACK" and q:
                        cotas, cotas_t = q, e["t_utc"][11:23]
        if time.monotonic() < prox:
            continue
        prox = time.monotonic() + a.cada
        L = ["\033[2J\033[H\033[1mKPM e cotas na RAN\033[0m   (kpm-probe; " + time.strftime("%H:%M:%S") + ")", ""]
        L.append(f"\033[36mNÓ (formato 1, {no_t or 'sem dados'})\033[0m")
        L.append("  " + "   ".join(f"{rot}: {fmt(no.get(k), 1, '{:.1f}')}" for k, rot in NO_PRIM))
        extra = sorted(k for k in no if k not in dict(NO_PRIM) and not k.startswith(("L1M", "CARR", "TB.TotNbrDlInitial.")))
        if extra:
            L.append("  " + "   ".join(f"{k}: {fmt(no[k], 1, '{:.0f}')}" for k in extra))
        L.append("")
        L.append(f"\033[36mUEs (formato 3, {ue_t or 'sem dados'})\033[0m")
        ids = sorted(ues, key=lambda x: (x is None, x))
        L.append(f"  {'medida':<22}" + "".join(f"{'UE ' + str(i):>14}" for i in ids))
        for k, rot, esc, f in UE_PRIM:
            L.append(f"  {rot:<22}" + "".join(f"{fmt(ues[i].get(k), esc, f):>14}" for i in ids))
        vizinhas = sorted({k for u in ues.values() for k in u if k.startswith("RF.RSRP.cell.")})
        for k in vizinhas:
            L.append(f"  {'RSRP célula ' + k.rsplit('.', 1)[-1] + ' (dBm)':<22}" + "".join(f"{fmt(ues[i].get(k), 1, '{:.1f}'):>14}" for i in ids))
        L.append("")
        L.append(f"\033[34;1mCOTAS DE PRB EM VIGOR\033[0m (último Control com ACK, {cotas_t or 'nenhum ainda'})")
        for x in cotas:
            L.append(f"  SST {x.get('sst')}: máx {x.get('max_prb_ratio')}%  mín {x.get('min_prb_ratio')}%  dedicado {x.get('dedicated_prb_ratio')}%")
        L.append("")
        L.append("\033[34mÚLTIMOS RIC CONTROLS\033[0m")
        L.extend("  " + h for h in hist)
        print("\n".join(L), flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, BrokenPipeError):
        sys.exit(0)
