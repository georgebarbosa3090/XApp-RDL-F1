# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
RDL completa no pod da kpm-probe (docs/01 §B.5, etapa 5): um decisor persistente com o pipeline real da xApp RDL
(``src/rdl_xapp.py``, ``RDLxApp.process_actions``) e, com ``RDL_LEVEL=N12``, o raciocínio hierárquico da Fase 2
(``cardl.hierarchy.attach_hierarchical``: baixa complexidade na RDL-N1, alta na RDL-N2 com MAPPO).

Antes (modo ``xapps``), cada decisão criava e fechava um ``RDLxApp``: o registro de xApps, o registro de propostas
recusadas, o grafo de conhecimento e as políticas A1 não passavam de uma decisão para a outra, e ``/governance`` não
tinha o que mostrar. O decisor daqui vive o tempo do pod; ``governance()`` e ``rejections()`` são as mesmas visões
que a ``RDLxApp`` serve em ``GET /governance`` e ``GET /rejections`` (doc 02, Parte B), lidas pelos rApps.

O código da Fase 2 (``cardl/``, ``experiments/training/selection.json`` e os checkpoints) chega ao pod num pacote
``git archive`` de um commit do repositório XApp-RDL-F2 (``scripts/deploy_kpm_probe.sh`` com ``RDL_LEVEL=N12``),
extraído pelo entrypoint em ``RDL_F2_DIR``.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

LEVEL = os.environ.get("RDL_LEVEL", "N1").upper()
F2_DIR = os.environ.get("RDL_F2_DIR", "")
F2_COMMIT = os.environ.get("RDL_F2_COMMIT", "")

_lock = threading.Lock()
_decider = None
_info: Dict[str, Any] = {"level": LEVEL}


def _attach_n2(app, clock) -> Dict[str, Any]:
    """Troca o raciocínio da RDLxApp pelo hierárquico (N1 + N2) da Fase 2; devolve a proveniência."""
    if not F2_DIR or not os.path.isdir(os.path.join(F2_DIR, "cardl")):
        raise RuntimeError(f"RDL_LEVEL=N12 sem o pacote da Fase 2 (RDL_F2_DIR={F2_DIR!r})")
    if F2_DIR not in sys.path:
        sys.path.insert(1, F2_DIR)     # depois do src/ da Fase 1 (APP_DIR já está em sys.path[0])
    os.environ.setdefault("CARDL_SELECTION", os.path.join(F2_DIR, "experiments", "training", "selection.json"))
    from cardl.engine import selected_checkpoint
    from cardl.hierarchy import attach_hierarchical
    checkpoint, sha256 = selected_checkpoint()
    # mesmo relógio do refinamento: a janela do grafo (RDL_KG_LOOKBACK_S) conta tempo da RAN
    reasoning = attach_hierarchical(app, clock=clock)
    return {"f2_commit": F2_COMMIT,
            "checkpoint": os.path.relpath(checkpoint, F2_DIR) if checkpoint else None,
            "checkpoint_sha256": sha256,
            "policy_loaded_sha256": getattr(reasoning, "policy_sha256", None),
            "families": getattr(reasoning, "families_info", None) or None,
            "complexity_threshold": float(os.getenv("RDL_COMPLEXITY_THRESHOLD", "1.8")),
            "kg_recent_threshold": int(os.getenv("RDL_KG_RECENT_THRESHOLD", "1")),
            "kg_lookback_s": float(os.getenv("RDL_KG_LOOKBACK_S", "5")),
            "min_confidence": float(os.getenv("CARDL_MIN_CONFIDENCE", "0.5")),
            "time_budget_ms": float(os.getenv("CARDL_TIME_BUDGET_MS", "20"))}


def build(clock: Optional[Callable[[], float]] = None):
    """Cria o decisor persistente (uma vez por pod). Levanta exceção se o N12 não puder ser montado: a RDL não cai
    em silêncio para a N1.

    ``clock`` (segundos) é o relógio do refinamento (intervalo mínimo entre Controls) e da janela do grafo na N2.
    A kpm-probe passa o tempo da RAN (``src/closed_loop/ran_clock.py``); sem ele, vale o relógio monotônico."""
    global _decider
    clock = clock or time.monotonic
    with _lock:
        if _decider is not None:
            return _decider
        # Sem servidores HTTP da RDLxApp (8080/8081): a porta 8080 é a da xApp (saúde, SubMgr, /governance)
        os.environ["RDL_SERVE_HTTP"] = "false"
        from src.closed_loop.hrdl_slice_loop import HrdlDecider

        class PodDecider(HrdlDecider):
            """HrdlDecider que vive o tempo do pod: zera a captura a cada decisão e guarda o traço da N2."""

            def decide(self, actions: Sequence[Any]) -> Dict[str, Any]:
                self.dispatched.clear()
                self.resolutions.clear()
                return super().decide(actions)

        decider = PodDecider()
        decider.app.refinement.clock = clock
        _info["refinement_clock"] = getattr(clock, "__qualname__", type(clock).__name__)
        if LEVEL == "N12":
            _info["n2"] = _attach_n2(decider.app, clock)
            # a captura das resoluções do HrdlDecider envolvia o raciocínio da N1: envolve o hierárquico
            reasoning = decider.app.reasoning
            original = reasoning.resolve

            def capture(conflict):
                resolution = original(conflict)
                record = {"conflict_type": conflict.conflict_type.name,
                          "involved": [a.action_id for a in conflict.involved_xapps],
                          "winners": [a.action_id for a in resolution.winning_actions],
                          "strategy": resolution.strategy_used.name,
                          "confidence": resolution.confidence}
                trace = getattr(reasoning, "trace_last", None)
                if callable(trace):          # nível (N1/N2), C(c, s), grafo, origem e reserva
                    record.update(trace())
                decider.resolutions.append(record)
                return resolution

            reasoning.resolve = capture
        elif LEVEL != "N1":
            raise ValueError(f"RDL_LEVEL desconhecido: {LEVEL} (N1 ou N12)")
        # o decisor do pod continua de onde parou: o grafo volta do SDL depois de uma queda ou reinício
        _info["knowledge_graph"] = decider.app.persist_knowledge_graph(restore=True, clock=clock)
        _info["engine"] = "src/rdl_xapp.py RDLxApp.process_actions" + (" + cardl.hierarchy (N2)" if LEVEL == "N12" else "")
        _info["reasoning"] = type(decider.app.reasoning).__name__
        _decider = decider
        return decider


