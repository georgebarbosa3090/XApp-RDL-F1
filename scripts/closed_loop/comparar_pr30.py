#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""N12A (encaminhamento por alcance) contra N12, no S6E com 8, 10 e 12 xApps (docs/preregistros/30).

    python scripts/closed_loop/comparar_pr30.py [--json saida.json] <execução> ...

As medidas e os vereditos são os do pré-registro 19. A diferença é N12A menos N12, pareada por semente; degrau com menos
de cinco pares válidos fica sem resposta.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import comparar_n1_bracos as n1
from scripts.closed_loop.comparar_pr19 import resume

DEGRAUS = (8, 10, 12)
BRACOS = ("N12", "N12A")
SEMENTES = (30001, 30002, 30003, 30004, 30005)
NOME = re.compile(r"^pr30_S6Ex(08|10|12)_(N12A?)_seed(3000[1-5])$")


def analisa(run: Path):
    m = NOME.match(run.name)
    if m is None:
        raise SystemExit(f"{run.name}: execução fora da comparação do pré-registro 30")
    n1.NOME = re.compile(r"_(S6E)x\d\d_(N12A?)_seed(\d+)$")
    return {**n1.analisa(run), "xapps": int(m[1])}


def compara(linhas, degrau, medida):
    valor, regra = n1.MEDIDAS[medida]
    v = {(r["braco"], r["semente"]): valor(r) for r in linhas if r["valida"] and r["xapps"] == degrau}
    d = {s: round(v["N12A", s] - v["N12", s], 4) for s in SEMENTES if ("N12A", s) in v and ("N12", s) in v}
    return resume(d, regra) if len(d) == len(SEMENTES) else {"veredito": "incompleto", "diferencas": d}


def decide(linhas):
    comp = {n: {m: compara(linhas, n, m) for m in n1.MEDIDAS} for n in DEGRAUS}
    h1 = {n: {"incompleto": "sem resposta", "igual": "confirmada"}.get(comp[n]["satisfacao"]["veredito"], "refutada")
          for n in DEGRAUS}
    inseguros = {b: sum(r["comandos_inseguros_na_captura"] for r in linhas if r["valida"] and r["braco"] == b) for b in BRACOS}
    h2 = "refutada" if any(inseguros.values()) else "sem resposta" if "sem resposta" in h1.values() else "confirmada"
    return {"H30.1 (o alcance não muda o atendimento, por degrau)": h1, "H30.2 (nenhum comando inseguro)": h2,
            "comandos_inseguros": inseguros, "comparacoes": comp}


def tabela(linhas, criterio):
    out = ["| xApps | Medida | N12 | N12A | N12A menos N12 |", "| --: | :-- | --: | --: | :-- |"]
    for n in DEGRAUS:
        for m, (valor, _) in n1.MEDIDAS.items():
            x = [[valor(r) for r in linhas if r["valida"] and (r["xapps"], r["braco"]) == (n, b)] for b in BRACOS]
            c = criterio["comparacoes"][n][m]
            out.append(f"| {n} | {m} | " + " | ".join(f"{mean(y):.3f}" if y else "–" for y in x)
                       + f" | {c['veredito']}" + (f" ({c['media']:+.3g})" if "media" in c else "") + " |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    linhas = sorted((analisa(Path(x)) for x in a.execucoes), key=lambda r: (r["xapps"], r["braco"], r["semente"]))
    out = {"commits": sorted({r["commit"] for r in linhas if r.get("commit")}), "criterio": decide(linhas), "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in linhas:
        if not r["valida"]:
            print(f"fora da comparação: {r['execucao']}: {'; '.join(r['problemas'])}")
    if len(out["commits"]) > 1:
        print(f"ATENÇÃO: execuções de commits diferentes: {', '.join(out['commits'])}")
    print(tabela(linhas, out["criterio"]))
    print(json.dumps({k: v for k, v in out["criterio"].items() if k != "comparacoes"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
