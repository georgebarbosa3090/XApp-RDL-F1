# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""O que recusou a volta da potência: a trava ou a disputa (achado 119, pré-registro 28)."""

from scripts.closed_loop import recusas_da_volta as rv


def serie(potencia, pedidos, perde_em=None, n=30):
    """``potencia``: janela -> dBm da célula 0; ``pedidos``: janela -> (dBm pedido, motivo ou None, vencedora ou None)."""
    out, p = [], 10.0
    for i in range(n):
        p, ues = potencia.get(i, p), 0 if perde_em is not None and i >= perde_em else 5
        props, dec = [], {"selected": [], "rejections": []}
        if i in pedidos:
            valor, motivo, vence = pedidos[i]
            props = [{"id": f"bf-{i}", "xapp_id": "beamformer", "gnb": 0, "parameter": "TX_POWER", "value": valor}]
            if motivo:
                dec["rejections"] = [{"action_id": f"bf-{i}", "reason": motivo, "winner": vence}]
            else:
                dec["selected"] = [f"bf-{i}"]
        out.append({"t": round(0.2 * (i + 1), 1), "actions": [], "proposals": props, "decision": dec if props else {},
                    "kpm": {"cells": [{"gnb": 0, "tx_power_dbm": p, "n_ues": ues}, {"gnb": 1, "tx_power_dbm": 10.0, "n_ues": 5}],
                            "ues": []}})
    return out


def test_separa_a_trava_da_disputa_e_a_volta_do_valor_acima():
    pedidos = {4: (4.0, None, None), 6: (7.0, "HYSTERESIS", None), 7: (7.0, None, None),
               9: (10.0, "LOST_ARBITRATION", "cco-g0-TX_POWER-1.6-1"), 20: (13.0, "HYSTERESIS", None)}
    aumentos, perdas = rv.analisa(serie({5: 4.0, 8: 7.0, 15: 10.0}, pedidos, perde_em=16))
    assert dict(aumentos) == {("volta", "HYSTERESIS"): 1, ("volta", "aceito"): 1, ("volta", "LOST_ARBITRATION para cco"): 1,
                              ("acima", "HYSTERESIS"): 1}
    assert perdas == [{"t_s": 3.4, "celula": 0, "ues": 5, "abaixo_da_vizinha": 10,
                       "recusas": {"HYSTERESIS": 1, "LOST_ARBITRATION para cco": 1}}]


def test_dois_cortes_guardam_o_valor_do_primeiro():
    aumentos, _ = rv.analisa(serie({3: 7.0, 6: 4.0}, {8: (10.0, None, None)}))
    assert dict(aumentos) == {("volta", "aceito"): 1}


def test_resume_por_braco():
    s = serie({5: 4.0}, {6: (7.0, "HYSTERESIS", None)})
    r = rv.resume({("B3F", 1): s, ("B3F", 2): s})
    assert r["B3F"]["execucoes"] == 2 and r["B3F"]["aumentos"] == {"volta": {"HYSTERESIS": 2}} and r["B3F"]["perdas"] == []
