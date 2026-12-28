# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Volta completa da potência sem a trava de 1 s (braço B3FR, achado 119, pré-registro 28)."""

import json
from pathlib import Path

import pytest

from scripts.certification import run_conflict_experiment as rce
from src.closed_loop.ric_windows import RicWindows

ROOT = Path(__file__).resolve().parents[2]
CATALOG = rce.load_catalog()
CLOSED_LOOP = json.loads((ROOT / "simulations/ns3/conflicts/closed_loop.json").read_text(encoding="utf-8"))
NODE, BF, CCO = "gnb_268_341_00000001", "beamformer", "cco"


def aceitos(braco, passos, inicial=10.0):
    """``passos``: (ms, [(xApp, dBm, prioridade), ...]). Potências enviadas em cada passo e a última decisão."""
    run = RicWindows("S1", braco, CATALOG, f"teste-volta-{braco}", closed_loop=CLOSED_LOOP, proposals="xapps",
                     initial_power_dbm={"gnb_0": inicial})
    enviados, ultima = [], {}
    try:
        for t, pedidos in passos:
            out = run.decide(t, {NODE: {"node": {}, "ues": []}},
                             [{"xapp_id": x, "node_id": NODE, "parameter": "TX_POWER", "value": v, "priority": p} for x, v, p in pedidos])
            enviados.append([c["value"] for c in out["controls"]])
            ultima = out["decision"]
        return enviados, ultima
    finally:
        run.close()


CORTE_E_VOLTA = [(1000, [(BF, 4.0, 70)]), (1200, [(BF, 7.0, 70)]), (1400, [(BF, 10.0, 70)])]


@pytest.mark.parametrize("braco,esperado", [("B3F", [[4.0], [], []]), ("B3TR", [[4.0], [7.0], []]), ("B3FR", [[4.0], [7.0], [10.0]])])
def test_a_volta_em_dois_passos_so_fica_livre_no_b3fr(braco, esperado):
    assert aceitos(braco, CORTE_E_VOLTA)[0] == esperado


def test_o_mesmo_pedido_de_outra_xapp_nao_trava_a_volta():
    passos = [(1000, [(BF, 4.0, 70)]), (1200, [(CCO, 7.0, 75), (BF, 7.0, 70)]), (1400, [(BF, 10.0, 70)])]
    assert aceitos("B3TR", passos)[0][1] == []
    enviados, ultima = aceitos("B3FR", passos[:2])
    assert enviados[1] == [7.0] and ultima["service_returns"][0]["after_ms"] == pytest.approx(200)


def test_novo_corte_e_valor_acima_do_anterior_esperam_1_s():
    assert aceitos("B3FR", [*CORTE_E_VOLTA, (1600, [(BF, 4.0, 70)]), (2400, [(BF, 4.0, 70)])])[0][3:] == [[], [4.0]]
    assert aceitos("B3FR", [*CORTE_E_VOLTA, (1600, [(BF, 13.0, 70)])])[0][3] == []
    assert aceitos("B3FR", [(1000, [(BF, 4.0, 70)]), (1200, [(BF, 11.0, 70)])])[0][1] == []


def test_dois_cortes_seguidos_voltam_ao_valor_do_primeiro():
    passos = [(1000, [(BF, 7.0, 70)]), (2000, [(BF, 4.0, 70)]), (2200, [(BF, 7.0, 70)]), (2400, [(BF, 10.0, 70)])]
    assert aceitos("B3FR", passos)[0] == [[7.0], [4.0], [7.0], [10.0]]


def test_cota_de_prb_continua_com_a_trava():
    run = RicWindows("S8", "B3FR", CATALOG, "teste-volta-prb", closed_loop=CLOSED_LOOP, proposals="xapps")
    try:
        def pede(t, v):
            msg = [{"xapp_id": "qslice", "node_id": NODE, "parameter": "PRB_QUOTA", "value": v, "priority": 70}]
            return len(run.decide(t, {NODE: {"node": {}, "ues": []}}, msg)["controls"])
        assert [pede(1000, 60.0), pede(2000, 40.0), pede(2200, 60.0)] == [1, 1, 0]
    finally:
        run.close()


# Corte da Beamformer, primeiro passo da volta pelo CCO (mais prioritário) e segundo passo pela Beamformer
PASSO_DO_CCO = [(1000, [(BF, 4.0, 70)]), (1200, [(CCO, 7.0, 75), (BF, 7.0, 70)]), (1400, [(BF, 10.0, 70)])]


@pytest.mark.parametrize("braco,ultimo", [("B3F", []), ("B3FR", []), ("B3FRD", [10.0])])
def test_o_passo_do_cco_so_sai_da_disputa_no_b3frd(braco, ultimo):
    enviados, decisao = aceitos(braco, PASSO_DO_CCO)
    assert enviados[2] == ultimo
    assert ("return_steps_yielded" in decisao) == (braco == "B3FRD")


def test_no_b3fr_o_passo_do_cco_segura_a_volta_mesmo_depois_de_1_s():
    depois = [*PASSO_DO_CCO, (2600, [(BF, 10.0, 70)])]
    _, decisao = aceitos("B3FR", depois)
    assert decisao["rejections"][0]["detail"] == "incumbent kept"


def test_o_corte_da_xapp_mais_prioritaria_continua_na_disputa():
    corte = [(1000, [(CCO, 7.0, 75)]), (1200, [(BF, 10.0, 70)]), (2400, [(BF, 10.0, 70)])]
    assert aceitos("B3FRD", corte)[0] == aceitos("B3FR", corte)[0] == [[7.0], [], []]


def test_um_pedido_de_corte_na_janela_mantem_a_disputa_de_sempre():
    passos = [*PASSO_DO_CCO[:2], (1400, [(BF, 10.0, 70), ("energysaver", 4.0, 60)])]
    assert aceitos("B3FRD", passos)[0] == aceitos("B3FR", passos)[0]
    assert "return_steps_yielded" not in aceitos("B3FRD", passos)[1]


def test_volta_completa_deixa_de_ser_passo():
    """Em 10 dBm a volta acabou: um valor acima disputa com o que está em vigor, como sempre."""
    passos = [*PASSO_DO_CCO[:2], (1400, [(CCO, 10.0, 75)]), (2600, [(BF, 13.0, 70)])]
    assert aceitos("B3FRD", passos)[0] == aceitos("B3FR", passos)[0]
    assert "return_steps_yielded" not in aceitos("B3FRD", passos)[1]


def test_dois_passos_seguidos_da_volta():
    passos = [(1000, [(BF, 1.0, 70)]), (1200, [(CCO, 4.0, 75)]), (1400, [(BF, 7.0, 70)]), (1600, [(BF, 10.0, 70)])]
    assert aceitos("B3FRD", passos)[0] == [[1.0], [4.0], [7.0], [10.0]]
