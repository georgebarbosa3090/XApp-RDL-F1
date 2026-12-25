#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Análise final do pré-registro 19: as 20 execuções do servidor remoto com o resultado por execução do notebook.

    python scripts/closed_loop/unir_pr19.py --notebook <json do notebook> [--comum <notebook> <remoto>] --json <saída> <execução> ...

As execuções brutas do notebook ficaram naquela máquina; aqui entram as linhas que ``comparar_pr19.py`` gravou lá. As
contas e os vereditos são os de ``comparar_pr19.decide``, sem alteração. Acrescenta a conta sem a semente 19105 com 12
xApps, que rodou com os patches 0008 e 0009 (emenda 3): só descrição, sem veredito.
"""

import argparse
import json
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.closed_loop import comparar_pr19 as pr19


def sem_19105(comp):
    """Médias por semente sem a 19105: a satisfação de 12 xApps e a mudança de 6 para 12."""
    seis, doze = (comp[n]["satisfacao"].get("diferencas", {}) for n in (6, 12))
    s = [x for x in doze if x != 19105 and x in seis]
    return {"sementes": s, "satisfacao_12": round(mean(doze[x] for x in s), 4),
            "escala_6_12": {x: round(doze[x] - seis[x], 4) for x in s},
            "escala_6_12_media": round(mean(doze[x] - seis[x] for x in s), 4)} if s else {}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--notebook", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--comum", nargs=2)
    a = ap.parse_args()
    linhas = json.loads(Path(a.notebook).read_text(encoding="utf-8"))["execucoes"]
    linhas += [pr19.analisa(Path(x)) for x in a.execucoes if pr19.na_comparacao(Path(x).name)]
    linhas.sort(key=lambda r: (r["xapps"], r["semente"], r["braco"]))
    nomes = [r["execucao"] for r in linhas]
    if len(nomes) != 40 or len(set(nomes)) != 40:
        raise SystemExit(f"esperadas 40 execuções diferentes; vieram {len(nomes)}")
    comum = None
    if a.comum:
        x, y = (pr19.analisa(Path(p)) for p in a.comum)
        comum = round(abs(x["satisfacao"] - y["satisfacao"]), 4)
    criterio = pr19.decide(linhas, comum)
    out = {"commits": sorted({r["commit"] for r in linhas}), "criterio": criterio,
           "sem_a_semente_19105": sem_19105(criterio["comparacoes"]), "execucoes": linhas}
    Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(pr19.tabela(linhas, criterio))
    print(json.dumps({k: v for k, v in criterio.items() if k != "comparacoes"}, ensure_ascii=False, indent=1))
    print(json.dumps({"sem_a_semente_19105": out["sem_a_semente_19105"], "commits": out["commits"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
