# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Contagem das consultas ao grafo e da ordem entre fim de decisão, gravação no SDL e ACK."""

import gzip
import json

from scripts.closed_loop.medir_grafos import mede


def _run(tmp_path, nome, evs, valida=True):
    ric = tmp_path / nome / "ric"
    ric.mkdir(parents=True)
    (ric / "conferencia.json").write_text(json.dumps({"valida": valida}), encoding="utf-8")
    with gzip.open(ric / "kpm-probe_events.jsonl.gz", "wt", encoding="utf-8") as fh:
        fh.writelines(json.dumps(e) + "\n" for e in evs)
    return tmp_path / nome


def test_conta_consultas_e_ordem_do_ack(tmp_path):
    decisao = {"event": "window_decision", "t_ms": 200, "proposals": [{}], "decision": {"kg_queries": 0, "kg_writes": 3}}
    fim = {"event": "decision_end", "t_ms": 200, "meid": "a", "parameter": "DECISION_END"}
    estado = {"event": "state_graph", "t_ms": 200, "ue_state": 4, "edges": 9}
    ack = {"event": "control_outcome", "t_ms": 200, "meid": "a", "parameter": "TX_POWER"}
    ack_do_fim = {**ack, "parameter": "DECISION_END"}
    vazia = {"event": "window_decision", "t_ms": 400, "proposals": [], "decision": {}}
    runs = [_run(tmp_path, "x_S1_B3F_seed1", [decisao, fim, estado, ack, ack_do_fim, vazia]),
            _run(tmp_path, "x_S1_B3F_seed2", [decisao, ack, fim, estado]),
            _run(tmp_path, "x_S1_B3F_seed3", [decisao], valida=False)]
    out = mede(runs)
    assert out["total"] == {"execucoes": 2, "janelas_com_proposta": 2, "consultas": 0, "escritas": 6, "ack": 2,
                            "ack_depois_do_fim": 1, "ack_depois_do_sdl": 1}
    assert out["por_cenario"]["S1"]["estado"]["relacoes"] == 9
