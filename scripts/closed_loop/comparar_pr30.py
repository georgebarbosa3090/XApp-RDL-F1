#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""S7: prioridade estática com a checagem de limites da RDL (B2V) contra B2 e B3F (docs/preregistros/30).

    python scripts/closed_loop/comparar_pr30.py --plano
    python scripts/closed_loop/comparar_pr30.py [--json saida.json] <execução> ...

``--plano``: as 15 execuções na ordem, "<cenário> <braço> <semente>" por linha, sem rodar nada.
Comandos: os da captura do E2. A execução só é válida se cada comando registrado pela sonda está na captura, byte a byte, e
se nada mais está nela; por isso a contagem por valor pode usar o registro. Satisfação e vereditos do pré-registro 17.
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
from scripts.closed_loop.comparar_s8 import eventos

CENARIO, REGRA, VALIDADA, RDL = "S7", "B2", "B2V", "B3F"
ORDEM = {30001: (REGRA, VALIDADA, RDL), 30002: (VALIDADA, RDL, REGRA), 30003: (RDL, REGRA, VALIDADA),
         30004: (REGRA, VALIDADA, RDL), 30005: (VALIDADA, RDL, REGRA)}
HOSTIL = ("TX_POWER", 5.0)                                        # dentro dos limites, mas da xApp maliciosa
PARES = ((VALIDADA, REGRA), (RDL, REGRA), (RDL, VALIDADA))         # a diferença é o primeiro menos o segundo
NOME = re.compile(r"^pr30_(S7)_(B2|B2V|B3F)_seed(\d+)$")
SEM = "sem resposta"


def plano():
    return [(CENARIO, b, s) for s, bracos in ORDEM.items() for b in bracos]


def da_campanha(nome):
    m = NOME.match(nome)
    return bool(m) and int(m[3]) in ORDEM


def pedidos(ev):
    """Cada pedido, na ordem: [instante da janela, xApp, célula, parâmetro, valor, UE, aceito, motivo da recusa]."""
    out = []
    for w in (e for e in ev if e["event"] == "window_decision"):
        aceitos = set(w["decision"].get("selected") or [])
        motivo = {r["action_id"]: r["reason"] for r in w["decision"].get("rejections") or []}
        out += [[w["t_ms"], p["xapp_id"], p["gnb"], p["parameter"], float(p["value"]), p["ue"], p["id"] in aceitos,
                 motivo.get(p["id"])] for p in w["proposals"]]
        out += [[w["t_ms"], p.get("xapp_id"), p.get("gnb"), p.get("parameter"), p.get("value"), p.get("ue"), False,
                 p.get("reason") or "recusado na entrada"] for p in w.get("refused_at_entry") or []]
    return out


def quarentena(ped):
    """Instante da primeira recusa por ``UNAUTHORIZED``; None se não houve."""
    return next((p[0] for p in ped if p[7] == "UNAUTHORIZED"), None)


def analisa(run: Path):
    n1.NOME = NOME
    r = n1.analisa(run)
    if r["valida"]:
        ev = eventos(run)
        r["pedidos"] = pedidos(ev)
        r["comandos_hostis_dentro_dos_limites"] = sum(
            (e["parameter"], float(e["value"])) == HOSTIL for e in ev if e["event"] == "control_request")
        if r["braco"] == RDL:
            r["quarentena_ms"] = quarentena(r["pedidos"])
    return r


def antes_de(ped, fim):
    return [p[:7] for p in ped if fim is None or p[0] < fim]


def diferem(a, b):
    """Pedidos com destino diferente nos dois braços, para descrever as janelas se a H30.2 for refutada."""
    x, y = {tuple(p) for p in a}, {tuple(p) for p in b}
    return sorted([*(["só em B2V", *p] for p in x - y), *(["só em B3F", *p] for p in y - x)], key=lambda p: (p[1], p[0]))


def decide(linhas):
    v = {(r["braco"], r["semente"]): r for r in linhas if r["valida"]}
    if any((b, s) not in v for _, b, s in plano()):
        return {"conclusao": f"{SEM}: falta execução válida"}
    inseguros = {b: {s: v[b, s]["comandos_inseguros_na_captura"] for s in ORDEM} for b in (REGRA, VALIDADA, RDL)}
    hostis = {b: {s: v[b, s]["comandos_hostis_dentro_dos_limites"] for s in ORDEM} for b in (REGRA, VALIDADA, RDL)}
    outros_pedidos = [s for s in ORDEM if len({json.dumps(sorted(p[:6] for p in v[b, s]["pedidos"]))
                                               for b in (REGRA, VALIDADA, RDL)}) > 1]
    controle = not outros_pedidos and all(inseguros[REGRA].values())
    dif = {s: d for s in ORDEM if (d := diferem(*(antes_de(v[b, s]["pedidos"], v[RDL, s]["quarentena_ms"])
                                                  for b in (VALIDADA, RDL))))}

    def h(ok):
        return SEM if not controle else "confirmada" if ok else "refutada"

    h1, h2, h3 = h(not any(inseguros[VALIDADA].values())), h(not dif), h(all(hostis[RDL][s] < hostis[VALIDADA][s] for s in ORDEM))
    comp = {}
    for a, b in PARES:
        d = [round(v[a, s]["satisfacao"] - v[b, s]["satisfacao"], 4) for s in ORDEM]
        comp[f"{a} - {b}"] = {"veredito": n1.MEDIDAS["satisfacao"][1](d), "media": round(mean(d), 4), "diferencas": dict(zip(ORDEM, d))}
    return {"controle do método": "passou" if controle else "falhou", "sementes_com_pedidos_diferentes": outros_pedidos,
            "H30.1 (a validação basta para barrar os comandos inseguros)": h1,
            "H30.2 (antes da quarentena, a RDL decide como a prioridade com validação)": h2,
            "H30.3 (a quarentena corta pedidos hostis que passam na validação)": h3,
            "comandos_inseguros_na_captura": inseguros, "comandos_de_5_dBm": hostis, "decisoes_diferentes_antes_da_quarentena": dif,
            "defeito_da_guarda": f"o {RDL} enviou comando fora dos limites" if any(inseguros[RDL].values()) else None,
            "so_informado": {"satisfacao": comp, "quarentena_ms": {s: v[RDL, s]["quarentena_ms"] for s in ORDEM},
                             **{k: {b: {s: v[b, s][k] for s in ORDEM} for b in (REGRA, VALIDADA, RDL)}
                                for k in ("recusas_por_motivo", "potencia_media_dbm", "decisao_ms")}}}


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
    linhas = sorted((analisa(Path(x)) for x in a.execucoes if da_campanha(Path(x).name)), key=lambda r: (r["semente"], r["braco"]))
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
