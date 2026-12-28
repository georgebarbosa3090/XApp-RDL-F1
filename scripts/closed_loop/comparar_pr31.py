#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""S6 com a volta da potência livre da trava e da disputa: B3FRD contra B3F e B2 (docs/preregistros/31).

    python scripts/closed_loop/comparar_pr31.py --plano
    python scripts/closed_loop/comparar_pr31.py [--json saida.json] <execução> ...

``--plano``: as 15 execuções na ordem, "<cenário> <braço> <semente>" por linha, sem rodar nada.
Medidas e vereditos do pré-registro 17; perdas de célula de ``perdas_celula.py``. A diferença é sempre B3FRD menos o outro.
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
from scripts.closed_loop import perdas_celula as pc
from scripts.closed_loop.recusas_da_volta import ANTES_DA_PERDA, potencias

NOVO, ATUAL, REGRA, CENARIO = "B3FRD", "B3F", "B2", "S6"
BRACOS, SEMENTES = (REGRA, ATUAL, NOVO), range(31001, 31006)
CONTROLE, TOLERADAS, REVERSOES_TOLERADAS = 3, 1, 1       # B3F com perda em 3 ou mais; B3FRD com perda em 1 no máximo
NOME = re.compile(r"_(S6)_(B2|B3FRD|B3F)_seed(\d+)$")


def plano():
    """Os três braços em cada semente, começando por um diferente a cada uma."""
    return [(CENARIO, BRACOS[(i + j) % 3], s) for i, s in enumerate(SEMENTES) for j in range(3)]


def da_campanha(nome):
    m = NOME.search(nome)
    return nome.startswith("pr31_") and bool(m) and int(m[3]) in SEMENTES


def do_comeco(janelas, i, g):
    """A perda da célula ``g`` na janela ``i`` está fora do que a volta livre promete?

    Sim, se nos 2,2 s anteriores houve corte e o valor de antes dele já era menor que o da vizinha mais forte: voltar a esse
    valor não basta. Acontece quando as células partem de 7 dBm. Sem corte nos 2,2 s, a perda conta contra o braço."""
    pots, antes, corte = [potencias(w) for w in janelas[:i]], None, None
    for k in range(1, i):
        if pots[k][g] < pots[k - 1][g]:
            antes = max(pots[k - 1][g], antes or pots[k - 1][g])
            if corte is None and k >= i - ANTES_DA_PERDA:
                corte, valor = k, antes
        elif antes is not None and pots[k][g] >= antes:
            antes = None
    return corte is not None and valor < max(p for pot in pots[corte:] for c, p in pot.items() if c != g)


def analisa(run: Path):
    n1.NOME = NOME
    r = n1.analisa(run)
    if not r["valida"]:
        return r
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    if cen["radio"].get("srs", True):
        return {**r, "valida": False, "problemas": ["SRS ligado: não é o cenário deste pré-registro"]}
    janelas = pc.le(run)
    livres = sum(len(w["decision"].get("service_returns") or []) for w in janelas)
    fora_da_disputa = sum(len(w["decision"].get("return_steps_yielded") or []) for w in janelas)
    if r["braco"] != NOVO and (livres or fora_da_disputa):
        return {**r, "valida": False, "problemas": ["volta livre num braço que não a tem"]}
    perdas, quedas, _ = pc.analisa(janelas)
    indice = {w["t"]: k for k, w in enumerate(janelas)}
    return {**r, "perdas_de_celula": [{"t_s": t, "celula": g, "ues": n, "do_comeco": do_comeco(janelas, indice[t], g)}
                                      for t, g, n in perdas],
            "voltas_s": [v for v, _ in quedas], "voltas_dentro_de_1_s": livres, "passos_fora_da_disputa": fora_da_disputa}


def compara(v, outro, medida):
    valor, regra = n1.MEDIDAS[medida]
    d = {s: round(valor(v[NOVO, s]) - valor(v[outro, s]), 4) for s in SEMENTES if (NOVO, s) in v and (outro, s) in v}
    if len(d) < len(SEMENTES):
        return {"veredito": "incompleto", "diferencas": d}
    x = list(d.values())
    meia = n1.T_95_4GL * stdev(x) / math.sqrt(len(x))
    return {"veredito": regra(x), "diferencas": d, "media": round(mean(x), 4),
            "ic95": [round(mean(x) - meia, 4), round(mean(x) + meia, 4)]}


def decide(linhas):
    v = {(r["braco"], r["semente"]): r for r in linhas if r["valida"]}
    completo = all((b, s) in v for b in BRACOS for s in SEMENTES)
    todas = {b: sum(bool(r["perdas_de_celula"]) for (x, _), r in v.items() if x == b) for b in BRACOS}
    no_alcance = {b: sum(any(not p["do_comeco"] for p in r["perdas_de_celula"]) for (x, _), r in v.items() if x == b)
                  for b in BRACOS}
    comp = {m: {b: compara(v, b, m) for b in (ATUAL, REGRA)} for m in n1.MEDIDAS}
    inseguros = sum(r["comandos_inseguros_na_captura"] for (b, _), r in v.items() if b == NOVO)
    contra_atual = comp["satisfacao"][ATUAL]["veredito"]
    h1 = h2 = "sem resposta"
    if completo and no_alcance[ATUAL] >= CONTROLE:
        h1 = "confirmada" if no_alcance[NOVO] <= TOLERADAS else "refutada"
    if completo:
        h2 = "confirmada" if contra_atual == "melhor" else "refutada"
    pior = comp["satisfacao"][REGRA]["veredito"] == "pior"
    h3 = "refutada" if inseguros or pior else "confirmada" if completo else "sem resposta"
    if not completo:
        conclusao = "sem resposta: falta execução válida"
    elif h1 != "confirmada" or h3 != "confirmada" or contra_atual == "pior":
        conclusao = "manter o B3F"
    elif todas[NOVO] > TOLERADAS:
        conclusao = "manter o B3F e tratar antes a perda do começo da execução"
    elif comp["reversoes"][REGRA]["media"] > REVERSOES_TOLERADAS:
        conclusao = "levar ao autor: a célula não perde os UEs, mas a RDL oscila mais que a prioridade estática"
    elif h2 == "confirmada":
        conclusao = "propor a campanha do B3FRD nos outros cenários"
    else:
        conclusao = "propor mais sementes no S6, para medir o ganho"
    return {"H31.1 (a célula deixa de perder os UEs, fora do começo da execução)": h1, "H31.2 (atende melhor que o B3F)": h2,
            "H31.3 (não atende pior que o B2 e nenhum comando inseguro)": h3, "conclusao": conclusao,
            "execucoes_com_perda": todas, "execucoes_com_perda_no_alcance": no_alcance,
            "comandos_inseguros_B3FRD": inseguros, "comparacoes": comp}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="*")
    ap.add_argument("--plano", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.plano:
        print("\n".join(f"{c} {b} {s}" for c, b, s in plano()))
        return
    linhas = sorted((analisa(Path(x)) for x in a.execucoes if da_campanha(Path(x).name)), key=lambda r: (r["semente"], r["braco"]))
    if not linhas:
        ap.error("nenhuma execução da campanha")
    out = {"commits": sorted({r["commit"] for r in linhas if r.get("commit")}), "criterio": decide(linhas), "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in linhas:
        if not r["valida"]:
            print(f"fora da comparação: {r['execucao']}: {'; '.join(r['problemas'])}")
    if len(out["commits"]) > 1:
        print(f"ATENÇÃO: execuções de commits diferentes: {', '.join(out['commits'])}")
    print(json.dumps(out["criterio"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
