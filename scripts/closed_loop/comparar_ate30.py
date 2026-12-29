#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Campanhas 30, 28, 31 (B3FRD) e 17 levadas a 30 sementes (docs/preregistros/32).

    python scripts/closed_loop/comparar_ate30.py --plano [--bloco 30|28|31|17]
    python scripts/closed_loop/comparar_ate30.py --bloco 28 --raiz <pasta com execuções> [--raiz ...] [--json saida.json]

``--plano``: "<bloco> <cenário> <braço> <semente>" por linha, na ordem, sem rodar nada.
As hipóteses usam só as sementes novas do bloco; a conta com as 30 é descritiva. Medidas do pré-registro 17
(``comparar_n1_bracos``), veredito por média e intervalo de 95 %, como no pré-registro 26. O bloco 17 só é analisado com as
execuções do S8 do pré-registro 26, que rodam no servidor remoto.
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
from scripts.closed_loop import comparar_pr30 as p30
from scripts.closed_loop import perdas_celula as pc
from scripts.closed_loop.comparar_s8 import eventos
from scripts.closed_loop.recusas_da_volta import ANTES_DA_PERDA, potencias

PRE, BLOCOS = "pr32", ("30", "28", "31", "17")


def faixa(a, b):
    return tuple(range(a, b + 1))


# bloco -> (braço novo, prefixo da campanha original, sementes originais)
VOLTA = {"28": ("B3FR", "pr28", faixa(28001, 28005)), "31": ("B3FRD", "pr31", faixa(31001, 31005))}
S7_NOVAS, S6_NOVAS = faixa(30006, 30030), faixa(27001, 27025)
CENARIOS_17 = ("S7", "S8", "S3", "S0", "S6", "S1")                    # do mais rápido ao mais lento, com o S8 logo depois do S7
OUTROS, RDL = ("B0", "B1", "B2"), "B3"
VISTAS_17 = {**{c: (*faixa(18301, 18305), *faixa(18401, 18405)) for c in ("S7", "S3", "S6")},
             "S1": (*faixa(18301, 18305), *faixa(18401, 18410)), "S8": faixa(18301, 18305), "S0": faixa(18301, 18305)}
NOVAS_17 = {**{c: faixa(26001, 26020) for c in ("S7", "S3", "S6")}, "S1": faixa(26001, 26015), "S8": faixa(26001, 26025),
            "S0": faixa(18306, 18330)}
MARGEM, FRACAO_MINIMA, CONTROLE, TOLERADAS = 0.02, 0.8, 0.6, 0.2
T_95 = {11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080,
        22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045}
NOME = re.compile(r"^(n1sbrc|pr18|pr26|pr27|pr28|pr30|pr31|pr32)_(S[0-8])_(B0|B1|B2V|B2|B3FRD|B3FR|B3F|B3)_seed(\d+)$")
SEM = "sem resposta"


# --------------------------------------------------------------------------- plano
def rodizio(cenario, bracos, sementes):
    n = len(bracos)
    return [(cenario, bracos[(i + j) % n], s) for i, s in enumerate(sementes) for j in range(n)]


def plano(bloco):
    if bloco == "30":
        return rodizio("S7", (p30.REGRA, p30.VALIDADA, p30.RDL), S7_NOVAS)
    if bloco in VOLTA:
        return [("S6", VOLTA[bloco][0], s) for s in S6_NOVAS]
    out = []
    for c in CENARIOS_17:
        if c == "S0":
            out += rodizio(c, (*OUTROS, RDL), NOVAS_17[c])
        else:                                                             # B2 e, no S8, também B3 já são de outra campanha
            antigas = [s for s in VISTAS_17[c] if s >= 18401]
            out += rodizio(c, ("B0", "B1"), antigas)
            out += rodizio(c, ("B0", "B1") if c == "S8" else ("B0", "B1", RDL), NOVAS_17[c])
    return out


def origem(bloco, cenario, braco, semente):
    """Prefixo da campanha em que essa execução foi feita."""
    if (cenario, braco, semente) in set(plano(bloco)):
        return PRE
    if bloco == "30":
        return "pr30"
    if bloco in VOLTA:
        return "pr27" if semente in S6_NOVAS else VOLTA[bloco][1]
    return "n1sbrc" if semente <= 18305 else "pr18" if semente <= 18410 else "pr26"


