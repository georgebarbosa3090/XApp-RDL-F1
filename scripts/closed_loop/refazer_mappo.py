#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Refaz, sem simular, as decisões gravadas da RDL hierárquica (N12) com cada variação do MAPPO (docs/preregistros/23).

    python scripts/closed_loop/refazer_mappo.py --nao-treinada <seleção> [--familias-nao-treinadas <seleção>] [--json saida.json] <execução N12> ...

Cada execução é refeita com a referência (limiar 1,8 e confiança 0,5) e com cada variação, sobre as mesmas propostas,
medidas e políticas A1. Uma janela muda quando o conjunto de ações escolhidas é outro. Se a referência não repete o
gravado, a execução não conta, salvo com ``--outra-politica``: aí as políticas da Fase 2 são outras de propósito, e a
comparação é só entre as refeitas. Só a primeira diferença é exata: dali em diante a rede teria sido outra.
Precisa do DBaaS (DBAAS_SERVICE_HOST e DBAAS_SERVICE_PORT) e da Fase 2 (RDL_F2_ROOT).
As seleções não treinadas saem de ``experiments/closed_loop/politica_nao_treinada.py``, da Fase 2.
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import registro_nori3
from scripts.closed_loop.refazer_b3l import refaz

REFERENCIA = {"RDL_COMPLEXITY_THRESHOLD": "1.8", "CARDL_MIN_CONFIDENCE": "0.5", "CARDL_FAMILIA_A": "modelo"}
VARIACOES = {"limiar_1.2": {"RDL_COMPLEXITY_THRESHOLD": "1.2"}, "limiar_2.4": {"RDL_COMPLEXITY_THRESHOLD": "2.4"},
             "confianca_0": {"CARDL_MIN_CONFIDENCE": "0"}, "nao_treinada": {}}
NOME = re.compile(r"_(S\d+E?x\d\d)_N12_seed(\d+)$")


def selecoes(familia_a, familias):
    """Ambiente que troca as políticas pelas não treinadas; sem políticas de família, elas ficam desligadas."""
    return {"CARDL_SELECTION": str(Path(familia_a).resolve()),
            "CARDL_FAMILIES_SELECTION": str(Path(familias).resolve()) if familias else "off"}


def refaz_com(run, ambiente, braco="N12"):
    from scripts.closed_loop.orchestrator import hierarchical_factory
    antes = dict(os.environ)
    # o tempo de relógio não pode decidir: numa máquina ocupada, o orçamento de 20 ms mudaria a decisão
    os.environ.update({**REFERENCIA, "CARDL_TIME_BUDGET_MS": "1000000", **ambiente})
    try:
        return refaz(run, None, braco, hierarchical_factory)
    finally:
        os.environ.clear()
        os.environ.update(antes)


def compara(run, nao_treinada):
    run = Path(run)
    m = NOME.search(run.name)
    if not (run / "raw/closed_loop_log.jsonl").exists():
        registro_nori3.write(run)
    janelas, ref = refaz_com(run, {})
    gravado = [sorted(j["decision"].get("selected") or []) for j in janelas]
    out = {"execucao": run.name, "cenario": m[1], "semente": int(m[2]), "janelas_com_proposta": sum(bool(j["proposals"]) for j in janelas),
           "repete_o_gravado": [x[0] for x in ref] == gravado, "janelas_diferentes_do_gravado": sum(a[0] != g for a, g in zip(ref, gravado)),
           "variacoes": {}}
    for nome, ambiente in VARIACOES.items():
        _, novo = refaz_com(run, selecoes(*nao_treinada) if nome == "nao_treinada" else ambiente)
        muda = [i for i, (a, b) in enumerate(zip(ref, novo)) if a[0] != b[0]]
        r = {"janelas_com_outra_decisao": len(muda)}
        if muda:
            i = muda[0]
            r["primeira"] = {"t_s": janelas[i]["t"], "referencia": sorted(set(ref[i][0]) - set(novo[i][0])),
                             "variacao": sorted(set(novo[i][0]) - set(ref[i][0]))}
        out["variacoes"][nome] = r
    return out


def resume(linhas, outra_politica=False):
    """Por variação: os degraus em que alguma execução que conta teve outra decisão; é o que decide o que roda."""
    contam = [r for r in linhas if outra_politica or r["repete_o_gravado"]]
    out = {"contam": len(contam), "nao_repetem": [r["execucao"] for r in linhas if not r["repete_o_gravado"]], "variacoes": {}}
    for nome in VARIACOES:
        por = defaultdict(lambda: [0, 0, 0])
        for r in contam:
            n = r["variacoes"][nome]["janelas_com_outra_decisao"]
            p = por[r["cenario"]]
            p[0] += 1
            p[1] += n > 0
            p[2] += n
        out["variacoes"][nome] = {
            "degraus": {c: {"execucoes": a, "com_outra_decisao": b, "janelas": n} for c, (a, b, n) in sorted(por.items())},
            "roda_em": sorted(c for c, (_, b, _) in por.items() if b)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--nao-treinada", required=True)
    ap.add_argument("--familias-nao-treinadas")
    ap.add_argument("--outra-politica", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--processos", type=int, default=3)
    a = ap.parse_args()
    runs = [(r, (a.nao_treinada, a.familias_nao_treinadas)) for r in sorted(set(a.execucoes))]
    with get_context("spawn").Pool(a.processos) as p:
        linhas = p.starmap(compara, runs, chunksize=1)
    out = {"resumo": resume(linhas, a.outra_politica), "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out["resumo"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
