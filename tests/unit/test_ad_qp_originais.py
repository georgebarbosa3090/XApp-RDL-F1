"""
AD e QP originais do O-RAN SC na malha fechada (docs/16 §10.18): mapeamento do KPM do ns-3 para as colunas da Viavi
e adaptador do QP para o TS. O treino e o servidor rodam no venv do Python 3.11 e não entram aqui.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import adqp_dados as dados  # noqa: E402

HELLO = {"gnbs": [{"gnb": 0, "cell_id": 1}, {"gnb": 1, "cell_id": 2}], "ue_offered_mbps": {"0": 4.0, "1": 4.0}}


def _kpm(t, thp0, thp1=4.0):
    ue = lambda u, thp, serv: {"ue": u, "cell_id": serv, "gnb": serv - 1, "connected": True, "thp_mbps": thp,  # noqa: E731
                               "sinr_db": 8.0, "rsrp_dbm": {"1": -110.0, "2": -120.0 + u}, "rsrq_db": {"1": -12.0, "2": -15.0},
                               "pos": [10.0 * u, 2.0]}
    return {"t": t, "window": 0.2, "cells": [{"gnb": 0, "cell_id": 1, "prb_util": 0.5, "thp_mbps": 8.0},
                                             {"gnb": 1, "cell_id": 2, "prb_util": 0.1, "thp_mbps": 2.0}],
            "ues": [ue(0, thp0, 1), ue(1, thp1, 1),
                    {"ue": 2, "cell_id": 2, "gnb": 1, "connected": False, "thp_mbps": 0.0}]}


def test_ue_rows_use_viavi_columns_units_and_d3_label():
    rows = dados.Rows(HELLO)
    for k in range(1, 5):
        u, c = rows.window(_kpm(0.2 * k, thp0=1.0))
    u, c = rows.window(_kpm(1.0, thp0=1.0))                     # 5 janelas = 1 s de média
    r0, r1 = u
    assert set(dados.UE_COLUMNS) <= set(r0)
    assert r0["nrCellIdentity"] == "c1" and r0["nbCellIdentity_0"] == "c2" and r0["nbCellIdentity_1"] is None
    assert r0["RF.serving.RSRP"] == -110.0 and r0["RF.serving.RSRQ"] == -12.0 and r0["RF.serving.RSSINR"] == 8.0
    assert r0["DRB.UEThpDl"] * 1024 == 1.0                       # o pré-processamento do AD multiplica por 1024
    assert r0["RRU.PrbUsedDl"] == 50.0 and (r0["x"], r0["y"]) == (0.0, 2.0)
    assert (r0["Viavi.UE.anomalies"], r1["Viavi.UE.anomalies"]) == (1, 0)   # 1 < 0,5 × 4 Mb/s; 4 não
    assert r0["ue-id"] == "0"
    assert [x["pdcpBytesDl"] for x in c] == [8.0e6 * 0.2 / 8, 2.0e6 * 0.2 / 8] and all(x["pdcpBytesUl"] == 0 for x in c)


def test_disconnected_or_unmeasured_ues_are_skipped():
    rows = dados.Rows(HELLO)
    kpm = _kpm(1.0, 2.0)
    kpm["ues"][1]["rsrq_db"] = {}
    u, _ = rows.window(kpm)
    assert [r["ue-id"] for r in u] == ["0"]


def test_qp_prediction_is_reordered_for_the_ts():
    """docs/16 §10.18: o QP responde [UL, DL]; o TS lê o primeiro valor como descida."""
    from scripts.closed_loop.ts_driver import TsOriginalDriver
    d = TsOriginalDriver.__new__(TsOriginalDriver)
    d._ad_qp_call = lambda msg: {"pred": {"5": {"c2": [0, 120000.7], "c1": [3, 98000]}}}
    assert d._qp_original("5") == {"5": {"2": [120000, 0], "1": [98000, 3]}}
    assert list(d._qp_original("5")["5"]) == ["2", "1"]          # a primeira célula continua a servidora


def test_ts_driver_accepts_original_modes(tmp_path):
    from scripts.closed_loop.ts_driver import TsOriginalDriver
    d = TsOriginalDriver(workdir=str(tmp_path), anomaly_mode="ad_original", qp_mode="original",
                         ad_qp_models=str(tmp_path / "modelos"))
    assert (d.anomaly_mode, d.qp_mode) == ("ad_original", "original") and d.ad_qp_models == tmp_path / "modelos"
