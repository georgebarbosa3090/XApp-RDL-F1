"""
AD e QP originais do O-RAN SC na malha fechada (docs/08 §10.18): mapeamento do KPM do ns-3 para as colunas da Viavi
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
    """docs/08 §10.18: o QP responde [UL, DL]; o TS lê o primeiro valor como descida."""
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


def test_qp_ue_predicts_per_cell_in_ts_order_and_caps_at_offered():
    """docs/08 §A.6: QP por UE (melhoria sugerida pelo autor) — servidora primeiro, [DL, UL] em kb/s, limite na oferta."""
    from scripts.closed_loop.qp_ue import FEATURES, QpUe, features

    class Linear:
        def predict(self, X):   # vazão sobe com o RSRP: a célula 2 (RSRP melhor) prevê mais
            return [10.0 + 0.1 * x[0] for x in X]

    kpm = _kpm(1.0, thp0=1.0)
    ue0 = kpm["ues"][0]
    f0 = features(ue0, kpm["cells"][0], 4.0)                # v2: RSRP, RSRQ, SINR estimado, carga, UEs, oferta, proxy
    assert f0[:2] == [-110.0, -12.0] and f0[3:6] == [0.5, 0.0, 4.0] and len(FEATURES) == 7
    q = QpUe(Linear(), {"0": 4.0, "1": 4.0})
    pred = q.predict(kpm, "0")
    assert list(pred) == ["1", "2"]                         # a servidora (célula 1) primeiro
    assert pred["1"] == [0, 0] and pred["2"] == [0, 0]      # 10 + 0,1 × (−110 ou −120) < 0 → 0
    q2 = QpUe(type("Big", (), {"predict": lambda self, X: [99.0 for _ in X]})(), {"0": 4.0})
    assert q2.predict(kpm, "0")["1"] == [4000, 0]           # limitada à oferta (4 Mb/s)
    assert q.predict(kpm, "2") == {}                        # UE desconectado: sem previsão


def test_ts_driver_accepts_qp_ue_mode(tmp_path):
    from scripts.closed_loop.ts_driver import TsOriginalDriver
    d = TsOriginalDriver(workdir=str(tmp_path), anomaly_mode="ad_original", qp_mode="ue", qp_ue_model=str(tmp_path / "q"))
    assert d.qp_mode == "ue" and d.qp_ue_model == tmp_path / "q"


def test_real_label_from_controlled_degradation_and_fault_injector_and_uplink_bytes():
    """docs/08 §10.24: rótulo real (gt_degraded do ns-3 ou célula desligada pelo fault_injector) e bytes de subida."""
    rows = dados.Rows(HELLO)
    kpm = _kpm(1.0, thp0=4.0)
    kpm["ues"][0]["gt_degraded"] = True          # vazão normal, mas degradação controlada em curso
    kpm["cells"][0]["thp_ul_mbps"] = 0.8
    u, c = rows.window(kpm)
    assert (u[0]["Viavi.UE.anomalies"], u[0]["label_src"]) == (1, "real")
    assert u[1]["label_src"] == "D3"
    assert c[0]["pdcpBytesUl"] == 0.8e6 * 0.2 / 8 and c[1]["pdcpBytesUl"] == 0.0
    rows.actions([{"xapp_id": "fault_injector", "parameter": "CELL_STATE", "value": 0.0, "gnb": 0}])
    u, _ = rows.window(_kpm(1.2, thp0=4.0))
    assert all((r["Viavi.UE.anomalies"], r["label_src"]) == (1, "real") for r in u)   # UEs da célula desligada
    rows.actions([{"xapp_id": "fault_injector", "parameter": "CELL_STATE", "value": 1.0, "gnb": 0}])
    u, _ = rows.window(_kpm(1.4, thp0=4.0))
    assert [r["label_src"] for r in u] == ["D3", "D3"]


def test_warmup_args_uplink_everywhere_and_degradations_except_ntn():
    from scripts.closed_loop.orchestrator import warmup_args
    a = warmup_args(["--simTime=30", "--channel=RMa"])
    assert "--RdlUlIntervalMs=20" in a and "--RdlDegradeEvents=6" in a and "--RdlDegradeSpanS=26" in a
    b = warmup_args(["--simTime=30", "--channel=NTN-Rural"])
    assert "--RdlUlIntervalMs=20" in b and not any(x.startswith("--RdlDegrade") for x in b)
    d = warmup_args(["--simTime=30", "--disableSrs=true", "--channel=UMa"])   # S4, S5: sem subida, com degradação
    assert not any(x.startswith("--RdlUl") for x in d) and "--RdlDegradeEvents=6" in d
    assert "--RdlDegradeDistM=400" in d and "--RdlDegradeDistM=1500" in a       # UMa e RMa (calibrados)
    c = warmup_args(["--simTime=20"])                      # canal padrão (S0): RSRP não depende da distância
    assert "--RdlUlIntervalMs=20" in c and not any(x.startswith("--RdlDegrade") for x in c)


def test_cells_are_qualified_by_scenario_and_ts_gets_plain_ids():
    """docs/08 §10.24: c1 do S13 e c1 do S4 não compartilham o modelo do QP; o TS recebe o id numérico."""
    rows = dados.Rows(dict(HELLO, scenario="S13"))
    u, c = rows.window(_kpm(1.0, thp0=4.0))
    assert u[0]["nrCellIdentity"] == "c1/S13" and u[0]["nbCellIdentity_0"] == "c2/S13"
    assert [x["nrCellIdentity"] for x in c] == ["c1/S13", "c2/S13"]
    from scripts.closed_loop.ts_driver import TsOriginalDriver
    d = TsOriginalDriver.__new__(TsOriginalDriver)
    d._ad_qp_call = lambda msg: {"pred": {"5": {"c1/S13": [3, 98000], "c2/S13": [0, 120000]}}}
    assert d._qp_original("5") == {"5": {"1": [98000, 3], "2": [120000, 0]}}


def test_qp_ue_v2_sinr_estimate_and_features():
    """docs/08 §A.7: SINR estimado por célula a partir dos RSRP, com o ruído calibrado pelo SINR medido na servidora."""
    from scripts.closed_loop.qp_ue import FEATURES, features, sinr_estimates
    ue = {"ue": 0, "cell_id": 1, "connected": True, "sinr_db": 10.0, "rsrp_dbm": {"1": -80.0, "2": -90.0},
          "rsrq_db": {"1": -10.0, "2": -12.0}}
    s = sinr_estimates(ue)
    assert abs(s["1"] - 10.0) < 1e-3                     # na servidora, reproduz o SINR medido
    assert s["2"] < s["1"] and s["2"] < -5.0             # na vizinha, a servidora vira interferência
    f = features(ue, {"cell_id": 2, "prb_util": 0.5, "n_ues": 3}, 4.0, s)
    assert len(f) == len(FEATURES) and f[2] == s["2"] and f[6] > 0


def test_qp_ue_v2_bundle_predicts_with_loss_and_cap():
    from scripts.closed_loop.qp_ue import QpUe

    class Zero:
        def predict(self, X):
            return [0.0 for _ in X]

    class Loss:
        def predict_proba(self, X):
            return [[0.5, 0.5] for _ in X]

    q = QpUe({"version": 2, "scale": 100.0, "residual_q": Zero(), "loss": Loss()}, {"0": 4.0})
    kpm = _kpm(1.0, thp0=1.0)
    for u in kpm["ues"]:
        u["sinr_db"] = 8.0
    pred = q.predict(kpm, "0")
    assert pred["1"] == [4000, 0]                         # servidora: base física limitada à oferta, sem perda
    assert pred["2"][0] <= 2000                           # vizinha: no máximo 4 Mb/s × (1 − 0,5)


def test_ad_derivado_temporal_features_and_message_format():
    """docs/08 §A.7: variação contra a média do próprio UE e mensagem no formato 30003 do AD original."""
    from scripts.closed_loop.ad_derivado import FEATURES, AdDerivado, Temporal, degradation
    tmp = Temporal()
    base = {"ue-id": "3", "targetTput": 4.0 / 1024, "DRB.UEThpDl": 4.0 / 1024, "RF.serving.RSRP": -80.0,
            "RF.serving.RSRQ": -10.0, "RF.serving.RSSINR": 20.0, "RRU.PrbUsedDl": 30.0}
    for _ in range(5):
        tmp.row(base)
    f = tmp.row(dict(base, **{"DRB.UEThpDl": 1.0 / 1024, "RF.serving.RSRP": -100.0}))
    assert len(f) == len(FEATURES) and f[5] < -10 and f[8] < -0.5
    assert degradation(f) == "Throughput RSRP"

    class Always:
        def predict_proba(self, X):
            return [[0.1, 0.9] for _ in X]

    d = AdDerivado({"model": Always(), "threshold": 0.5})
    out = d.window([base], 2.4)
    assert out == [{"ue-id": "3", "time": 2400, "Degradation": "Throughput"}]


def test_ts_driver_accepts_ad_derivado_mode(tmp_path):
    from scripts.closed_loop.ts_driver import TsOriginalDriver
    d = TsOriginalDriver(workdir=str(tmp_path), anomaly_mode="ad_derivado", qp_mode="ue",
                         ad_derivado_model=str(tmp_path / "d"))
    assert d.anomaly_mode == "ad_derivado" and d.ad_derivado_model == tmp_path / "d"


def test_qp_ue_conservative_uses_conformal_lower_bound_only_on_neighbors():
    """Alternativa 1 do relatório "TS, AD e QP": limite inferior conformal nas vizinhas, previsão na servidora."""
    from scripts.closed_loop.qp_ue import QpUe, _conformal_q

    class Const:
        def predict(self, X):
            return [3.0 for _ in X]

    assert _conformal_q([-0.5, -0.1, 0.0, 0.2], 0.2) == -0.5        # k = ⌊0,2 × 5⌋ = 1
    assert _conformal_q([0.0, 0.1], 0.2) is None                    # poucos resíduos para α = 0,2
    kpm = _kpm(1.0, thp0=1.0)
    plain = QpUe({"version": 1, "model": Const(), "idx": [0, 1, 3, 4, 5]}, {"0": 4.0})
    cal = QpUe({"version": 1, "model": Const(), "idx": [0, 1, 3, 4, 5], "conformal": {"q": -0.25}}, {"0": 4.0})
    assert plain.predict(kpm, "0", conservative=True) == plain.predict(kpm, "0")   # sem calibração: igual
    assert cal.predict(kpm, "0") == {"1": [3000, 0], "2": [3000, 0]}
    assert cal.predict(kpm, "0", conservative=True) == {"1": [3000, 0], "2": [2000, 0]}   # 3 − 0,25 × 4
    d = cal.detail(kpm, "0")
    assert d["servidora"] == "1" and d["cells"]["2"] == {"mbps": 3.0, "low_mbps": 2.0}


def test_qp_context_for_the_n2_observation():
    """Alternativa 2: previsão que o TS usou, em Mb/s, para a proposta de handover."""
    from scripts.closed_loop.qp_ue import qp_context
    ctx = qp_context({"1": [2000, 0], "2": [4000, 0]}, "1", "2", 5.0, {"1": None, "2": 1000.0}, fonte="ue+conformal")
    assert ctx == {"fonte": "ue+conformal", "srv_mbps": 2.0, "dst_mbps": 4.0, "dst_low_mbps": 1.0, "oferta_mbps": 5.0}
    assert qp_context({"1": [2000, 0]}, "1", "2", 5.0) is None


def test_ts_driver_qp_margin_requires_qp_ue(tmp_path):
    import pytest
    from scripts.closed_loop.ts_driver import TsOriginalDriver
    d = TsOriginalDriver(workdir=str(tmp_path), qp_mode="ue", qp_margem="conformal")
    assert d.qp_margem == "conformal"
    with pytest.raises(ValueError):
        TsOriginalDriver(workdir=str(tmp_path), qp_mode="original", qp_margem="conformal")
    with pytest.raises(ValueError):
        TsOriginalDriver(workdir=str(tmp_path), qp_mode="ue", qp_margem="x")


def test_orchestrator_xapp_argument_override():
    from scripts.closed_loop.orchestrator import parse_xapp_args
    assert parse_xapp_args(["traffic_steering.qp_mode=original", "traffic_steering.threshold_pct=5",
                            "traffic_steering.qp_ue_model=experiments/training/qp_ue_v3"]) == {
        "traffic_steering": {"qp_mode": "original", "threshold_pct": 5,
                             "qp_ue_model": "experiments/training/qp_ue_v3"}}
