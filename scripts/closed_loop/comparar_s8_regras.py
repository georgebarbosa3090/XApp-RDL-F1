#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Regra com medidas (N12RM) contra a regra em uso (N12R), em cinco cargas do S8 no NORI v3.00 (docs/preregistros/16):
medidas e critério fixados antes das execuções.

    python scripts/closed_loop/comparar_s8_regras.py [--json saida.json] <execução> ...

A medida é a do pré-registro 15 (``comparar_s8_bracos.analisa``): satisfação ponderada do segundo 2 ao fim. A diferença é
N12RM − N12R, pareada por semente.
"""

import argparse
import json
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop.comparar_s8_bracos import analisa  # noqa: E402

NOVA, ATUAL = "N12RM", "N12R"
FONTE = {NOVA: "REGRA_MEDIDA", ATUAL: "REGRA_KPM"}
MARGEM, SEMENTES = 0.02, (18101, 18102, 18103, 18104, 18105)
CARGAS, COM_FEIXES = ("S8", "S8B", "S8C", "S8D", "S8E"), ("S8D", "S8E")


def compara(linhas, carga):
    """Melhor ou pior: a média passa da margem e nenhuma semente passa dela no sentido contrário. Misto: há sementes que
    passam da margem nos dois sentidos. Igual: o resto."""
    nota = {(r["braco"], r["semente"]): r["satisfacao_ponderada"] for r in linhas if r["carga"] == carga and r["valida"]}
    d = {s: round(nota[NOVA, s] - nota[ATUAL, s], 4) for s in SEMENTES if (NOVA, s) in nota and (ATUAL, s) in nota}
    ganha, perde = any(v > MARGEM for v in d.values()), any(v < -MARGEM for v in d.values())
    media = mean(d.values()) if d else None
    if len(d) < len(SEMENTES):
        veredito = "incompleto"
    elif ganha and perde:
        veredito = "misto"
    elif abs(media) > MARGEM:
        veredito = "melhor" if media > 0 else "pior"
    else:
        veredito = "igual"
    return {"diferencas": {str(s): v for s, v in d.items()}, "media": None if media is None else round(media, 4),
            "veredito": veredito}


def decide(linhas):
    comp = {c: compara(linhas, c) for c in CARGAS}
    v = {c: x["veredito"] for c, x in comp.items()}
    mudos = [r["execucao"] for r in linhas if r["valida"] and not r["disputas_por_fonte"].get(FONTE[r["braco"]])]
    if "incompleto" in v.values() or mudos:
        saida = "sem resposta: faltam execuções válidas ou a RDL-N2 não decidiu"
    elif {"pior", "misto"} & set(v.values()):
        saida = "manter a regra em uso"
    elif any(v[c] == "melhor" for c in COM_FEIXES):
        saida = "propor a regra com medidas"
    else:
        saida = "manter a regra em uso: sem ganho nas cargas com feixes"
    return {"comparacoes": comp, "execucoes_sem_decisao_da_n2": mudos, "conclusao": saida}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    linhas = sorted((analisa(Path(x)) for x in a.execucoes), key=lambda r: (r["carga"], r["semente"], r["braco"]))
    out = {"execucoes": linhas, "criterio": decide(linhas)}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\n".join(json.dumps(r, ensure_ascii=False) for r in linhas))
    print(json.dumps(out["criterio"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