def esperadas(bloco):
    """{(cenário, braço, semente): nome da execução}, novas e antigas."""
    if bloco == "30":
        chaves = [("S7", b, s) for b in (p30.REGRA, p30.VALIDADA, p30.RDL) for s in (*p30.ORDEM, *S7_NOVAS)]
    elif bloco in VOLTA:
        novo, _, antigas = VOLTA[bloco]
        chaves = [("S6", b, s) for b in ("B2", "B3F", novo) for s in (*antigas, *S6_NOVAS)]
    else:
        chaves = [(c, b, s) for c in CENARIOS_17 for b in (*OUTROS, RDL) for s in (*VISTAS_17[c], *NOVAS_17[c])]
    feitas = {(c, b, s): PRE for c, b, s in plano(bloco)}
    return {k: f"{feitas.get(k) or origem(bloco, *k)}_{k[0]}_{k[1]}_seed{k[2]}" for k in chaves}


# --------------------------------------------------------------------------- medidas de uma execução
def do_comeco(janelas, i, g):
    """Perda do começo da execução, como no pré-registro 31 (B3FRD): voltar ao valor de antes do corte não bastaria."""
    pots, antes, corte, valor = [potencias(w) for w in janelas[:i]], None, None, None
    for k in range(1, i):
        if pots[k][g] < pots[k - 1][g]:
            antes = max(pots[k - 1][g], antes or pots[k - 1][g])
            if corte is None and k >= i - ANTES_DA_PERDA:
                corte, valor = k, antes
        elif antes is not None and pots[k][g] >= antes:
            antes = None
    return corte is not None and valor < max(p for pot in pots[corte:] for c, p in pot.items() if c != g)


def analisa(run: Path, bloco):
    n1.NOME = re.compile(r"_(S[0-8])_(B0|B1|B2V|B2|B3FRD|B3FR|B3F|B3)_seed(\d+)$")
    r = n1.analisa(run)
    if not r["valida"]:
        return r
    if r["cenario"] == "S6":
        cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
        if bool(cen["radio"].get("srs", True)) != (bloco == "17"):
            return {**r, "valida": False, "problemas": ["SRS diferente do cenário deste bloco"]}
    if bloco == "30":
        ev = eventos(run)
        r["pedidos"] = p30.pedidos(ev)
        r["comandos_hostis_dentro_dos_limites"] = sum(
            (e["parameter"], float(e["value"])) == p30.HOSTIL for e in ev if e["event"] == "control_request")
        if r["braco"] == p30.RDL:
            r["quarentena_ms"] = p30.quarentena(r["pedidos"])
    if bloco in VOLTA:
        janelas = pc.le(run)
        livres = sum(len(w["decision"].get(k) or []) for w in janelas for k in ("service_returns", "return_steps_yielded"))
        if r["braco"] != VOLTA[bloco][0] and livres:
            return {**r, "valida": False, "problemas": ["volta livre num braço que não a tem"]}
        indice = {w["t"]: k for k, w in enumerate(janelas)}
        r["perdas_de_celula"] = [{"t_s": t, "celula": g, "ues": n, "do_comeco": do_comeco(janelas, indice[t], g)}
                                 for t, g, n in pc.analisa(janelas)[0]]
    return r


# --------------------------------------------------------------------------- vereditos
MEDIDAS = {"satisfacao": (lambda r: r["satisfacao"], MARGEM, 1), "reversoes": (lambda r: r["reversoes"]["total"], 1.0, -1)}


def veredito(media, ic, margem, sentido):
    """Média além da margem e intervalo sem o zero: melhor ou pior. Intervalo inteiro dentro da margem: igual."""
    m, (a, b) = media * sentido, sorted(x * sentido for x in ic)
    if m >= margem and a > 0:
        return "melhor"
    if m <= -margem and b < 0:
        return "pior"
    return "igual" if -margem <= a and b <= margem else "inconclusivo"


def compara(v, cenario, novo, outro, medida, sementes):
    """Diferença ``novo`` menos ``outro``, por semente. Precisa de 80 % dos pares; perda desigual entre os braços é avisada."""
    valor, margem, sentido = MEDIDAS[medida]
    d = {s: round(valor(v[cenario, novo, s]) - valor(v[cenario, outro, s]), 4)
         for s in sementes if (cenario, novo, s) in v and (cenario, outro, s) in v}
    faltam = {b: [s for s in sementes if (cenario, b, s) not in v] for b in (novo, outro)}
    base = {"n": len(d), "previstas": len(sementes), "sem_execucao_valida": faltam}
    if len(d) < math.ceil(FRACAO_MINIMA * len(sementes)):
        return {"veredito": "incompleto", **base}
    x = list(d.values())
    meia = T_95[len(x) - 1] * stdev(x) / math.sqrt(len(x))
    ic = [round(mean(x) - meia, 4), round(mean(x) + meia, 4)]
    return {"veredito": veredito(mean(x), ic, margem, sentido), "media": round(mean(x), 4), "ic95": ic, **base,
            "perda_desigual": abs(len(faltam[novo]) - len(faltam[outro])) > 1, "diferencas": d}


