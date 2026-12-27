#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Quanto a RSRP do KPM muda sozinha, sem mudança de potência, em execuções gravadas do RIC real (achado 121, docs/07).

    python scripts/closed_loop/variacao_rsrp.py [--json saida.json] <execução> ...

Por par UE e célula, descontada a potência em vigor da célula. ``saltos_pct``: janelas seguidas com mais de 0,5 dB de
diferença. ``erro_db``: distância, em módulo, entre a RSRP conhecida na decisão e a média dos 2 s seguintes, usando a
última janela, a média do último segundo ou a dos últimos 2 s.
"""

import argparse
import json
import multiprocessing as mp
import statistics
from collections import defaultdict
from pathlib import Path

SONO_DBM = -30.0
JANELAS = {"ultima_janela": 1, "media_1s": 5, "media_2s": 10}
ATRIBUTO = "ns3::ThreeGppChannelConditionModel::UpdatePeriod"


def series(janelas):
    out = defaultdict(list)
    for w in janelas:
        tx = {str(c.get("cell_id") or c["gnb"] + 1): SONO_DBM if c.get("sleeping") else float(c.get("tx_power_dbm") or 0.0)
              for c in w["kpm"]["cells"]}
        for u in w["kpm"]["ues"]:
            for cel, v in (u.get("rsrp_dbm") or {}).items():
                out[u["ue"], cel].append(v - tx.get(cel, 0.0))
    return list(out.values())


def mede(vs):
    pares = saltos = 0
    desvios, erros = [], {k: [] for k in JANELAS}
    for v in vs:
        pares += len(v) - 1
        saltos += sum(abs(a - b) > 0.5 for a, b in zip(v, v[1:]))
        if len(v) > 20:
            desvios.append(statistics.pstdev(v))
        for i in range(10, len(v) - 10, 7):
            depois = statistics.mean(v[i + 1:i + 11])
            for k, n in JANELAS.items():
                erros[k].append(abs(statistics.mean(v[i - n + 1:i + 1]) - depois))
    return pares, saltos, desvios, erros


def le(run):
    run = Path(run)
    linhas = (json.loads(x) for x in (run / "raw/closed_loop_log.jsonl").read_text(encoding="utf-8").splitlines())
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    return (cen["nome"], any("mobilidade" in u for u in cen.get("ues") or []), (cen.get("atributos") or {}).get(ATRIBUTO),
            mede(series([w for w in linhas if w["type"] == "window"])))


def resume(lidos):
    por = defaultdict(list)
    for x in lidos:
        por[x[0]].append(x)

    def med(v):
        return round(statistics.median(v), 1) if v else None
    out = {}
    for cen, xs in sorted(por.items()):
        pares = sum(x[3][0] for x in xs)
        out[cen] = {"execucoes": len(xs), "ues_moveis": xs[0][1], "sorteio_do_canal": xs[0][2], "pares_de_janelas": pares,
                    "saltos_pct": round(100.0 * sum(x[3][1] for x in xs) / pares, 1) if pares else None,
                    "desvio_mediano_db": med([d for x in xs for d in x[3][2]]),
                    "erro_db": {k: med([e for x in xs for e in x[3][3][k]]) for k in JANELAS}}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    with mp.Pool(min(2, mp.cpu_count())) as p:
        out = resume(p.map(le, sorted(set(a.execucoes)), chunksize=1))
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for cen, r in out.items():
        print(cen, r)


if __name__ == "__main__":
    main()
