#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Custo da decisão da RDL-N1 quando crescem as células e as xApps (docs/01, Parte C).

Mede só o processamento: carga sintética, sem RAN, sem KPM e sem RIC. **Não é evidência de desempenho de rede.** Cada
célula tem até 6 vizinhas. A cada janela, ``--por-celula`` xApps, sorteadas entre ``--xapps``, propõem em cada célula.

Por configuração: mediana e p95 do tempo da decisão, conflitos e idas síncronas ao SDL dentro dela. Com ``--adiada``,
os registros são gravados depois da decisão, como no modo window do RIC, e o tempo dessa gravação sai à parte. Usa um
namespace próprio do SDL, apagado no fim.

Uso: DBAAS_SERVICE_HOST=... python scripts/escala/medir_decisao.py --celulas 1,7,19 --por-celula 4,20 --janelas 12
"""
import argparse
import json
import math
import os
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

VALUES = {"PRB_QUOTA": lambda r: float(r.randrange(20, 100, 10)), "TX_POWER": lambda r: float(r.randrange(20, 40, 2)),
          "CELL_STATE": lambda r: float(r.random() > 0.2), "SCHEDULER_WEIGHT": lambda r: float(r.randrange(1, 5))}


def neighbors(n: int):
    """Grade com vizinhança de 6 (linhas e uma diagonal)."""
    side = math.ceil(math.sqrt(n))
    out = {}
    for i in range(n):
        x, y = i % side, i // side
        adj = [(x + dx) + (y + dy) * side for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1))
               if 0 <= x + dx < side and 0 <= y + dy]
        out[f"gnb_{i}"] = [f"gnb_{j}" for j in adj if j < n]
    return out


def measure(cells: int, per_cell: int, xapps: int, windows: int, budget_s: float, seed: int = 1,
            deferred: bool = False):
    from src.closed_loop.window_decision import HrdlStream
    rng = random.Random(seed)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump({"neighbors": neighbors(cells)}, fh)
    os.environ["RDL_TOPOLOGY_FILE"] = fh.name
    os.environ["RDL_SDL_NAMESPACE"] = "escala-medida-temporaria"
    stream = HrdlStream()
    if deferred:
        stream.app.memory.deferred = True
    memory, calls = stream.app.memory, [0]
    original = memory._storage

    class Counting:
        def __getattr__(self, name):
            fn = getattr(original, name)
            if name not in ("set", "get", "remove", "find_keys"):
                return fn

            def wrapped(*a, **k):
                calls[0] += 1
                return fn(*a, **k)
            return wrapped

    memory._storage = Counting()
    times, after, conflicts, sdl, started = [], [], [], [], time.monotonic()
    params = list(VALUES)
    try:
        for w in range(windows):
            group = []
            for c in range(cells):
                for x in rng.sample(range(xapps), min(per_cell, xapps)):
                    p = params[x % len(params)]
                    group.append({"id": f"w{w}-c{c}-x{x}", "xapp_id": f"xapp_{x:03d}", "gnb": c, "parameter": p,
                                  "value": VALUES[p](rng), "priority": 50 + x % 40, "ue": -1, "t": float(w)})
            calls[0], t0 = 0, time.perf_counter()
            _, entry = stream.decide(group, float(w))
            times.append((time.perf_counter() - t0) * 1000.0)
            conflicts.append(len(entry["resolutions"]))
            sdl.append(calls[0])
            if deferred:
                t0 = time.perf_counter()
                stream.app.save_to_sdl()
                after.append((time.perf_counter() - t0) * 1000.0)
            if time.monotonic() - started > budget_s:
                break
    finally:
        memory.clear()
        stream.close()
        os.unlink(fh.name)
    ordered = sorted(times)
    return {"celulas": cells, "por_celula": min(per_cell, xapps), "xapps": xapps,
            "propostas_janela": cells * min(per_cell, xapps), "janelas": len(times),
            "decisao_ms_mediana": round(statistics.median(times), 2),
            "decisao_ms_p95": round(ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)], 2),
            **({"gravacao_depois_ms_mediana": round(statistics.median(after), 2)} if deferred else {}),
            "resolucoes_mediana": statistics.median(conflicts), "idas_sdl_mediana": statistics.median(sdl)}


def history(sizes, per_call: int = 200):
    """Custo da consulta de conflitos recentes do alvo, com o histórico do grafo crescendo numa célula."""
    from src.conflict_types import ConflictEvent, ConflictSeverity, ConflictType, XAppAction
    from src.core.knowledge_graph import KnowledgeGraph
    out = []
    for n in sizes:
        kg = KnowledgeGraph(max_events=10 ** 9)
        for i in range(n):
            a, b = (XAppAction(f"x{j}", "gnb_0", "PRB_QUOTA", 10.0 * j + 20, 50) for j in (1, 2))
            cid = kg.record_conflict(ConflictEvent(ConflictType.DIRECT, ConflictSeverity.HIGH, [a, b]))
            kg.add_node(cid, "conflict", t_route=float(i))
        t0 = time.perf_counter()
        for _ in range(per_call):
            kg.conflicts_on("gnb_0", "PRB_QUOTA")
        row = {"conflitos_na_celula": n, "consulta_ms": round((time.perf_counter() - t0) * 1000 / per_call, 4)}
        t0 = time.perf_counter()
        for _ in range(per_call):
            kg.context_features("gnb_0", "PRB_QUOTA")
        row["contexto_ms"] = round((time.perf_counter() - t0) * 1000 / per_call, 4)
        if hasattr(kg, "routed_conflicts"):            # consulta do roteador da RDL-N2: só os recentes
            t0 = time.perf_counter()
            for _ in range(per_call):
                kg.routed_conflicts("gnb_0", "PRB_QUOTA", n - 10.0, float(n))
            row["recentes_ms"] = round((time.perf_counter() - t0) * 1000 / per_call, 4)
        out.append(row)
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--celulas", default="1,7,19,57")
    p.add_argument("--por-celula", default="4,20")
    p.add_argument("--xapps", type=int, default=100)
    p.add_argument("--janelas", type=int, default=12)
    p.add_argument("--orcamento-s", type=float, default=20.0, help="limite de tempo por configuração")
    p.add_argument("--adiada", action="store_true", help="grava no SDL depois da decisão")
    p.add_argument("--historico", default="", help="tamanhos do histórico do grafo, ex.: 100,1000")
    p.add_argument("--saida", default="")
    a = p.parse_args()
    rows = []
    for per_cell in (int(x) for x in a.por_celula.split(",")):
        for cells in (int(x) for x in a.celulas.split(",")):
            rows.append(measure(cells, per_cell, a.xapps, a.janelas, a.orcamento_s, deferred=a.adiada))
            print(json.dumps(rows[-1]), flush=True)
    hist = history([int(x) for x in a.historico.split(",")]) if a.historico else []
    for h in hist:
        print(json.dumps(h), flush=True)
    if a.saida:
        Path(a.saida).write_text(json.dumps({"natureza": "carga sintética, só processamento", "decisao": rows,
                                             "consulta_grafo": hist}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