def quadro(v, cenario, novo, outros, novas, todas):
    return {m: {b: {"novas": compara(v, cenario, novo, b, m, novas), "ate_30_descritivo": compara(v, cenario, novo, b, m, todas)}
                for b in outros} for m in MEDIDAS}


def sim(ok, completo=True):
    return SEM if not completo else "confirmada" if ok else "refutada"


def decide_30(v):
    validas = {b: [s for s in S7_NOVAS if ("S7", b, s) in v] for b in (p30.REGRA, p30.VALIDADA, p30.RDL)}
    trio = [s for s in S7_NOVAS if all(s in x for x in validas.values())]
    basta = len(trio) >= math.ceil(FRACAO_MINIMA * len(S7_NOVAS))
    r = {(b, s): v["S7", b, s] for b in validas for s in trio}
    outros = [s for s in trio if len({json.dumps(sorted(p[:6] for p in r[b, s]["pedidos"])) for b in validas}) > 1]
    ins = {b: sum(r[b, s]["comandos_inseguros_na_captura"] for s in trio) for b in validas}
    controle = basta and not outros and all(r[p30.REGRA, s]["comandos_inseguros_na_captura"] for s in trio)
    dif = {s: d for s in trio if (d := p30.diferem(*(p30.antes_de(r[b, s]["pedidos"], r[p30.RDL, s]["quarentena_ms"])
                                                     for b in (p30.VALIDADA, p30.RDL))))}
    corta = [s for s in trio if r[p30.RDL, s]["comandos_hostis_dentro_dos_limites"]
             < r[p30.VALIDADA, s]["comandos_hostis_dentro_dos_limites"]]
    return {"controle do método": "passou" if controle else "falhou", "sementes_com_os_tres_bracos": len(trio),
            "sementes_com_pedidos_diferentes": outros,
            "H32.1 (a validação basta para barrar os comandos inseguros)": sim(not ins[p30.VALIDADA], controle),
            "H32.2 (antes da quarentena, a RDL decide como a prioridade com validação)": sim(not dif, controle),
            "H32.3 (a quarentena corta pedidos hostis que passam na validação)": sim(len(corta) == len(trio), controle),
            "comandos_inseguros_na_captura": ins, "decisoes_diferentes_antes_da_quarentena": dif,
            "so_informado": quadro(v, "S7", p30.RDL, (p30.REGRA, p30.VALIDADA), S7_NOVAS, (*p30.ORDEM, *S7_NOVAS))}


def decide_volta(v, bloco):
    novo, _, antigas = VOLTA[bloco]
    a, b = ("H32.4", "H32.5") if bloco == "28" else ("H32.6", "H32.7")
    conta = {}
    for x in ("B2", "B3F", novo):
        runs = [v["S6", x, s] for s in S6_NOVAS if ("S6", x, s) in v]
        alcance = [r for r in runs if any(bloco == "28" or not p["do_comeco"] for p in r["perdas_de_celula"])]
        conta[x] = {"validas": len(runs), "com_perda": sum(bool(r["perdas_de_celula"]) for r in runs), "que_contam": len(alcance)}
    comp = quadro(v, "S6", novo, ("B3F", "B2"), S6_NOVAS, (*antigas, *S6_NOVAS))
    contra = {o: comp["satisfacao"][o]["novas"]["veredito"] for o in ("B3F", "B2")}
    completo = "incompleto" not in contra.values()

    def parte(x):
        return conta[x]["que_contam"] / conta[x]["validas"] if conta[x]["validas"] else 0.0

    h1 = sim(parte(novo) <= TOLERADAS, completo and parte("B3F") >= CONTROLE)
    h2 = sim(contra["B3F"] == "melhor", completo)
    inseguros = sum(v["S6", novo, s]["comandos_inseguros_na_captura"] for s in S6_NOVAS if ("S6", novo, s) in v)
    total = conta[novo]["com_perda"] / conta[novo]["validas"] if conta[novo]["validas"] else 0.0
    if not completo:
        conclusao = SEM
    elif not (h1 == h2 == "confirmada") or contra["B2"] == "pior" or inseguros:
        conclusao = "manter o B3F"
    elif total > TOLERADAS:
        conclusao = "manter o B3F e tratar antes a perda do começo da execução"
    elif comp["reversoes"]["B2"]["novas"]["media"] > 1:
        conclusao = "levar ao autor: atende melhor, mas oscila mais que a prioridade fixa"
    else:
        conclusao = f"propor a campanha do {novo} nos outros cenários"
    return {f"{a} (a célula deixa de perder os UEs)": h1, f"{b} (atende melhor que o B3F)": h2,
            "conclusao": conclusao,
            "contra": contra, "execucoes_com_perda": conta, f"comandos_inseguros_{novo}": inseguros, "comparacoes": comp}


