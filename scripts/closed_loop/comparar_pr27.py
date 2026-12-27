#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""S6 com o SRS desligado: regra de SLA ajustada à rede (B3F) contra a prioridade estática (B2) (docs/preregistros/27).

    python scripts/closed_loop/comparar_pr27.py --plano
    python scripts/closed_loop/comparar_pr27.py --refeitas refeitas.json --falhas <pasta runs_failed> [--json saida.json] <execução> ...

``--plano``: as 60 execuções na ordem, "<cenário> <braço> <semente>" por linha, sem rodar nada.
``--refeitas``: saída de ``refazer_b3f.py --braco B3`` sobre as execuções do B3F.
Medidas do pré-registro 17 e vereditos do 26. A diferença é sempre B3F menos B2, por semente.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import comparar_pr26 as p26

NOVO, REGRA, CENARIO = "B3F", "B2", "S6"
SEMENTES = range(27001, 27031)
NOME = re.compile(r"^pr27_S6_(B2|B3F)_seed(\d+)(?:_t\d+_\d+)?$")
ERRO = re.compile(r'msg="([^"]*)"')                                   # erro fatal do ns-3


def plano():
    """Braços alternados: as sementes ímpares começam pelo B2, as pares pelo B3F."""
    return [(CENARIO, b, s) for s in SEMENTES for b in ((REGRA, NOVO) if s % 2 else (NOVO, REGRA))]


def da_campanha(nome):
    m = NOME.match(nome)
    return bool(m) and int(m[2]) in SEMENTES


def analisa(run: Path):
    r = p26.analisa(run)
    cen = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8")) if r["valida"] else None
    if cen and cen["radio"].get("srs", True):
        r.update(valida=False, problemas=["SRS ligado: não é o cenário deste pré-registro"])
    return r


def aborto(falha: Path):
    """Mensagem do erro fatal do ns-3, se a RDL já tinha decidido mais de uma janela. Quebra ao encerrar não conta (None)."""
    try:
        janelas = json.loads((falha / "ric/conferencia.json").read_text(encoding="utf-8")).get("janelas") or 0
        m = ERRO.search((falha / "logs/stdout.log").read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None
    return m[1] if m and janelas > 1 else None


def decide(linhas, refeitas, abortos):
    v = {(r["braco"], r["semente"]): r for r in linhas if r["valida"]}
    pares = [s for s in SEMENTES if (NOVO, s) in v and (REGRA, s) in v]
    comp = {m: p26.resume({s: round(f(v[NOVO, s]) - f(v[REGRA, s]), 4) for s in pares}, len(SEMENTES))
            for m, f in p26.MEDIDAS.items()}
    sat = comp["satisfacao"]["veredito"]
    completo = len(pares) == len(SEMENTES)
    ref = [r for r in refeitas if r["cenario"] == CENARIO and r["semente"] in SEMENTES]
    mudam = sorted(r["execucao"] for r in ref if r["repete_o_gravado"] and r["janelas_com_outra_decisao"])
    todas = {r["semente"] for r in ref if r["repete_o_gravado"]} == set(SEMENTES)
    return {
        "H27.1 (sem SRS, o S6 não aborta no meio)": "refutada" if abortos else "confirmada" if completo else "sem resposta",
        "H27.2 (não atende pior que a prioridade estática)": {
            "melhor": "confirmada", "igual": "confirmada", "pior": "refutada", "inconclusivo": "inconclusiva"}.get(sat, "sem resposta"),
        "H27.3 (saber o estado da rede não muda a decisão)": "refutada" if mudam else "confirmada" if todas else "sem resposta",
        "comparacoes": comp, "abortos_do_simulador": abortos, "execucoes_que_mudam": mudam,
        "comandos_inseguros_B3F": sum(r["comandos_inseguros_na_captura"] for (b, _), r in v.items() if b == NOVO)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="*")
    ap.add_argument("--plano", action="store_true")
    ap.add_argument("--refeitas")
    ap.add_argument("--falhas")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.plano:
        print("\n".join(f"{c} {b} {s}" for c, b, s in plano()))
        return
    if not (a.execucoes and a.refeitas and a.falhas):
        ap.error("a análise pede as execuções, --refeitas e --falhas")
    if not Path(a.falhas).is_dir():
        ap.error(f"pasta não encontrada: {a.falhas}")
    linhas = sorted((analisa(Path(x)) for x in a.execucoes if da_campanha(Path(x).name)), key=lambda r: (r["semente"], r["braco"]))
    abortos = {f.name: m for f in sorted(Path(a.falhas).iterdir()) if da_campanha(f.name) and (m := aborto(f))}
    out = {"commits": sorted({r["commit"] for r in linhas if r.get("commit")}),
           "criterio": decide(linhas, json.loads(Path(a.refeitas).read_text(encoding="utf-8")), abortos), "execucoes": linhas}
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
