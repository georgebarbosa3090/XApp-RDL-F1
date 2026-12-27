#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Regra de SLA ajustada à rede (B3F) contra a fixa (B3) e a prioridade estática (B2), até 30 sementes (docs/preregistros/26).

    python scripts/closed_loop/comparar_pr26.py --refeitas refeitas.json [--juntar outra.json] [--json saida.json] <execução> ...

``--refeitas``: saída de ``refazer_b3f.py --braco B3`` sobre as execuções do B3F desta campanha. As hipóteses usam só as
sementes novas (26001 em diante). As execuções dos pré-registros 17, 18 e 22 entram só na conta descritiva de 30 sementes.
``--juntar``: saída ``--json`` deste programa na outra máquina (emenda 1: as cargas do S8 estão divididas entre as duas).
Medidas: as do pré-registro 17 (``comparar_n1_bracos``). A diferença é sempre B3F menos o outro braço, por semente.
"""

import argparse
import json
import math
import re
import sys
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import comparar_n1_bracos as n1
from scripts.closed_loop.comparar_pr22 import termos
from scripts.closed_loop.comparar_s8 import eventos

NOVO, FIXA, REGRA = "B3F", "B3", "B2"
CARGAS = {c: 25 for c in ("S8E", "S8D", "S8", "S8B", "S8C")}         # sementes novas por cenário
CARGAS_NO_NOTEBOOK = ("S8E",)                                        # emenda 1: as outras quatro rodam no servidor
NOTEBOOK = {"S7": 20, "S3": 20, "S6": 20, "S1": 15}
REMOTO = {"S2": 25, "S5": 25, "S4": 30}
PLANO = {**NOTEBOOK, **CARGAS, **REMOTO}
PRIMEIRA, MARGEM, REVERSOES_TOLERADAS = 26001, 0.02, 1
ANTIGAS = {**{c: range(18301, 18411) for c in ("S1", "S2", "S3", "S5", "S6", "S7")}, **{c: range(18501, 18506) for c in CARGAS}}
T_95 = {14: 2.145, 19: 2.093, 24: 2.064, 29: 2.045}                 # t de Student bilateral de 95 %, por graus de liberdade
NOME = re.compile(r"_(S[1-7]|S8[B-E]?)(?:x\d\d)?_(B2|B3F|B3)_seed(\d+)$")
MEDIDAS = {"satisfacao": lambda r: r["satisfacao"], "reversoes": lambda r: r["reversoes"]["total"]}


def novas(c):
    return range(PRIMEIRA, PRIMEIRA + PLANO[c])


def na_comparacao(nome):
    m = NOME.search(nome)
    return bool(m) and (int(m[3]) in novas(m[1]) or int(m[3]) in ANTIGAS.get(m[1], ()))


def analisa(run: Path):
    n1.NOME = NOME
    r = n1.analisa(run)
    if r["valida"]:
        r["termos"] = termos(eventos(run))
        if r["braco"] != NOVO and any(r["termos"].values()):
            r.update(valida=False, problemas=["regra ajustada ativa num braço que não a tem"])
    return r


def veredito(media, ic):
    """Melhor ou pior: média além da margem e intervalo sem o zero. Igual: intervalo inteiro dentro da margem."""
    if media > MARGEM and ic[0] > 0:
        return "melhor"
    if media < -MARGEM and ic[1] < 0:
        return "pior"
    return "igual" if -MARGEM <= ic[0] and ic[1] <= MARGEM else "inconclusivo"


def resume(d, esperadas):
    if len(d) != esperadas:
        return {"veredito": "incompleto", "n": len(d), "esperadas": esperadas}
    x = list(d.values())
    meia = T_95[len(x) - 1] * stdev(x) / math.sqrt(len(x))
    ic = [round(mean(x) - meia, 4), round(mean(x) + meia, 4)]
    return {"veredito": veredito(mean(x), ic), "n": len(x), "media": round(mean(x), 4), "ic95": ic, "diferencas": d}


def valores(linhas, c, medida):
    return {(r["braco"], r["semente"]): MEDIDAS[medida](r) for r in linhas if r["valida"] and r["cenario"] == c}


def compara(linhas, c, outro, medida):
    v = valores(linhas, c, medida)
    return resume({s: round(v[NOVO, s] - v[outro, s], 4) for s in novas(c) if (NOVO, s) in v and (outro, s) in v}, PLANO[c])


def ate_30(linhas, c, outro, medida="satisfacao"):
    """Descritivo: sementes antigas e novas. Fora do S8 o B3F não tinha rodado; nas antigas vale o B3, que decidiu igual."""
    v, d = valores(linhas, c, medida), {}
    for s in [*ANTIGAS.get(c, ()), *novas(c)]:
        rdl = v.get((NOVO, s), v.get((FIXA, s)) if c not in CARGAS and s in ANTIGAS.get(c, ()) else None)
        if rdl is not None and (outro, s) in v:
            d[s] = round(rdl - v[outro, s], 4)
    return resume(d, 30)


def decisoes_iguais(refeitas, cenarios):
    """H26.3: a regra fixa, refeita sobre os registros do B3F, escolhe o mesmo em todas as janelas."""
    por = {c: {r["semente"]: r for r in refeitas if r["cenario"] == c and r["semente"] in novas(c)} for c in cenarios}
    usadas = [r for v in por.values() for r in v.values()]
    mudam = sorted(r["execucao"] for r in usadas if r["repete_o_gravado"] and r["janelas_com_outra_decisao"])
    falta = [c for c in cenarios if sum(r["repete_o_gravado"] for r in por[c].values()) < PLANO[c]]
    return {"resultado": "refutada" if mudam else "sem resposta" if falta else "confirmada", "execucoes_que_mudam": mudam,
            "cenarios_incompletos": falta, "janelas_com_proposta": sum(r["janelas_com_proposta"] for r in usadas)}


def decide(linhas, refeitas):
    comp = {c: {m: {b: compara(linhas, c, b, m) for b in ((FIXA, REGRA) if c in CARGAS else (REGRA,))} for m in MEDIDAS}
            for c in PLANO}

    def v(c, outro):
        return comp[c]["satisfacao"][outro]["veredito"]

    ganho = [v(c, FIXA) for c in ("S8E", "S8D")]
    h1 = "sem resposta" if "incompleto" in ganho else "confirmada" if set(ganho) == {"melhor"} else "refutada"
    pioram = [c for c in CARGAS if v(c, FIXA) == "pior" or comp[c]["reversoes"][FIXA].get("media", 0) > REVERSOES_TOLERADAS]
    inseguros = sum(r["comandos_inseguros_na_captura"] for r in linhas
                    if r["valida"] and r["braco"] == NOVO and r["semente"] >= PRIMEIRA)
    falta = any(v(c, FIXA) == "incompleto" for c in CARGAS)
    h2 = "refutada" if pioram or inseguros else "sem resposta" if falta else "confirmada"
    contra = {c: v(c, REGRA) for c in CARGAS}
    h4 = "refutada" if "pior" in contra.values() else "sem resposta" if "incompleto" in contra.values() else "confirmada"
    return {"H26.1 (S8E e S8D, melhor que a regra fixa)": h1, "H26.2 (nada piora e nenhum comando inseguro)": h2,
            "H26.3 (fora do fatiamento, mesmas decisões; notebook)": decisoes_iguais(refeitas, NOTEBOOK),
            "H26.3 (fora do fatiamento, mesmas decisões; remoto)": decisoes_iguais(refeitas, REMOTO),
            "H26.4 (não perde da prioridade estática nas cinco cargas)": h4, "contra_a_prioridade": contra,
            "pioram": pioram, "comandos_inseguros_B3F": inseguros, "comparacoes": comp,
            "ate_30_sementes_descritivo": {c: {b: ate_30(linhas, c, b) for b in ((FIXA, REGRA) if c in CARGAS else (REGRA,))}
                                           for c in PLANO}}


def junta(linhas, outras):
    """Linhas das duas máquinas. A mesma execução nas duas é erro de plano: nenhuma é escolhida."""
    nomes = {r["execucao"] for r in linhas}
    if repetidas := sorted(r["execucao"] for r in outras if r["execucao"] in nomes and r["semente"] >= PRIMEIRA):
        raise SystemExit(f"execuções nas duas máquinas: {', '.join(repetidas)}")
    return sorted([*linhas, *(r for r in outras if r["execucao"] not in nomes and na_comparacao(r["execucao"]))],
                  key=lambda r: (r["cenario"], r["semente"], r["braco"]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--refeitas", required=True)
    ap.add_argument("--juntar")
    ap.add_argument("--json")
    a = ap.parse_args()
    linhas = sorted((analisa(Path(x)) for x in a.execucoes if na_comparacao(Path(x).name)),
                    key=lambda r: (r["cenario"], r["semente"], r["braco"]))
    if a.juntar:
        linhas = junta(linhas, json.loads(Path(a.juntar).read_text(encoding="utf-8"))["execucoes"])
    out = {"commits": sorted({r["commit"] for r in linhas if r.get("commit") and r["semente"] >= PRIMEIRA}),
           "criterio": decide(linhas, json.loads(Path(a.refeitas).read_text(encoding="utf-8"))), "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in linhas:
        if not r["valida"]:
            print(f"fora da comparação: {r['execucao']}: {'; '.join(r['problemas'])}")
    if len(out["commits"]) > 1:
        print(f"ATENÇÃO: execuções novas de commits diferentes: {', '.join(out['commits'])}")
    for c, medidas in out["criterio"]["comparacoes"].items():
        for m, por in medidas.items():
            print(c, m, *(f"| contra {b}: {x['veredito']} {x.get('media', '')} {x.get('ic95', '')}" for b, x in por.items()))
    print(json.dumps({k: v for k, v in out["criterio"].items() if k not in ("comparacoes", "ate_30_sementes_descritivo")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