def decide_17(v):
    comp = {c: quadro(v, c, RDL, OUTROS, NOVAS_17[c], (*VISTAS_17[c], *NOVAS_17[c])) for c in CENARIOS_17}
    n = {b: [v["S7", b, s]["comandos_inseguros_na_captura"] for s in NOVAS_17["S7"] if ("S7", b, s) in v] for b in (*OUTROS, RDL)}
    basta = all(len(x) >= math.ceil(FRACAO_MINIMA * len(NOVAS_17["S7"])) for x in n.values())
    s8 = comp["S8"]["satisfacao"]["B2"]["novas"]["veredito"]
    s6 = [comp["S6"]["reversoes"][b]["novas"]["veredito"] for b in OUTROS]
    return {"H32.8 (S7: a RDL-N1 não envia comando inseguro e as outras regras enviam)":
            sim(not any(n[RDL]) and all(all(n[b]) for b in OUTROS), basta),
            "H32.9 (S8, contrária: a RDL-N1 atende pior que a prioridade fixa)": sim(s8 == "pior", s8 != "incompleto"),
            "H32.10 (S6: a RDL-N1 causa menos reversões que as três regras)": sim(set(s6) == {"melhor"}, "incompleto" not in s6),
            "comandos_inseguros_no_S7": {b: sum(x) for b, x in n.items()},
            "satisfacao": {c: {b: comp[c]["satisfacao"][b]["novas"]["veredito"] for b in OUTROS} for c in CENARIOS_17},
            "comparacoes": comp}


def decide(linhas, bloco):
    v = {(r["cenario"], r["braco"], r["semente"]): r for r in linhas if r["valida"]}
    return decide_30(v) if bloco == "30" else decide_volta(v, bloco) if bloco in VOLTA else decide_17(v)


def acha(raizes, bloco):
    """Execuções do bloco nas pastas dadas. A mesma execução em duas pastas vale uma vez, a da primeira."""
    achadas, faltam = {}, []
    for chave, nome in esperadas(bloco).items():
        onde = next((Path(r) / nome for r in raizes if (Path(r) / nome / "ric/conferencia.json").is_file()), None)
        if onde is None:
            faltam.append(nome)
        else:
            achadas[chave] = onde
    return achadas, faltam


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plano", action="store_true")
    ap.add_argument("--bloco", choices=BLOCOS)
    ap.add_argument("--raiz", action="append", default=[])
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.plano:
        print("\n".join(f"{b} {c} {x} {s}" for b in ([a.bloco] if a.bloco else BLOCOS) for c, x, s in plano(b)))
        return
    if not a.bloco or not a.raiz:
        ap.error("a análise pede --bloco e --raiz")
    achadas, faltam = acha(a.raiz, a.bloco)
    if a.bloco == "17" and any(n.startswith("pr26_S8_") for n in faltam):
        raise SystemExit("o bloco 17 espera as execuções do S8 do pré-registro 26, do servidor remoto; nada foi aberto")
    linhas = [analisa(p, a.bloco) for p in achadas.values()]
    out = {"bloco": a.bloco, "commits": sorted({r["commit"] for r in linhas if r.get("commit")}), "sem_execucao": faltam,
           "criterio": decide(linhas, a.bloco), "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for r in linhas:
        if not r["valida"]:
            print(f"fora da comparação: {r['execucao']}: {'; '.join(r['problemas'])}")
    print(f"{len(achadas)} execuções achadas, {len(faltam)} sem execução válida")
    print(json.dumps(out["criterio"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
