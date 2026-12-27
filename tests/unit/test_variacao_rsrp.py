# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Variação da RSRP do KPM sem mudança de potência (achado 121)."""

from scripts.closed_loop.variacao_rsrp import mede, resume, series


def janela(rsrp, tx=10.0, sono=False):
    return {"kpm": {"cells": [{"gnb": 0, "cell_id": 1, "tx_power_dbm": tx, "sleeping": sono}],
                    "ues": [{"ue": 7, "rsrp_dbm": {"1": rsrp}}]}}


def test_power_and_sleep_are_not_channel_changes():
    vs = series([janela(-90.0), janela(-93.0, tx=7.0), janela(-130.0, sono=True)])
    assert vs == [[-100.0, -100.0, -100.0]] and mede(vs)[:2] == (2, 0)


def test_redrawn_channel_is_measured():
    parado, sorteado = [[-100.0] * 40], [[-100.0, -120.0] * 20]
    r = resume([("S1", False, None, mede(parado)), ("S2", False, "100ms", mede(sorteado))])
    assert (r["S1"]["saltos_pct"], r["S1"]["desvio_mediano_db"], r["S1"]["erro_db"]["ultima_janela"]) == (0.0, 0.0, 0.0)
    assert (r["S2"]["saltos_pct"], r["S2"]["desvio_mediano_db"], r["S2"]["sorteio_do_canal"]) == (100.0, 10.0, "100ms")
    assert r["S2"]["erro_db"] == {"ultima_janela": 10.0, "media_1s": 2.0, "media_2s": 0.0}
    assert resume([("S6", False, None, mede([]))])["S6"]["saltos_pct"] is None
