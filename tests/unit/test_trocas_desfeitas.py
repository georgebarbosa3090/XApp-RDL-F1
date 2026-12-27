# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Leitura das trocas de célula desfeitas pela rede (achado 120)."""

import gzip
import json

import pytest

from scripts.closed_loop.trocas_desfeitas import faixa, le, resume

M = "gnb_268_341_0000000"


def grava(pasta, celulas, sono_em=None, segundo_controle=None):
    """UE 7 na célula ``celulas[i]`` da janela i (200 ms), com -100 dBm na 4 e -140 dBm na 3; troca 4 -> 3 aos 200 ms."""
    ev = [{"event": "window_run_start", "scenario": "S6E", "arm": "B3", "ran_state": {}},
          *({"event": "kpm", "sha256": f"n{c}", "node": {}, "ues": []} for c in (3, 4)),
          {"event": "kpm", "sha256": "u", "ues": [{"ue_id": 7, "RF.RSRP.cell.4": -100.0, "RF.RSRP.cell.3": -140.0}]}]
    for i, cel in enumerate(celulas, 1):
        if i == sono_em:
            ev.append({"event": "ran_state", "cells": {"gnb_3": {"sleeping": True}}})
        ev.append({"event": "window_decision", "t_ms": 200 * i,
                   "kpm_sha256": {f"{M}{c}": {"node": f"n{c}", "ues": "u" if c == cel else ""} for c in (3, 4)}})
        if i == 1 or i == segundo_controle:
            de, para = (4, 3) if i == 1 else (3, 4)
            ev.append({"event": "control_request", "parameter": "HANDOVER", "t_ms": 200 * i, "ue_id": 7, "cell_id": de,
                       "target_cell_id": para, "xapp_id": "traffic_steering"})
    (pasta / "ric").mkdir()
    with gzip.open(pasta / "ric/kpm-probe_events.jsonl.gz", "wt", encoding="utf-8") as fh:
        fh.write("\n".join(map(json.dumps, ev)))
    return le(pasta)


def test_return_to_a_sleeping_cell(tmp_path):
    r = grava(tmp_path, [4, 3, 3, 4, 4], sono_em=3)
    (t,) = r["trocas"]
    assert (t["ganho_db"], t["desfeita_ms"], t["origem_desligada"]) == (-40.0, 600, True)
    s = resume([r])["S6E"]
    assert (s["trocas"], s["desfeitas"], len(s["para_celula_desligada"])) == (1, 1, 1)
    assert s["por_ganho"]["20 dB pior ou mais"] == {"trocas": 1, "desfeitas": 1}


@pytest.mark.parametrize("celulas,controle", [([4, 3, 3, 3], None), ([4, 4, 4, 4], None), ([4] + [3] * 11 + [4], None),
                                              ([4, 3, 3, 4], 3)])
def test_not_undone(tmp_path, celulas, controle):
    """Ficou no destino, nunca saiu, voltou depois de 2 s ou voltou por outro controle da RDL."""
    assert grava(tmp_path, celulas, segundo_controle=controle)["trocas"][0]["desfeita_ms"] is None


def test_ranges():
    assert [faixa(x) for x in (-20, -19.9, -3, -2.9, 2.9, 3)] == [
        "20 dB pior ou mais", "de 3 a 20 dB pior", "de 3 a 20 dB pior", "menos de 3 dB de diferença",
        "menos de 3 dB de diferença", "3 dB melhor ou mais"]
