#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""RDL-N1 em uso (B3F) contra a prioridade fixa (B2) no S6E com 20 e 30 xApps, no RIC real (docs/preregistros/31).

    python scripts/closed_loop/comparar_pr31.py [--json saida.json] <execução> ...

As medidas e os vereditos por medida são os do pré-registro 17 (``comparar_n1_bracos``). A diferença é sempre B3F menos
B2, pareada por semente. Degrau sem as dez execuções válidas fica sem resposta.
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import comparar_n1_bracos as n1
from scripts.closed_loop.comparar_pr19 import resume
from scripts.closed_loop.comparar_s8 import eventos

RDL, REGRA = "B3F", "B2"
DEGRAUS = (20, 30)
SEMENTES = (31001, 31002, 31003, 31004, 31005)
JANELA_MS = 200                                                    # janela do S6E: a decisão tem de caber nela
NOME = re.compile(r"_(S6E)x\d\d_(B2|B3F)_seed(\d+)$")
DEGRAU = re.compile(r"_S6Ex(20|30)_")


def na_comparacao(nome: str) -> bool:
    m = NOME.search(nome)
    return bool(m and DEGRAU.search(nome)) and int(m[3]) in SEMENTES


def analisa(run: Path):
    n1.NOME = NOME
    r = n1.analisa(run)
    r["xapps"] = int(DEGRAU.search(run.name)[1])
    if r["valida"]:
        r["propostas_por_xapp"] = dict(Counter(p["xapp_id"] for w in eventos(run) if w["event"] == "window_decision"
                                               for p in w["proposals"]))
    return r


def compara(linhas, degrau, medida):
    valor, regra = n1.MEDIDAS[medida]
    v = {(r["braco"], r["semente"]): valor(r) for r in linhas if r["valida"] and r["xapps"] == degrau}
    d = {s: round(v[RDL, s] - v[REGRA, s], 4) for s in SEMENTES if (RDL, s) in v and (REGRA, s) in v}
    return resume(d, regra) if len(d) == len(SEMENTES) else {"veredito": "incompleto", "diferencas": d}


def decide(linhas):
    comp = {n: {m: compara(linhas, n, m) for m in n1.MEDIDAS} for n in DEGRAUS}

    def por_degrau(medida):
        return {n: {"incompleto": "sem resposta", "melhor": "confirmada"}.get(comp[n][medida]["veredito"], "refutada")
                for n in DEGRAUS}
    faltam = [n for n in DEGRAUS if comp[n]["satisfacao"]["veredito"] == "incompleto"]
    validas = [r for r in linhas if r["valida"]]
    inseguros = {b: {n: sum(r["comandos_inseguros_na_captura"] for r in validas if (r["braco"], r["xapps"]) == (b, n))
                     for n in DEGRAUS} for b in (REGRA, RDL)}
    pior_ms = {n: max((r["decisao_ms"]["maximo"] or 0 for r in validas if (r["braco"], r["xapps"]) == (RDL, n)),
                      default=None) for n in DEGRAUS}

    def limite(passou):                                            # um caso basta para refutar, mesmo com degrau incompleto
        return "refutada" if passou else "sem resposta" if faltam else "confirmada"
    return {"H31.1 (B3F atende melhor que B2, por degrau)": por_degrau("satisfacao"),
            "H31.2 (B3F com menos reversões que B2, por degrau)": por_degrau("reversoes"),
            "H31.3 (nenhum comando inseguro do B3F)": limite(any(inseguros[RDL].values())),
            "H31.4 (toda decisão do B3F cabe na janela)": limite(any((x or 0) > JANELA_MS for x in pior_ms.values())),
            "comandos_inseguros": inseguros, "decisao_mais_longa_ms": pior_ms, "degraus_incompletos": faltam,
            "comparacoes": comp}


def tabela(linhas, criterio):
    out = ["| xApps | Medida | B2 | B3F | B3F menos B2 |", "| --: | :-- | --: | --: | :-- |"]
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
    a = ap.parse_args()
    linhas = sorted((analisa(Path(x)) for x in a.execucoes if na_comparacao(Path(x).name)),
                    key=lambda r: (r["xapps"], r["semente"], r["braco"]))
    commits = sorted({r["commit"] for r in linhas if r.get("commit")})
    out = {"commits": commits, "criterio": decide(linhas), "execucoes": linhas}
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
