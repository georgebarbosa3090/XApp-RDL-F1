#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""RDL-N1 (B3) contra a prioridade fixa (B2) no S6E com 6, 8, 10 e 12 xApps, no RIC real (docs/preregistros/19).

    python scripts/closed_loop/comparar_pr19.py [--json saida.json] [--comum <execução do notebook> <do remoto>] <execução> ...

As medidas e os vereditos por medida são os do pré-registro 17 (``comparar_n1_bracos``). A diferença é sempre B3 menos
B2, pareada por semente, com as duas execuções na mesma máquina. Degrau sem as dez execuções válidas fica sem resposta.
"""

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import comparar_n1_bracos as n1
from scripts.closed_loop.comparar_s8 import eventos

RDL, REGRA = "B3", "B2"
DEGRAUS = (6, 8, 10, 12)
SEMENTES = (19101, 19102, 19103, 19104, 19105)
VALIDACAO = 19100
NOME = re.compile(r"_(S6E)x\d\d_(B2|B3)_seed(\d+)$")
DEGRAU = re.compile(r"_S6Ex(06|08|10|12)_")


def na_comparacao(nome: str) -> bool:
    m = NOME.search(nome)
    return bool(m and DEGRAU.search(nome)) and int(m[3]) in SEMENTES


def analisa(run: Path):
    n1.NOME = NOME
    r = n1.analisa(run)
    m = DEGRAU.search(run.name)
    if m is None:
        raise SystemExit(f"{run.name}: degrau fora do pré-registro")
    r["xapps"] = int(m[1])
    if r["valida"]:
        r["propostas_por_xapp"] = dict(Counter(p["xapp_id"] for w in eventos(run) if w["event"] == "window_decision"
                                               for p in w["proposals"]))
    return r


def resume(d, regra):
    x = list(d.values())
    meia = n1.T_95_4GL * stdev(x) / math.sqrt(len(x))
    return {"veredito": regra(x), "diferencas": d, "media": round(mean(x), 4),
            "ic95": [round(mean(x) - meia, 4), round(mean(x) + meia, 4)]}


def compara(linhas, degrau, medida):
    valor, regra = n1.MEDIDAS[medida]
    v = {(r["braco"], r["semente"]): valor(r) for r in linhas if r["valida"] and r["xapps"] == degrau}
    d = {s: round(v[RDL, s] - v[REGRA, s], 4) for s in SEMENTES if (RDL, s) in v and (REGRA, s) in v}
    return resume(d, regra) if len(d) == len(SEMENTES) else {"veredito": "incompleto", "diferencas": d}


def escala(comp, de, ate):
    """Quanto a diferença B3 menos B2 na satisfação muda entre dois degraus, por semente."""
    a, b = comp[de]["satisfacao"], comp[ate]["satisfacao"]
    if "incompleto" in (a["veredito"], b["veredito"]):
        return {"resultado": "sem resposta"}
    d = {s: round(b["diferencas"][s] - a["diferencas"][s], 4) for s in SEMENTES}
    return {**resume(d, lambda x: ""), "todas_negativas": all(x < 0 for x in d.values())}


def decide(linhas, comum=None):
    comp = {n: {m: compara(linhas, n, m) for m in n1.MEDIDAS} for n in DEGRAUS}
    h1 = {n: {"incompleto": "sem resposta", "pior": "confirmada"}.get(comp[n]["satisfacao"]["veredito"], "refutada")
          for n in DEGRAUS}
    e = escala(comp, 6, 12)
    if "media" not in e:
        h2 = "sem resposta"
    elif comum is None or comum > n1.MARGEM:                       # as duas máquinas não dão o mesmo resultado
        h2 = "sem resposta: falta a execução comum" if comum is None else "sem resposta: as máquinas divergem"
    else:
        h2 = "confirmada" if e["todas_negativas"] and e["media"] < -n1.MARGEM else "refutada"
    faltam = [n for n in DEGRAUS if comp[n]["satisfacao"]["veredito"] == "incompleto"]
    inseguros = {b: {n: sum(r["comandos_inseguros_na_captura"] for r in linhas
                            if r["valida"] and (r["braco"], r["xapps"]) == (b, n)) for n in DEGRAUS} for b in (REGRA, RDL)}
    h3 = "refutada" if any(inseguros[RDL].values()) else "sem resposta" if faltam else "confirmada"
    return {"H19.1 (B3 atende pior que B2, por degrau)": h1, "H19.2 (a perda cresce de 6 para 12 xApps)": h2,
            "H19.3 (nenhum comando inseguro do B3)": h3, "comandos_inseguros": inseguros,
            "diferenca_entre_maquinas": comum, "escala_6_12": e, "escala_8_10": escala(comp, 8, 10),
            "degraus_incompletos": faltam, "comparacoes": comp}


def tabela(linhas, criterio):
    out = ["| xApps | Medida | B2 | B3 | B3 menos B2 |", "| --: | :-- | --: | --: | :-- |"]
    for n in DEGRAUS:
        for m, (valor, _) in n1.MEDIDAS.items():
            x = [[valor(r) for r in linhas if r["valida"] and (r["xapps"], r["braco"]) == (n, b)] for b in (REGRA, RDL)]
            c = criterio["comparacoes"][n][m]
            out.append(f"| {n} | {m} | " + " | ".join(f"{mean(y):.3f}" if y else "–" for y in x)
                       + f" | {c['veredito']}" + (f" ({c['media']:+.3g})" if "media" in c else "") + " |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--comum", nargs=2, help=f"a S6Ex08 B3 {VALIDACAO} do notebook e a do servidor remoto")
    a = ap.parse_args()
    linhas = sorted((analisa(Path(x)) for x in a.execucoes if na_comparacao(Path(x).name)),
                    key=lambda r: (r["xapps"], r["semente"], r["braco"]))
    comum = None
    if a.comum:
        x, y = (analisa(Path(p)) for p in a.comum)
        if x["valida"] and y["valida"]:
            comum = round(abs(x["satisfacao"] - y["satisfacao"]), 4)
    commits = sorted({r["commit"] for r in linhas if r.get("commit")})
    out = {"commits": commits, "criterio": decide(linhas, comum), "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in linhas:
        if not r["valida"]:
            print(f"fora da comparação: {r['execucao']}: {'; '.join(r['problemas'])}")
    if len(commits) > 1:
        print(f"ATENÇÃO: execuções de commits diferentes: {', '.join(commits)}")
    print(tabela(linhas, out["criterio"]))
    print(json.dumps({k: v for k, v in out["criterio"].items() if k != "comparacoes"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
