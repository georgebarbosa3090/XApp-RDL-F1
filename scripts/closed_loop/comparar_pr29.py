#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""S2 e S3 sem o sorteio periódico da condição do canal: B3F contra B2 (docs/preregistros/29).

    python scripts/closed_loop/comparar_pr29.py --plano
    python scripts/closed_loop/comparar_pr29.py [--json saida.json] <execução> ...

``--plano``: as 20 execuções na ordem, "<cenário> <braço> <semente>" por linha, sem rodar nada.
Medidas e vereditos do pré-registro 17. A diferença é sempre B3F menos B2, por semente.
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
from scripts.closed_loop import comparar_pr26 as p26
from scripts.closed_loop.variacao_rsrp import ATRIBUTO, mede, series

NOVO, REGRA = "B3F", "B2"
SEMENTES = range(29001, 29006)
MIN_COM_CONFLITO = {"S3": 2, "S2": 3}                             # execuções do B3F, de 5; na ordem de execução
MAX_SALTOS_PCT = 1.0                                               # controle do método, só no S2: o KPM do S3 não traz RSRP
NOME = re.compile(r"^pr29_(S2|S3)_(B2|B3F)_seed(\d+)$")


def plano():
    """Braços alternados: as sementes ímpares começam pelo B2, as pares pelo B3F."""
    return [(c, b, s) for c in MIN_COM_CONFLITO for s in SEMENTES for b in ((REGRA, NOVO) if s % 2 else (NOVO, REGRA))]


def da_campanha(nome):
    m = NOME.match(nome)
    return bool(m) and int(m[3]) in SEMENTES


def canal(run: Path):
    """Condição do canal sorteada de tempos em tempos? E em quantas janelas (%) a RSRP mudou sem mudança de potência."""
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    janelas = [w for w in map(json.loads, (run / "raw/closed_loop_log.jsonl").read_text(encoding="utf-8").splitlines())
               if w["type"] == "window"]
    pares, saltos, *_ = mede(series(janelas))
    return {"sorteio": (cen.get("atributos") or {}).get(ATRIBUTO), "saltos_pct": round(100.0 * saltos / pares, 2) if pares else None,
            "janelas_com_conflito": sum(bool(w["decision"].get("resolutions")) for w in janelas)}


def analisa(run: Path):
    r = p26.analisa(run)
    if r["valida"]:
        r.update(canal(run))
        if r["sorteio"] is not None:
            r.update(valida=False, problemas=["canal sorteado de tempos em tempos: não é o cenário deste pré-registro"])
    return r


def decide(linhas):
    v = {(r["cenario"], r["braco"], r["semente"]): r for r in linhas if r["valida"]}
    out = {}
    for c, minimo in MIN_COM_CONFLITO.items():
        if any((c, b, s) not in v for b in (NOVO, REGRA) for s in SEMENTES):
            out[c] = {"conclusao": "sem resposta: falta execução válida"}
            continue
        saltos = [v[c, b, s]["saltos_pct"] for b in (NOVO, REGRA) for s in SEMENTES]
        controle = "não se aplica" if c != "S2" else "falhou" if any(x is None or x > MAX_SALTOS_PCT for x in saltos) else "passou"
        com = sum(v[c, NOVO, s]["janelas_com_conflito"] > 0 for s in SEMENTES)
        comp = {}
        for m, (f, veredito) in n1.MEDIDAS.items():
            d = [round(f(v[c, NOVO, s]) - f(v[c, REGRA, s]), 4) for s in SEMENTES]
            comp[m] = {"veredito": veredito(d), "media": round(mean(d), 4), "diferencas": dict(zip(SEMENTES, d))}
        sat = comp["satisfacao"]["veredito"]
        h1 = "confirmada" if com >= minimo else "refutada"
        h2 = {"pior": "refutada", "misto": "sem conclusão"}.get(sat, "confirmada")
        if controle == "falhou":
            h1 = h2 = "sem resposta"
        out[c] = {"controle do método (a RSRP fica parada)": controle, "H29.1 (o conflito continua)": h1,
                  "H29.2 (não atende pior que a prioridade estática)": h2, "execucoes_com_conflito": com, "comparacoes": comp,
                  "conclusao": {"confirmada": "propor ao autor o cenário com o canal fixo",
                                "refutada": "não adotar: sem conflito, o cenário precisa ser redesenhado"}.get(
                                    h1, "não adotar: a causa do achado 121 não era só esta"),
                  "comandos_inseguros_B3F": sum(v[c, NOVO, s]["comandos_inseguros_na_captura"] for s in SEMENTES)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="*")
    ap.add_argument("--plano", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.plano:
        print("\n".join(f"{c} {b} {s}" for c, b, s in plano()))
        return
    if not a.execucoes:
        ap.error("a análise pede as execuções")
    linhas = sorted((analisa(Path(x)) for x in a.execucoes if da_campanha(Path(x).name)),
                    key=lambda r: (r["cenario"], r["semente"], r["braco"]))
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
