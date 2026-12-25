#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""RDL-N1 com o termo de SLA medido por fatia (B3F) contra a em uso (B3) e a prioridade fixa (B2) (docs/preregistros/22).

    python scripts/closed_loop/comparar_pr22.py [--json saida.json] <execução> ...

Medidas e vereditos por medida: os do pré-registro 17 (``comparar_n1_bracos``). Braços, cargas, sementes e hipóteses
foram fixados antes das execuções. A diferença é sempre B3F menos o outro braço, por semente.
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
from scripts.closed_loop.comparar_s8 import eventos

NOVO, EM_USO, REGRA = "B3F", "B3", "B2"
CARGAS = ("S8", "S8E", "S8C", "S8D", "S8B")                        # ordem de execução
SEMENTES = tuple(range(18501, 18506))
REVERSOES_TOLERADAS = 1                                             # sair do teto ruim já conta uma (35 -> 79 -> 40 %)
PERDIDAS = ("S8", "S8B")                                            # onde o B3 perdeu do B2 no pré-registro 18
NOME = re.compile(r"_(S8[B-E]?)(?:x\d\d)?_(B2|B3F|B3)_seed(\d+)$")


def termos(ev):
    """Conflitos diretos decididos com o termo de SLA medido e com o original; vazio de registro no B2 e no B3."""
    t = [r.get("sla_term") for e in ev if e["event"] == "window_decision" for r in e["decision"].get("resolutions") or []]
    return {"sla_medido": t.count("measured"), "sla_original": t.count("original")}


def na_comparacao(nome):
    m = NOME.search(nome)
    return bool(m) and int(m[3]) in SEMENTES


def analisa(run: Path):
    n1.NOME = NOME
    r = n1.analisa(run)
    if r["valida"]:
        r["termos"] = termos(eventos(run))
        if r["braco"] != NOVO and any(r["termos"].values()):
            r.update(valida=False, problemas=["termo medido ativo num braço que não o tem"])
    return r


def compara(linhas, carga, outro, medida):
    valor, regra = n1.MEDIDAS[medida]
    v = {(r["braco"], r["semente"]): valor(r) for r in linhas if r["valida"] and r["cenario"] == carga}
    d = {s: round(v[NOVO, s] - v[outro, s], 4) for s in SEMENTES if (NOVO, s) in v and (outro, s) in v}
    if len(d) < len(SEMENTES):
        return {"veredito": "incompleto", "diferencas": d}
    x = list(d.values())
    meia = n1.T_95_4GL * stdev(x) / math.sqrt(len(x))
    return {"veredito": regra(x), "diferencas": d, "media": round(mean(x), 4),
            "ic95": [round(mean(x) - meia, 4), round(mean(x) + meia, 4)]}


def decide(linhas):
    comp = {c: {m: {b: compara(linhas, c, b, m) for b in (EM_USO, REGRA)} for m in n1.MEDIDAS} for c in CARGAS}

    def v(carga, medida, outro=EM_USO):
        return comp[carga][medida][outro]["veredito"]

    def melhora(carga):
        x = v(carga, "satisfacao")
        return "sem resposta" if x == "incompleto" else "confirmada" if x == "melhor" else "refutada"

    def ruim(carga, medida):
        # "misto" na satisfação também reprova: alguma semente perdeu mais que a margem
        x = v(carga, medida)
        if medida == "reversoes":
            return x == "pior" and comp[carga][medida][EM_USO]["media"] > REVERSOES_TOLERADAS
        return x in ("pior", "misto")

    pioram = {c: [m for m in n1.MEDIDAS if ruim(c, m)] for c in CARGAS}
    pioram = {c: m for c, m in pioram.items() if m}
    inseguros = sum(r["comandos_inseguros_na_captura"] for r in linhas if r["valida"] and r["braco"] == NOVO)
    faltam = [c for c in CARGAS if any(v(c, "satisfacao", b) == "incompleto" for b in (EM_USO, REGRA))]
    h1, h2 = melhora("S8"), melhora("S8E")
    h3 = "refutada" if pioram or inseguros else "sem resposta" if faltam else "confirmada"
    contra_b2 = [v(c, "satisfacao", REGRA) for c in PERDIDAS]
    h4 = "sem resposta" if "incompleto" in contra_b2 else \
        "confirmada" if all(x in ("igual", "melhor") for x in contra_b2) else "refutada"
    h = (h1, h2, h3)
    decisao = "manter o B3" if "refutada" in h else "sem resposta" if "sem resposta" in h else "propor o termo medido"
    return {"H22.1 (S8, melhor que o B3)": h1, "H22.2 (S8E, carga nova, melhor que o B3)": h2,
            "H22.3 (nada piora e nenhum comando inseguro)": h3, "H22.4 (S8 e S8B, não perde do B2)": h4,
            "decisao": decisao, "pioram": pioram, "comandos_inseguros_B3F": inseguros, "cargas_incompletas": faltam,
            "comparacoes": comp}


def tabela(linhas, criterio):
    out = ["| Carga | Medida | B2 | B3 | B3F | contra B3 | contra B2 |", "| :-- | :-- | --: | --: | --: | :-- | :-- |"]
    for c in CARGAS:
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
    linhas = sorted((analisa(Path(x)) for x in a.execucoes if na_comparacao(Path(x).name)),
                    key=lambda r: (r["cenario"], r["semente"], r["braco"]))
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
