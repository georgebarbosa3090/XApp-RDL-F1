#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL (Fase 1). Licença: Apache-2.0 (ver LICENSE).
"""
Detalhe exploratório da campanha do pré-registro 17: de onde vem cada diferença entre os braços.

Escrito depois da análise única (``comparar_n1_bracos.py``). Não muda veredito nem hipótese. Dá duas coisas:

1. Somas por cenário e braço: propostas, recusas por motivo, comandos, reversões, atendimento por fatia e tempos.
2. Primeira divergência entre o ``B3`` e cada regra simples, na mesma semente, comparando janela a janela as propostas
   recebidas e os comandos enviados, sem olhar a ordem dentro da janela:
     ``iguais``     propostas e comandos iguais do começo ao fim;
     ``decisao``    as propostas eram as mesmas e os comandos mudaram primeiro: a regra do braço separou as execuções;
     ``propostas``  as propostas mudaram antes de os comandos mudarem, ou na mesma janela: a separação não pode ser
                    atribuída à regra. As xApps respondem em tempo real, e a mesma semente pode dar pedidos diferentes.
   A classe vale para a primeira divergência. Depois dela, a malha fechada mistura as duas causas.

Uso (no WSL, na árvore da campanha):
  python scripts/closed_loop/detalhar_n1_bracos.py resultado.json --runs-dir experiments/runs --json detalhe.json
"""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean, median

REGRAS = ("B0", "B1", "B2")


def trajetoria(eventos):
    """Propostas e comandos de ação por janela, como conjuntos."""
    propostas, comandos = defaultdict(set), defaultdict(set)
    for e in eventos:
        if e["event"] == "window_decision":
            for p in e["proposals"]:
                propostas[e["t_ms"]].add((p["gnb"], p["parameter"], str(p["ue"]), p["value"]))
        elif e["event"] == "control_request":
            comandos[e["t_ms"]].add((e["cell_id"], e["parameter"], str(e.get("ue_id")), e.get("value"),
                                     e.get("target_cell_id")))
    return dict(propostas), dict(comandos)


def primeira_diferenca(a, b):
    return min((t for t in a.keys() | b.keys() if a.get(t, set()) != b.get(t, set())), default=None)


def divergencia(a, b):
    """(classe, instante em ms) da primeira divergência entre duas trajetórias."""
    prop, cmd = primeira_diferenca(a[0], b[0]), primeira_diferenca(a[1], b[1])
    if prop is None and cmd is None:
        return "iguais", None
    if cmd is None or (prop is not None and prop <= cmd):
        return "propostas", prop
    return "decisao", cmd


def le(pasta):
    with gzip.open(Path(pasta) / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as f:
        return trajetoria(json.loads(li) for li in f if '"window_decision"' in li or '"control_request"' in li)


def soma(execucoes, campo):
    c = Counter()
    for e in execucoes:
        c.update(e[campo])
    return dict(c)


def resumo(ex):
    """Somas das execuções de um cenário e braço; os tempos deixam a primeira janela à parte."""
    def tempo(campo, f):
        v = [e["decisao_ms"][campo] for e in ex if e["decisao_ms"][campo] is not None]
        return round(f(v), 3) if v else None
    return {"propostas": sum(e["propostas"] for e in ex), "aceitas": sum(e["aceitas"] for e in ex),
            "recusas_por_motivo": soma(ex, "recusas_por_motivo"),
            "sem_destino_registrado": sum(e["propostas_sem_destino_registrado"] for e in ex),
            "nao_codificaveis": sum(e["nao_codificaveis"] for e in ex),
            "comandos_por_parametro": soma(ex, "comandos_por_parametro"),
            "reversoes_por_parametro": soma([e["reversoes"] for e in ex], "por_parametro"),
            "reversoes_na_mesma_janela": sum(e["reversoes"]["na_mesma_janela"] for e in ex),
            "atendida": {f: round(mean(e["atendida"][f] for e in ex), 3) for f in ex[0]["atendida"]},
            "atraso_medio_ms": {f: round(mean(e["atraso_ms"][f]["media"] for e in ex), 1) for f in ex[0]["atraso_ms"]},
            "potencia_media_dbm": {g: round(mean(e["potencia_media_dbm"][g] for e in ex), 1)
                                   for g in ex[0]["potencia_media_dbm"]},
            "decisao_ms": {"mediana": tempo("mediana", median), "maximo": tempo("maximo", max),
                           "primeira_janela_max": tempo("primeira_janela", max)}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("resultado", help="JSON de comparar_n1_bracos.py")
    ap.add_argument("--runs-dir", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    execucoes = json.loads(Path(a.resultado).read_text(encoding="utf-8"))["execucoes"]
    grupos = defaultdict(dict)
    for e in execucoes:
        grupos[e["cenario"], e["braco"]][e["semente"]] = e
    with ProcessPoolExecutor(4) as p:
        traj = dict(zip((e["execucao"] for e in execucoes),
                        p.map(le, (Path(a.runs_dir) / e["execucao"] for e in execucoes))))
    saida = {"resumo": {}, "primeira_divergencia_do_B3": {}}
    for (c, b), por_semente in grupos.items():
        saida["resumo"].setdefault(c, {})[b] = resumo(list(por_semente.values()))
    print("| Cenário | contra | " + " | ".join(str(s) for s in sorted(grupos[next(iter(grupos))])) + " |")
    print("| :-- | :-- |" + " :-- |" * len(grupos[next(iter(grupos))]))
    for c in saida["resumo"]:
        for b in REGRAS:
            linha = {}
            for s, e in sorted(grupos[c, "B3"].items()):
                classe, t = divergencia(traj[grupos[c, b][s]["execucao"]], traj[e["execucao"]])
                linha[str(s)] = {"classe": classe, "t_ms": t,
                                 "satisfacao": round(e["satisfacao"] - grupos[c, b][s]["satisfacao"], 4)}
            saida["primeira_divergencia_do_B3"].setdefault(c, {})[b] = linha
            print(f"| {c} | {b} | " + " | ".join(f"{v['classe']} ({v['satisfacao']:+.3f})" for v in linha.values()) + " |")
    if a.json:
        Path(a.json).write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
