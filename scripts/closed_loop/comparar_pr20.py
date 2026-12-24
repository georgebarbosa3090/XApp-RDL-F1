#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Repetição do S11 com o B3 no RIC real: r2 contra r1, na mesma semente (docs/preregistros/20, H20.1 a H20.3).

    python scripts/closed_loop/comparar_pr20.py [--json saida.json] <execução> ...

Vazão, atraso e validade são os da parte B do pré-registro 13 (``comparar_pr13b.analisa``). A ordem de chegada vem do
``logs/stdout.log`` do simulador: assinaturas respondidas por gNB e comandos do RIC aplicados em cada instante. As
execuções ``pr13b_S11_B3_*`` entram só na parte descritiva.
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

from scripts.closed_loop import comparar_pr13b as parte_b

SEMENTES = parte_b.SEMENTES
LIMITE = {"thp_conflict": parte_b.PERDA_VAZAO, "delay_conflict_ms": parte_b.AUMENTO_ATRASO}
NOME = re.compile(r"^(pr20r1|pr20r2|pr13b)_S11_B3_seed(\d+)$")
ASSINATURA = re.compile(r"gNB(\d+)\] Subscription response created")
COMANDO = re.compile(r"\[RDL-E2-CTRL\] t=([\d.]+)s célula (\d+) (\S+)(?:.*?(\(.*))?")
FIM = "FIM_DE_DECISAO"


def chegada(run: Path):
    """Ordem das assinaturas (gNBs) e, por instante, a dos comandos: célula, tipo e conteúdo, sem os ids do RIC."""
    assinaturas, comandos = [], {}
    for linha in (run / "logs/stdout.log").read_text(encoding="utf-8", errors="replace").splitlines():
        if m := ASSINATURA.search(linha):
            assinaturas.append(int(m[1]))
        elif m := COMANDO.search(linha):
            comandos.setdefault(float(m[1]), []).append((int(m[2]), m[3], m[4] or ""))
    return assinaturas, comandos


def primeira_diferenca(a: Path, b: Path):
    """Instante (s) da primeira linha diferente em ``rdl_kpi_por_ue.csv``; None se os arquivos forem iguais."""
    la, lb = ((r / "raw/rdl_kpi_por_ue.csv").read_text(encoding="utf-8").splitlines()[1:] for r in (a, b))
    for x, y in zip(la, lb):
        if x != y:
            return min(float(x.split(",")[0]), float(y.split(",")[0]))
    return None if len(la) == len(lb) else float((la if len(la) > len(lb) else lb)[min(len(la), len(lb))].split(",")[0])


def compara(a: Path, b: Path):
    """O que mudou primeiro entre duas execuções da mesma semente."""
    quando = primeira_diferenca(a, b)
    (sa, ca), (sb, cb) = chegada(a), chegada(b)
    ate = [t for t in sorted(set(ca) | set(cb)) if quando is None or t < quando]
    trocados = [t for t in ate if ca.get(t) != cb.get(t) and sorted(ca.get(t, [])) == sorted(cb.get(t, []))
                and any(c[1] != FIM for c in ca[t])]
    return {"identicas": quando is None, "rede_difere_em_s": quando, "assinaturas_em_outra_ordem": sa != sb,
            "acoes_em_outra_ordem_em_s": trocados,
            "mesmo_conteudo_ate_la": all(sorted(ca.get(t, [])) == sorted(cb.get(t, [])) for t in ate)}


def variacao(r1, r2, limite):
    """Diferenças r2 menos r1 por semente, e a média dos módulos em relação à média das dez execuções (H20.2)."""
    d, base = [b - a for a, b in zip(r1, r2)], mean([*r1, *r2])
    modulo = mean(abs(x) for x in d) / base
    return {"r1": [round(x, 4) for x in r1], "r2": [round(x, 4) for x in r2], "diferencas": [round(x, 4) for x in d],
            "media": round(base, 4), "media_dos_modulos_relativa": round(modulo, 4), "limite": limite,
            "alcanca_o_limite": modulo >= limite, "desvio_das_diferencas": round(stdev(d), 4),
            "meia_largura_ic95_relativa": round(parte_b.n1.T_95_4GL * stdev(d) / math.sqrt(len(d)) / base, 4)}


def decide(linhas, pares):
    """``linhas``: (repetição, semente) -> medidas válidas; ``pares``: semente -> resultado de ``compara``."""
    faltam = [f"{r} {s}" for s in SEMENTES for r in ("pr20r1", "pr20r2") if (r, s) not in linhas]
    if faltam:
        return {"H20.1": "sem resposta", "H20.2": "sem resposta", "H20.3": "sem resposta", "faltam": faltam}
    v = {m: variacao(*([linhas[r, s][m] for s in SEMENTES] for r in ("pr20r1", "pr20r2")), lim)
         for m, lim in LIMITE.items()}
    outros = [p for p in pares.values() if not p["identicas"]]
    explicados = [p for p in outros if p["mesmo_conteudo_ate_la"]
                  and (p["assinaturas_em_outra_ordem"] or p["acoes_em_outra_ordem_em_s"])]
    sim = {True: "confirmada", False: "refutada"}
    return {"H20.1": sim[bool(outros)], "H20.2": sim[v["delay_conflict_ms"]["alcanca_o_limite"]],
            "H20.3": sim[len(explicados) == len(outros)] if outros else "sem resposta",
            "pares_nao_identicos": len(outros), "atraso_ms": v["delay_conflict_ms"], "vazao_mbps": v["thp_conflict"]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    catalogo = json.loads((ROOT / "simulations/ns3/conflicts/catalog.json").read_text(encoding="utf-8"))
    runs = {(m[1], int(m[2])): Path(x) for x in sorted(a.execucoes) if (m := NOME.search(Path(x).name))}
    linhas, fora, commits = {}, [], set()
    for (grupo, s), run in runs.items():
        r = parte_b.analisa(run, catalogo)
        if s not in SEMENTES or not r["valida"]:
            fora.append({"execucao": run.name, "problemas": r["problemas"] or ["semente fora do desenho"]})
            continue
        linhas[grupo, s] = {k: r[k] for k in ("execucao", "commit", "thp_conflict", "delay_conflict_ms")}
        if grupo != "pr13b":
            commits.add(r["commit"])
    pares = {s: compara(runs["pr20r1", s], runs["pr20r2", s]) for s in SEMENTES
             if ("pr20r1", s) in linhas and ("pr20r2", s) in linhas}
    descritivo = {s: {"parte_b": linhas["pr13b", s], **{r: compara(runs["pr13b", s], runs[r, s])
                                                       for r in ("pr20r1", "pr20r2") if (r, s) in linhas}}
                  for s in SEMENTES if ("pr13b", s) in linhas}
    out = {"commits": sorted(commits), "criterio": decide(linhas, pares), "pares": pares,
           "contra_a_parte_b_descritivo": descritivo, "execucoes": list(linhas.values()), "fora": fora}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if len(commits) > 1:
        print(f"ATENÇÃO: execuções de commits diferentes: {', '.join(sorted(commits))}")
    print(json.dumps({k: out[k] for k in ("criterio", "pares", "fora")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
