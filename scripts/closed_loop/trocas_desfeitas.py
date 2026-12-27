#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Trocas de célula pedidas pela RDL que a rede desfez sozinha (achado 120), lidas de execuções gravadas do RIC real.

    python scripts/closed_loop/trocas_desfeitas.py [--json saida.json] <execução> ...

Vale para cenários com o handover A3 ligado (S5 e S6E). Desfeita: até 2 s depois do controle, o UE aparece de novo na
célula de origem sem outro controle da RDL. A perda é a RSRP do destino menos a da origem, na janela do pedido.
"""

import argparse
import gzip
import json
import multiprocessing as mp
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.closed_loop.registro_nori3 import _entry  # noqa: E402

LIMITE_MS = 2000
FAIXAS = (("20 dB pior ou mais", -20.0), ("de 3 a 20 dB pior", -3.0), ("menos de 3 dB de diferença", 3.0), ("3 dB melhor ou mais", float("inf")))


def faixa(ganho):
    return next(n for n, ate in FAIXAS if (ganho < ate if ate >= 3.0 else ganho <= ate))


def le(run):
    visto, estado, pedidos, abertos, rsrp = {}, {}, [], {}, {}
    cab = {"execucao": Path(run).name}
    with gzip.open(Path(run) / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        for e in map(json.loads, filter(str.strip, fh)):
            tipo = e["event"]
            if tipo == "kpm":
                visto[e["sha256"]] = e
            elif tipo == "window_run_start":
                estado = e.get("ran_state") or {}
                cab.update(cenario=e.get("scenario"), braco=e.get("arm"))
            elif tipo == "ran_state":
                estado = e["cells"]
            elif tipo == "control_request" and e.get("parameter") == "HANDOVER" and e.get("ue_id") is not None:
                ue, de, para = e["ue_id"], e["cell_id"], e["target_cell_id"]
                sinais = rsrp.get(ue) or {}
                if de in sinais and para in sinais:
                    abertos[ue] = p = {"t_ms": e["t_ms"], "ue": ue, "de": de - 1, "para": para - 1, "xapp": e.get("xapp_id"),
                                       "ganho_db": round(sinais[para] - sinais[de], 1), "chegou": False, "desfeita_ms": None}
                    pedidos.append(p)
                else:
                    abertos.pop(ue, None)
            elif tipo == "window_decision":
                rsrp = {}
                for meid, h in e["kpm_sha256"].items():
                    cel = int(meid.rsplit("_", 1)[-1], 16) - 1
                    for u in _entry(h, visto)["ues"]:
                        m, ue = u["measurements"], u["ue_id"]
                        rsrp[ue] = {int(k.rsplit(".", 1)[-1]): v for k, v in m.items() if k.startswith("RF.RSRP.cell.")}
                        p = abertos.get(ue)
                        if p is None or e["t_ms"] - p["t_ms"] > LIMITE_MS:
                            continue
                        p["chegou"] = p["chegou"] or cel == p["para"]
                        if p["chegou"] and cel == p["de"] and p["desfeita_ms"] is None:
                            p["desfeita_ms"] = e["t_ms"] - p["t_ms"]
                            p["origem_desligada"] = bool((estado.get(f"gnb_{cel}") or {}).get("sleeping"))
    return {**cab, "trocas": pedidos}


def resume(linhas):
    out = {}
    for r in linhas:
        c = out.setdefault(r["cenario"], {"execucoes": 0, "trocas": 0, "desfeitas": 0, "para_celula_desligada": [],
                                          "por_ganho": {n: [0, 0] for n, _ in FAIXAS}})
        c["execucoes"] += 1
        for p in r["trocas"]:
            volta = p["desfeita_ms"] is not None
            c["trocas"] += 1
            c["desfeitas"] += volta
            f = c["por_ganho"][faixa(p["ganho_db"])]
            f[0] += 1
            f[1] += volta
            if volta and p["origem_desligada"]:
                c["para_celula_desligada"].append({"execucao": r["execucao"], **p})
    for c in out.values():
        c["por_ganho"] = {n: {"trocas": a, "desfeitas": b} for n, (a, b) in c["por_ganho"].items()}
    return dict(sorted(out.items()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    with mp.Pool(min(2, mp.cpu_count())) as p:
        out = resume(p.map(le, sorted(set(a.execucoes)), chunksize=1))
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    if a.json:
        Path(a.json).write_text(txt + "\n", encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
