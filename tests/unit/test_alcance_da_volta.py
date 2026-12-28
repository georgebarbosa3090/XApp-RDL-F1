# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Perdas de célula que a volta livre da disputa alcançaria (achado 119)."""

from scripts.closed_loop import alcance_da_volta as av
from tests.unit.test_recusas_da_volta import serie

PEDIDOS = {4: (4.0, None, None), 5: (7.0, None, None), 7: (10.0, "LOST_ARBITRATION", "cco-g0-TX_POWER-1.2-1")}
POTENCIA = {5: 4.0, 6: 7.0}


def um(escolhidos, potencia=POTENCIA):
    janelas = serie(potencia, PEDIDOS, perde_em=16)
    return av.alcance(janelas, [set(escolhidos.get(i, ())) for i in range(len(janelas))])[0]


def test_volta_aceita_logo_depois_do_corte():
    r = um({4: ["bf-4"], 5: ["bf-5"], 7: ["bf-7"]})
    assert (r["corte_s"], r["volta_em_s"], r["alcancada"]) == (1.0, 0.6, "sim")


def test_volta_que_o_braco_tambem_recusa():
    r = um({4: ["bf-4"], 5: ["bf-5"]})
    assert (r["volta_em_s"], r["alcancada"]) == (None, "não")


def test_potencia_refeita_diferente_antes_do_corte_nao_conta():
    potencia, pedidos = {5: 4.0, 6: 7.0}, {2: (7.0, "HYSTERESIS", None), **PEDIDOS}
    janelas = serie(potencia, pedidos, perde_em=16)
    r = av.alcance(janelas, [{f"bf-{i}"} if i in pedidos else set() for i in range(len(janelas))])[0]
    assert r["alcancada"] == "indefinido"