def hierarchical_factory():
    """Modo window: (fábrica do raciocínio N1 + N2, proveniência), a partir do pacote da Fase 2 do pod."""
    if LEVEL != "N12" or not F2_DIR or not os.path.isdir(os.path.join(F2_DIR, "cardl")):
        raise RuntimeError(f"braço com a RDL-N2 exige RDL_LEVEL=N12 e o pacote da Fase 2 (RDL_LEVEL={LEVEL}, "
                           f"RDL_F2_DIR={F2_DIR!r})")
    if F2_DIR not in sys.path:
        sys.path.insert(1, F2_DIR)
    os.environ.setdefault("CARDL_SELECTION", os.path.join(F2_DIR, "experiments", "training", "selection.json"))
    from cardl.engine import selected_checkpoint
    from cardl.hierarchy import attach_hierarchical
    checkpoint, sha256 = selected_checkpoint()
    return attach_hierarchical, {
        "f2_git_sha": F2_COMMIT, "checkpoint": os.path.relpath(checkpoint, F2_DIR) if checkpoint else None,
        "checkpoint_sha256": sha256,
        "complexity_threshold": float(os.getenv("RDL_COMPLEXITY_THRESHOLD", "1.8")),
        "kg_recent_threshold": int(os.getenv("RDL_KG_RECENT_THRESHOLD", "1")),
        "kg_lookback_s": float(os.getenv("RDL_KG_LOOKBACK_S", "5")),
        "min_confidence": float(os.getenv("CARDL_MIN_CONFIDENCE", "0.5")),
        "time_budget_ms": float(os.getenv("CARDL_TIME_BUDGET_MS", "20"))}


def publish(run, details: Dict[str, Any]) -> None:
    """Modo window: a RDL da execução corrente (objeto com ``.app``) responde /governance, /rejections e /kg."""
    global _decider, _info
    with _lock:
        _decider = run if getattr(run, "app", None) is not None else None
        _info = {"level": LEVEL, **details}


def decider():
    return _decider


def info() -> Dict[str, Any]:
    return dict(_info)


def governance() -> Optional[Dict[str, Any]]:
    d = _decider
    if d is None:
        return None
    view = d.app._governance_view()
    view["rdl"] = info()
    return view


def knowledge_graph(query: Dict[str, List[str]]) -> Optional[Dict[str, Any]]:
    """O mesmo ``GET /kg`` da ``RDLxApp`` (``src/observability/health_server.py``): contagens, ou o grafo inteiro com
    ``full=true``, que o CronJob do chart kg-neo4j grava no Neo4j (docs/02, Parte B, docs/04 §A.6)."""
    d = _decider
    if d is None:
        return None
    full = (query.get("full") or ["false"])[0].strip().lower() in ("1", "true", "yes")
    kg = d.app.knowledge_graph
    # O grafo é alterado pela thread do RMR enquanto o HTTP o lê. O to_dict() usa a trava do grafo; o stats() não, e
    # uma contagem que pegue uma alteração no meio é refeita (RuntimeError: dicionário mudou de tamanho)
    for attempt in range(5):
        try:
            return kg.to_dict() if full else kg.stats()
        except RuntimeError:
            if attempt == 4:
                raise
            time.sleep(0.05)
    return None


def state_graph(query: Dict[str, List[str]]) -> Optional[Dict[str, Any]]:
    """``GET /state``: contagens do estado da última janela; ``full=true``: o grafo dele; ``history=true``: os estados das
    janelas com decisão, que o CronJob do kg-neo4j grava no Neo4j (``since``, em ms, e ``limit`` pedem em lotes). Só no
    modo window."""
    graph = getattr(_decider, "state_graph", None)
    if graph is None:
        return None
    on = {k for k, v in query.items() if v[0].strip().lower() in ("1", "true", "yes")}
    if "history" in on:
        one = {k: int(v[0]) for k, v in query.items() if k in ("since", "limit")}
        return graph.history(one.get("since", -1), one.get("limit"))
    return (graph.current() or {}) if "full" in on else graph.stats()


def rejections(query: Dict[str, List[str]]) -> Optional[Dict[str, Any]]:
    d = _decider
    if d is None:
        return None
    one = {k: v[0] for k, v in query.items() if v}
    return d.app._rejections_view(xapp_id=one.get("xapp_id"), node_id=one.get("node_id"), reason=one.get("reason"),
                                  since=float(one.get("since", 0) or 0), limit=int(one.get("limit", 100) or 100))
