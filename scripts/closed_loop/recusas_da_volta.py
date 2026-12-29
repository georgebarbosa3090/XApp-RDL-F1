#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""O que recusou a volta da potência: a trava de 1 s ou a disputa entre xApps (achado 119, docs/preregistros/28).

    python scripts/closed_loop/recusas_da_volta.py [--json saida.json] <execução> ...

Lê só o ``raw/closed_loop_log.jsonl``. Conta os pedidos que aumentam a potência em vigor. "volta": até o valor de antes do
corte; "acima": sem corte antes, ou além daquele valor. Em cada perda de célula (``perdas_celula``), conta as janelas dos
2,2 s anteriores em que um aumento foi recusado, por motivo, e em quantas a célula estava abaixo da vizinha mais forte.
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

try:
    from scripts.closed_loop import perdas_celula as pc
except ModuleNotFoundError:                                   # chamado pelo caminho do arquivo
    import perdas_celula as pc  # type: ignore[no-redef]

NOME = re.compile(r"_(B\w+?)_seed(\d+)$")
ANTES_DA_PERDA = 11                                           # janelas de 0,2 s: os 2,2 s de N310 e T310


def potencias(janela):
    return {c["gnb"]: c["tx_power_dbm"] for c in janela["kpm"]["cells"]}


def motivos(janela):
    """{id do pedido: motivo}; na disputa, com a xApp que venceu."""
    return {r["action_id"]: r["reason"] + (f" para {r['winner'].split('-')[0]}" if r.get("winner") else "")
            for r in janela["decision"].get("rejections") or []}


def analisa(janelas):
    """(aumentos {(tipo, desfecho): pedidos}, perdas [{t_s, celula, ues, abaixo_da_vizinha, recusas}])."""
    aumentos, antes_do_corte, anterior = Counter(), {}, {}
    for w in janelas:
        pot, rec, aceitos = potencias(w), motivos(w), set(w["decision"].get("selected") or [])
        for g, p in pot.items():
            if p < anterior.get(g, p):
                antes_do_corte[g] = max(anterior[g], antes_do_corte.get(g, anterior[g]))
            elif p >= antes_do_corte.get(g, float("inf")):
                del antes_do_corte[g]
        for p in w["proposals"]:
            if p["parameter"] == "TX_POWER" and p["value"] > pot[p["gnb"]]:
                tipo = "volta" if p["value"] <= antes_do_corte.get(p["gnb"], float("-inf")) else "acima"
                aumentos[tipo, "aceito" if p["id"] in aceitos else rec.get(p["id"], "sem motivo")] += 1
        anterior = pot
    perdas = []
    for t, g, n in pc.analisa(janelas)[0]:
        i = next(k for k, w in enumerate(janelas) if w["t"] == t)
        recusas, abaixo = Counter(), 0
        for w in janelas[max(0, i - ANTES_DA_PERDA):i]:
            pot, rec = potencias(w), motivos(w)
            abaixo += pot[g] < max(p for c, p in pot.items() if c != g)
            recusas.update({rec[p["id"]] for p in w["proposals"] if p["parameter"] == "TX_POWER" and p["gnb"] == g
                            and p["value"] > pot[g] and p["id"] in rec})
        perdas.append({"t_s": t, "celula": g, "ues": n, "abaixo_da_vizinha": abaixo, "recusas": dict(recusas)})
    return aumentos, perdas


def resume(execucoes):
    """``execucoes``: {(braço, semente): janelas}."""
    out = defaultdict(lambda: {"execucoes": 0, "aumentos": defaultdict(dict), "perdas": []})
    soma = defaultdict(Counter)
    for (braco, semente), janelas in sorted(execucoes.items()):
        aumentos, perdas = analisa(janelas)
        soma[braco] += aumentos
        out[braco]["execucoes"] += 1
        out[braco]["perdas"] += [{"semente": semente, **p} for p in perdas]
    for braco, c in soma.items():
        for (tipo, desfecho), n in sorted(c.items()):
            out[braco]["aumentos"][tipo][desfecho] = n
    return {b: {**v, "aumentos": dict(v["aumentos"])} for b, v in out.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    dados = {}
    for run in sorted(set(a.execucoes)):
        m = NOME.search(Path(run).name)
        dados[m[1], int(m[2])] = pc.le(run)
    out = resume(dados)
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
