#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Execuções em que todos os UEs acabam numa célula só, e o atendimento antes e depois (descritivo, docs/preregistros/32).

    python scripts/closed_loop/concentracao_ues.py [--json saida.json] <execução> ...

As células dividem a mesma frequência. Quando os UEs se juntam numa só, a interferência das outras some, e a satisfação sobe
sem mérito da regra. Lê ``raw/rdl_kpi_por_ue.csv`` (célula e vazão fim a fim, a cada 0,1 s), ``raw/cenario_resolvido.json``
(oferta) e, nas execuções com concentração, o SINR do ``raw/closed_loop_log.jsonl``. A satisfação é a do pré-registro 17.
"""

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import comparar_n1_bracos as n1

NOME = re.compile(r"_(S\d)_(B\w+?)_seed(\d+)$")
INICIO_S, SEM_TRAFEGO_S = 2.0, 2.0


def sinr(run, de, ate):
    linhas = (run / "raw/closed_loop_log.jsonl").read_text(encoding="utf-8").splitlines()
    v = [u["sinr_db"] for w in map(json.loads, linhas) if w.get("type") == "window" and de < w["t"] <= ate
         for u in w["kpm"]["ues"] if u.get("sinr_db") is not None]
    return round(median(v), 1) if v else None


def analisa(run: Path):
    m = NOME.search(run.name)
    if m is None:
        raise SystemExit(f"{run.name}: nome de execução inesperado")
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    perfis, fim = n1.ue_profiles(cen), float(cen["simTime"])
    with open(run / "raw/rdl_kpi_por_ue.csv", encoding="utf-8") as fh:
        linhas = list(csv.DictReader(fh))
    out = {"braco": m[2], "semente": int(m[3]), "satisfacao": n1.servico(linhas, perfis, INICIO_S, fim)["satisfacao"]}
    instantes = defaultdict(list)
    for r in linhas:
        if INICIO_S < float(r["t_end_s"]) <= fim + 1e-6:
            instantes[float(r["t_end_s"])].append((int(r["imsi"]), int(r["cell_id"]), float(r["throughput_mbps"])))
    juntos = [t for t, v in sorted(instantes.items()) if len({c for _, c, _ in v}) == 1 and v[0][1] > 0]
    if not juntos:
        return out
    oferta, inicio = sum(map(n1.profile_mbps, perfis)), juntos[0]
    parte = {"antes": [t for t in instantes if t < inicio], "depois": [t for t in instantes if t >= inicio]}
    trafego = defaultdict(float)
    for t in parte["depois"]:
        if t > fim - SEM_TRAFEGO_S:
            for ue, _, v in instantes[t]:
                trafego[ue] += v
    out["concentracao"] = {
        "inicio_s": inicio, "duracao_s": round(len(juntos) / 10, 1),
        "ate_o_fim": len(juntos) == len(parte["depois"]),
        "atendido": {k: round(mean(sum(v for _, _, v in instantes[t]) / oferta for t in ts), 3) for k, ts in parte.items()},
        "sinr_mediano_db": {"antes": sinr(run, INICIO_S, inicio), "depois": sinr(run, inicio, fim)},
        "ues_sem_trafego_no_fim": sum(v == 0 for v in trafego.values())}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    linhas = [analisa(Path(r)) for r in sorted(set(a.execucoes))]
    bracos = {b: [x for x in linhas if x["braco"] == b] for b in sorted({x["braco"] for x in linhas})}
    out = {"por_braco": {b: {"execucoes": len(v), "satisfacao_media": round(mean(x["satisfacao"] for x in v), 4),
                             "menor": min(x["satisfacao"] for x in v), "maior": max(x["satisfacao"] for x in v),
                             "com_concentracao": sum("concentracao" in x for x in v)} for b, v in bracos.items()},
           "com_concentracao": [x for x in linhas if "concentracao" in x],
           "satisfacao": {b: {str(x["semente"]): x["satisfacao"] for x in v} for b, v in bracos.items()}}
    texto = json.dumps(out, ensure_ascii=False, indent=1)
    if a.json:
        Path(a.json).write_text(texto + "\n", encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
