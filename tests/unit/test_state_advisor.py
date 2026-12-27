# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Consulta ao grafo de estado antes da decisão (braço B3FG)."""

import pytest

from src.conflict_types import XAppAction
from src.core.inter_cell import InterCellRules
from src.core.state_advisor import HANDOVER_INTO_FULL_CELL, NO_NEIGHBOR_CAPACITY, StateAdvisor
from src.core.state_graph import StateGraph
from src.greenran.common import CellSample, UeKpi

VIZINHAS = {"gnb_0": {"gnb_1", "gnb_2"}, "gnb_1": {"gnb_0"}, "gnb_2": {"gnb_0"}}


def rede(cargas, ues, dormindo=()):
    """``ues``: (id, célula, vazão, {célula: RSRP})."""
    s = {c: CellSample(c, 1.0, load_pct=v) for c, v in cargas.items()}
    for ue, c, thp, rsrp in ues:
        s[c].ues.append(UeKpi(str(ue), c, 10.0, rsrp, thp, 1))
    g = StateGraph("t")
    g.observe(1000, s, {c: {"sleeping": c in dormindo} for c in cargas}, VIZINHAS)
    return g.current()


def pede(no, parametro, valor, prio=50, ue=None, nome="a"):
    return XAppAction(xapp_id="x", node_id=no, parameter=parametro, value=valor, priority=prio, action_id=nome, ue_id=ue)


def consulta(grafo, *acoes, **kw):
    adv = StateAdvisor(InterCellRules(neighbors=VIZINHAS), lambda: grafo, **kw)
    return [(a.action_id, r) for a, r in adv.review(acoes)], adv.last


UES = [(1, "gnb_0", 3.0, {"gnb_0": -80, "gnb_1": -90, "gnb_2": -95}), (2, "gnb_0", 1.0, {"gnb_0": -80, "gnb_1": -99, "gnb_2": -91}),
       (3, "gnb_1", 5.0, {"gnb_1": -80})]


def test_handover_para_celula_cheia_e_recusado_e_com_folga_passa():
    cheia, log = consulta(rede({"gnb_0": 40.0, "gnb_1": 70.0, "gnb_2": 10.0}, UES), pede("gnb_0", "HANDOVER", 1, ue=1))
    assert cheia and HANDOVER_INTO_FULL_CELL in cheia[0][1] and log[0]["projected_pct"] == 100.0   # 70 + 40 x 3/4
    livre, log = consulta(rede({"gnb_0": 40.0, "gnb_1": 50.0, "gnb_2": 10.0}, UES), pede("gnb_0", "HANDOVER", 1, ue=1))
    assert not livre and log[0]["result"] == "allowed"


def test_origem_ainda_mais_carregada_libera_o_handover():
    # destino passaria de 90 %, mas fica abaixo da origem: mover ainda alivia
    recusadas, _ = consulta(rede({"gnb_0": 100.0, "gnb_1": 70.0, "gnb_2": 10.0}, UES), pede("gnb_0", "HANDOVER", 1, ue=2))
    assert not recusadas


def test_mudancas_aceitas_contam_na_seguinte_por_prioridade():
    g = rede({"gnb_0": 40.0, "gnb_1": 55.0, "gnb_2": 10.0}, UES)
    recusadas, _ = consulta(g, pede("gnb_0", "HANDOVER", 1, prio=40, ue=2, nome="baixa"),
                            pede("gnb_0", "HANDOVER", 1, prio=80, ue=1, nome="alta"))
    assert [i for i, _ in recusadas] == ["baixa"]                    # 55 + 30 passa; + 10 chega a 95


def test_desligar_celula_so_com_folga_nas_vizinhas():
    recusadas, log = consulta(rede({"gnb_0": 40.0, "gnb_1": 70.0, "gnb_2": 10.0}, UES), pede("gnb_0", "CELL_STATE", 0))
    assert NO_NEIGHBOR_CAPACITY in recusadas[0][1] and log[0]["cell"] == "gnb_1"
    livre, _ = consulta(rede({"gnb_0": 40.0, "gnb_1": 50.0, "gnb_2": 10.0}, UES), pede("gnb_0", "CELL_STATE", 0))
    assert not livre


def test_vizinha_dormindo_nao_recebe():
    g = rede({"gnb_0": 40.0, "gnb_1": 0.0, "gnb_2": 60.0}, UES[:2], dormindo=("gnb_1",))
    recusadas, log = consulta(g, pede("gnb_0", "CELL_STATE", 0))
    assert recusadas and log[0]["cell"] == "gnb_2"


@pytest.mark.parametrize("grafo", [None, rede({"gnb_0": 40.0, "gnb_1": None, "gnb_2": 10.0}, UES)])
def test_sem_estado_ou_sem_medida_vale_a_regra_atual(grafo):
    recusadas, log = consulta(grafo, pede("gnb_0", "HANDOVER", 1, ue=1))
    assert not recusadas and log[0]["result"] == "no_opinion"


def test_so_pergunta_o_que_muda_ue_de_celula_e_ignora_evento_do_cenario():
    g = rede({"gnb_0": 40.0, "gnb_1": 95.0, "gnb_2": 95.0}, UES)
    assert consulta(g, pede("gnb_0", "PRB_QUOTA", 10), pede("gnb_0", "TX_POWER", 40), pede("gnb_0", "CELL_STATE", 1)) == ([], [])
    adv = StateAdvisor(InterCellRules(neighbors=VIZINHAS), lambda: g)
    adv.exempt = {"falha"}
    assert adv.review([pede("gnb_0", "CELL_STATE", 0, nome="falha")]) == []


def test_o_braco_recusa_antes_da_disputa_e_registra(monkeypatch):
    """B3FG no pipeline real: a recusada não disputa, sai com o motivo, e o B3F segue sem consultar."""
    from src.closed_loop.window_decision import WindowBaseline
    grupo = [{"t": 1.0, "xapp_id": "ts", "gnb": 0, "parameter": "HANDOVER", "value": 1.0, "priority": 60, "ue": 1, "id": "ho",
              "node_id": "gnb_0"}]
    grafo = rede({"gnb_0": 40.0, "gnb_1": 95.0, "gnb_2": 10.0}, UES)
    for braco, esperado in (("B3F", ["ho"]), ("B3FG", [])):
        w = WindowBaseline(braco)
        try:
            app = w.stream.app
            assert (app.state_advisor is not None) == (braco == "B3FG")
            if app.state_advisor is not None:
                app.state_advisor.source = lambda: grafo
            escolhidas, registro = w.decide(grupo, 1.0)
        finally:
            w.close()
        assert [e["id"] for e in escolhidas] == esperado
        assert ("state_queries" in registro) == (braco == "B3FG")
    assert registro["rejections"][0]["reason"] == "SAFETY" and "state graph" in registro["rejections"][0]["detail"]


def test_o_criterio_de_campanha_conta_sementes_e_ignora_quem_nao_repete():
    from scripts.closed_loop.refazer_grafo import resume

    def linha(semente, muda, repete=True):
        return {"execucao": f"x{semente}", "campanha": "c", "cenario": "S5", "semente": semente, "repete_o_gravado": repete,
                "janelas_com_outra_decisao": muda, "consultas": {"allowed": 1}}
    quatro = [linha(s, int(s > 1)) for s in range(1, 6)]
    assert resume(quatro)["propor_campanha"] == ["S5"]
    assert resume([*quatro[:4], linha(5, 0)])["propor_campanha"] == []
    r = resume([*quatro[:4], linha(5, 1, repete=False)])
    assert r["propor_campanha"] == [] and r["nao_repetem"] == ["x5"]
