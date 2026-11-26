#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Alternativa 1: efeito do limite inferior conformal nos handovers do TS de execuções fora do treino e da calibração.

Para cada handover aplicado do TS: previsão na origem e no destino; "pediria" (sem margem) = destino > 1,05 × origem;
"pediria conservador" = limite inferior do destino > 1,05 × origem. Mede, por grupo, ganho de satisfação (vazão no
segundo depois − no segundo antes, sobre a oferta), perda de conexão em até 3 s e diferença de RSRP destino − origem.
Uso: python avaliar_qp_conformal.py <modelo calibrado> <execuções...>
"""
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import joblib  # noqa: E402
from qp_ue import QpUe, handover_samples, read_run  # noqa: E402

model, runs = Path(sys.argv[1]), [Path(r) for r in sys.argv[2:]]
q = QpUe(joblib.load(model / "qp_ue.joblib"))
rows = []
for run in runs:
    hello, windows = read_run(run)
    for h in handover_samples(hello, windows):
        if h["xapp_id"] != "traffic_steering" or h["y_before"] is None:
            continue
        off = h["x"][5]
        srv = q.throughput(h["x_src"], off)
        dst = q.throughput(h["x"], off) * (1.0 - q.p_loss(h["x"], h["x_src"]))
        low = q.lower(dst, off)
        rows.append({"plain": dst > 1.05 * srv, "cons": (low if low is not None else dst) > 1.05 * srv,
                     "ganho": (h["y"] - h["y_before"]) / off, "perda": h["lost"], "gap": h["x"][0] - h["x_src"][0],
                     "cobre": None if low is None else h["y"] >= low})


def grupo(rs):
    if not rs:
        return {"n": 0}
    return {"n": len(rs), "ganho_medio": round(st.mean(r["ganho"] for r in rs), 3),
            "perda_pct": round(100 * sum(r["perda"] for r in rs) / len(rs), 1),
            "gap_rsrp_mediano_db": round(st.median(r["gap"] for r in rs), 1),
            "rsrp_pior_pct": round(100 * sum(r["gap"] < 0 for r in rs) / len(rs), 1)}


cov = [r["cobre"] for r in rows if r["cobre"] is not None]
out = {"handovers_ts": len(rows), "conformal": q.bundle.get("conformal"),
       "cobertura_destino": round(sum(cov) / len(cov), 4) if cov else None,
       "todos": grupo(rows),
       "sem_margem": {"pediria": grupo([r for r in rows if r["plain"]]), "seguraria": grupo([r for r in rows if not r["plain"]])},
       "conservador": {"pediria": grupo([r for r in rows if r["cons"]]), "seguraria": grupo([r for r in rows if not r["cons"]])},
       "barrados_pela_margem": grupo([r for r in rows if r["plain"] and not r["cons"]])}
print(json.dumps(out, ensure_ascii=False, indent=1))
