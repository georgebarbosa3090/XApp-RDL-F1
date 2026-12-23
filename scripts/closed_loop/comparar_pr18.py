#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Correções da RDL-N1 (B3TR) contra a RDL-N1 em uso (B3) e a prioridade fixa (B2), no RIC real (docs/preregistros/18).

    python scripts/closed_loop/comparar_pr18.py [--json saida.json] <execução> ...

As medidas e os vereditos por medida são os do pré-registro 17 (``comparar_n1_bracos``). Aqui mudam os braços, os
cenários, as sementes e as hipóteses, fixados antes das execuções. A diferença é sempre B3TR menos o outro braço.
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

from scripts.closed_loop import comparar_n1_bracos as n1  # noqa: E402
from scripts.closed_loop.comparar_s8 import eventos  # noqa: E402

NOVO, EM_USO, REGRA = "B3TR", "B3", "B2"
CENARIOS = ("S8", "S1", "S7", "S6", "S3", "S8C", "S8D", "S8B")
SEMENTES = {c: tuple(range(18401, 18411 if c == "S1" else 18406)) for c in CENARIOS}
MIN_COM_TRAVA = 3                                    # sementes do S1 em que a trava agiu no B3, para julgar a H18.2
# No S8 o B3 fica parado no segundo teto: sair dele já conta como uma reversão (35 -> 79 -> 40 %), que se tolera
REVERSOES_TOLERADAS_S8 = 1
NOME = re.compile(r"_(S\d[B-E]?)(?:x\d\d)?_(B2|B3TR|B3)_seed(\d+)$")
T_95 = {2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}    # graus de liberdade -> t


def correcoes(ev):
    """Quantas vezes cada correção agiu: conflitos diretos com o termo medido e retornos aceitos dentro da trava."""
    d = [e["decision"] for e in ev if e["event"] == "window_decision"]
    termos = [r.get("throughput_term") for w in d for r in w.get("resolutions") or []]
    return {"termo_medido": termos.count("measured"), "termo_original": termos.count("original"),
            "retornos_na_trava": sum(len(w.get("service_returns") or []) for w in d)}


def na_comparacao(nome: str) -> bool:
    """Deixa de fora a semente de validação (18400) e qualquer outra que não seja do desenho."""
    m = NOME.search(nome)
    return bool(m) and int(m[3]) in SEMENTES.get(m[1], ())


def analisa(run: Path):
    n1.NOME = NOME
    r = n1.analisa(run)
    if r["valida"]:
        r["correcoes"] = correcoes(eventos(run))
        if r["braco"] != NOVO and (r["correcoes"]["termo_medido"] or r["correcoes"]["retornos_na_trava"]):
            r.update(valida=False, problemas=["correção ativa num braço que não a tem"])
    return r


def compara(linhas, cenario, outro, medida, sementes=None):
    valor, regra = n1.MEDIDAS[medida]
    v = {(r["braco"], r["semente"]): valor(r) for r in linhas if r["valida"] and r["cenario"] == cenario}
    pedidas = SEMENTES[cenario] if sementes is None else sementes
    d = {s: round(v[NOVO, s] - v[outro, s], 4) for s in pedidas if (NOVO, s) in v and (outro, s) in v}
    if len(d) < len(pedidas) or len(d) < 3:
        return {"veredito": "incompleto", "diferencas": d}
    x = list(d.values())
    meia = T_95[len(x) - 1] * stdev(x) / math.sqrt(len(x))
    return {"veredito": regra(x), "diferencas": d, "media": round(mean(x), 4),
            "ic95": [round(mean(x) - meia, 4), round(mean(x) + meia, 4)]}


def decide(linhas):
    comp = {c: {m: {b: compara(linhas, c, b, m) for b in (EM_USO, REGRA)} for m in n1.MEDIDAS} for c in CENARIOS}

    def v(cenario, medida):
        return comp[cenario][medida][EM_USO]["veredito"]

    def simples(veredito):
        return "sem resposta" if veredito == "incompleto" else "confirmada" if veredito == "melhor" else "refutada"

    com_trava = sorted(r["semente"] for r in linhas if r["valida"] and (r["cenario"], r["braco"]) == ("S1", EM_USO)
                       and r["semente"] in SEMENTES["S1"] and r["recusas_por_motivo"].get("HYSTERESIS"))
    s1 = compara(linhas, "S1", EM_USO, "satisfacao", com_trava)
    completo = v("S1", "satisfacao") != "incompleto"
    h2 = simples(s1["veredito"]) if completo and len(com_trava) >= MIN_COM_TRAVA else "sem resposta"
    faltam = [c for c in CENARIOS if v(c, "satisfacao") == "incompleto"]
    def piora(c, m):
        tolerada = m == "reversoes" and c.startswith("S8") \
            and comp[c][m][EM_USO].get("media", 0) <= REVERSOES_TOLERADAS_S8
        return v(c, m) == "pior" and not tolerada

    pioram = {c: [m for m in n1.MEDIDAS if piora(c, m)] for c in CENARIOS}
    pioram = {c: m for c, m in pioram.items() if m}
    inseguros = sum(r["comandos_inseguros_na_captura"] for r in linhas if r["valida"] and r["braco"] == NOVO)
    h3 = "refutada" if pioram or inseguros else "sem resposta" if faltam else "confirmada"

    def adota(h, cenarios):
        ruim = inseguros or any(c in pioram for c in cenarios)
        if h == "sem resposta" or (not ruim and any(c in faltam for c in cenarios)):
            return "sem resposta"
        return "propor" if h == "confirmada" and not ruim else "manter o B3"
    h1 = simples(v("S8", "satisfacao"))
    return {"H18.1 (S8, termo de vazão)": h1,
            "H18.2 (S1, trava)": {"resultado": h2, "sementes_com_trava_no_B3": com_trava, "comparacao": s1},
            "H18.3 (nada piora e nenhum comando inseguro)": h3, "pioram": pioram, "comandos_inseguros_B3TR": inseguros,
            "termo de vazão medido": adota(h1, [c for c in CENARIOS if c.startswith("S8")]),
            "retorno na trava": adota(h2, [c for c in CENARIOS if not c.startswith("S8")]),
            "cenarios_incompletos": faltam, "comparacoes": comp}


def tabela(linhas, criterio):
    out = ["| Cenário | Medida | B2 | B3 | B3TR | contra B3 | contra B2 |", "| :-- | :-- | --: | --: | --: | :-- | :-- |"]
    for c in CENARIOS:
        for m, (valor, _) in n1.MEDIDAS.items():
            x = [[valor(r) for r in linhas if r["valida"] and (r["cenario"], r["braco"]) == (c, b)]
                 for b in (REGRA, EM_USO, NOVO)]
            comp = criterio["comparacoes"][c][m]
            out.append(f"| {c} | {m} | " + " | ".join(f"{mean(y):.3f}" if y else "–" for y in x) + " | " + " | ".join(
                comp[b]["veredito"] + (f" ({comp[b]['media']:+.3g})" if "media" in comp[b] else "")
                for b in (EM_USO, REGRA)) + " |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    execucoes = [Path(x) for x in a.execucoes if na_comparacao(Path(x).name)]
    linhas = sorted((analisa(x) for x in execucoes), key=lambda r: (r["cenario"], r["semente"], r["braco"]))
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
