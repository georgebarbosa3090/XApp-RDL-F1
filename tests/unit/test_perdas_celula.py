# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Perda de todos os UEs de uma célula depois de queda de potência (achado 119)."""

import json

from scripts.closed_loop import perdas_celula as pc


def serie(potencia, perde_em=None, handover_em=None, n=30):
    """Uma célula com 5 UEs, uma vizinha; ``potencia``: janela -> dBm da célula 0."""
    out, p = [], 10.0
    for i in range(n):
        p, ues = potencia.get(i, p), 0 if perde_em is not None and i >= perde_em else 5
        out.append({"t": round(0.2 * (i + 1), 1), "entregue_mbps": float(5 + ues), "actions": [{"parameter": "HANDOVER"}] if i == handover_em else [],
                    "kpm": {"cells": [{"gnb": 0, "tx_power_dbm": p, "n_ues": ues}, {"gnb": 1, "tx_power_dbm": 10.0, "n_ues": 5}],
                            "ues": [{"thp_mbps": 0.0}] * (5 + ues)}})
    return out


def test_queda_longa_com_perda_e_queda_curta_sem():
    perdas, quedas, troca = pc.analisa(serie({5: 4.0, 10: 7.0, 15: 10.0}, perde_em=15))
    assert [(g, n) for _, g, n in perdas] == [(0, 5)] and quedas == [(2.0, True)] and troca == 3.2
    assert pc.analisa(serie({5: 4.0, 8: 10.0}))[:2] == ([], [(0.6, False)])
    assert pc.faixa(0.6) == "até 1,0 s" and pc.faixa(1.2) == "1,2 a 1,8 s" and pc.faixa(2.0) == "2,0 s ou mais"


def test_handover_nao_conta_como_perda():
    perdas, quedas, troca = pc.analisa(serie({5: 4.0}, perde_em=9, handover_em=8))
    assert perdas == [] and quedas == [] and troca == 1.8


def test_vazao_sai_da_medida_fim_a_fim(tmp_path):
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw/closed_loop_log.jsonl").write_text(
        "".join(json.dumps({**w, "type": "window"}) + "\n" for w in serie({}, n=2)), encoding="utf-8")
    (tmp_path / "raw/rdl_kpi_por_ue.csv").write_text(
        "t_end_s,imsi,throughput_mbps\n0.1,4,1.0\n0.1,5,2.0\n0.2,4,3.0\n0.2,5,4.0\n0.3,4,5.0\n0.4,4,7.0\n", encoding="utf-8")
    assert [w["entregue_mbps"] for w in pc.le(tmp_path)] == [5.0, 6.0]


def test_vazao_compara_com_o_b2_da_mesma_semente():
    r = pc.resume({("c", "S6", "B3", "1"): serie({5: 4.0, 15: 10.0}, perde_em=15), ("c", "S6", "B2", "1"): serie({})})
    assert r["vazao_mbps"]["S6"] == {"pares": 1, "rdl_antes": 10, "b2_antes": 10, "rdl_depois": 5, "b2_depois": 10}
    assert r["bracos"]["S6 B3"]["com_perda"] == 1 and r["quedas_e_perdas"] == {"2,0 s ou mais": [1, 1]}
