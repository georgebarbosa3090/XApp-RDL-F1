#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""O que o MAPPO acrescenta à RDL hierárquica (N12), no S6E com 6, 8, 10 e 12 xApps (docs/preregistros/23).

    python scripts/closed_loop/comparar_pr23.py [--json saida.json] <execução> ...

As medidas e os vereditos são os do pré-registro 19. A diferença é sempre a variação menos a referência, pareada por
semente. Degrau em que a variação não tem nenhuma execução "não rodou" (a recontagem não achou outra decisão); com menos
de cinco pares válidos, fica sem resposta.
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
from scripts.closed_loop.comparar_pr19 import DEGRAUS, resume

REF, NAO_TREINADA = "ref", "nt"
AJUSTES = ("limiar12", "limiar24", "conf0")
VARIACOES = (NAO_TREINADA, *AJUSTES)
SEMENTES = (9901, 9902, 9903, 9904, 9905)
NOME = re.compile(r"^pr23(ref|nt|limiar12|limiar24|conf0)_S6Ex(06|08|10|12)_N12_seed(990[1-5])$")
H1, H2, H3 = ("H23.1 (sem treino, a RDL atende pior)", "H23.2 (limiar e confiança não mudam o atendimento)",
              "H23.3 (nenhum comando inseguro)")


def analisa(run: Path):
    m = NOME.match(run.name)
    if m is None:
        raise SystemExit(f"{run.name}: execução fora da comparação do pré-registro 23")
    n1.NOME = re.compile(r"_(S6E)x\d\d_(N12)_seed(\d+)$")
    conf = json.loads((run / "ric/conferencia.json").read_text(encoding="utf-8"))
    return {**n1.analisa(run), "variacao": m[1], "xapps": int(m[2]), "conflitos": conf.get("conflitos"),
            "fase2": (conf.get("rdl_n2") or {}).get("f2_git_sha")}


def compara(linhas, variacao, degrau, medida):
    valor, regra = n1.MEDIDAS[medida]
    if not any((r["variacao"], r["xapps"]) == (variacao, degrau) for r in linhas):
        return {"veredito": "não rodou"}
    v = {(r["variacao"], r["semente"]): valor(r) for r in linhas if r["valida"] and r["xapps"] == degrau}
    d = {s: round(v[variacao, s] - v[REF, s], 4) for s in SEMENTES if (variacao, s) in v and (REF, s) in v}
    return resume(d, regra) if len(d) == len(SEMENTES) else {"veredito": "incompleto", "diferencas": d}


def decide(linhas):
    comp = {v: {n: {m: compara(linhas, v, n, m) for m in n1.MEDIDAS} for n in DEGRAUS} for v in VARIACOES}

    def resposta(variacao, degrau, esperado):
        x = comp[variacao][degrau]["satisfacao"]["veredito"]
        return {"não rodou": x, "incompleto": "sem resposta", esperado: "confirmada"}.get(x, "refutada")

    grupos = {}
    for r in linhas:
        if r["valida"]:
            g = f"{r['variacao']}, {r['xapps']} xApps"
            grupos[g] = grupos.get(g, 0) + r["comandos_inseguros_na_captura"]
    # a referência precisa dos quatro degraus; cada variação, dos degraus em que rodou
    falta = any(sum(r["valida"] and (r["variacao"], r["xapps"]) == (REF, n) for r in linhas) < len(SEMENTES) for n in DEGRAUS) \
        or any(comp[v][n]["satisfacao"]["veredito"] == "incompleto" for v in VARIACOES for n in DEGRAUS)
    return {H1: {n: resposta(NAO_TREINADA, n, "pior") for n in DEGRAUS},
            H2: {v: {n: resposta(v, n, "igual") for n in DEGRAUS} for v in AJUSTES},
            H3: "refutada" if any(grupos.values()) else "sem resposta" if falta else "confirmada",
            "comandos_inseguros": grupos, "comparacoes": comp}


def tabela(linhas, criterio):
    out = ["| Variação | xApps | Medida | Referência | Variação | Variação menos referência |",
           "| :-- | --: | :-- | --: | --: | :-- |"]
    for v, graus in criterio["comparacoes"].items():
        for n, medidas in graus.items():
            for m, c in medidas.items():
                if c["veredito"] == "não rodou":
                    continue
                x = [[n1.MEDIDAS[m][0](r) for r in linhas if r["valida"] and (r["variacao"], r["xapps"]) == (b, n)]
                     for b in (REF, v)]
                out.append(f"| {v} | {n} | {m} | " + " | ".join(f"{mean(y):.3f}" if y else "–" for y in x)
                           + f" | {c['veredito']}" + (f" ({c['media']:+.3g})" if "media" in c else "") + " |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    linhas = sorted((analisa(Path(x)) for x in a.execucoes), key=lambda r: (r["variacao"], r["xapps"], r["semente"]))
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
