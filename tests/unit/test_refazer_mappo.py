"""Regra do pré-registro 23: uma variação roda no degrau em que alguma execução que conta teve outra decisão."""
from scripts.closed_loop import refazer_mappo as r


def linha(cenario, repete=True, **janelas):
    return {"execucao": f"x_{cenario}", "cenario": cenario, "repete_o_gravado": repete,
            "variacoes": {n: {"janelas_com_outra_decisao": janelas.get(n.replace(".", "_"), 0)} for n in r.VARIACOES}}


def test_only_variations_that_change_a_decision_run_and_only_in_that_step():
    v = r.resume([linha("S6Ex06"), linha("S6Ex12", limiar_1_2=3), linha("S6Ex12", nao_treinada=1)])["variacoes"]
    assert v["limiar_1.2"]["roda_em"] == ["S6Ex12"] == v["nao_treinada"]["roda_em"]
    assert v["limiar_2.4"]["roda_em"] == v["confianca_0"]["roda_em"] == []


def test_run_that_does_not_repeat_does_not_count():
    fora = [linha("S6Ex12", repete=False, limiar_1_2=3)]
    assert r.resume(fora)["contam"] == 0 and r.resume(fora)["variacoes"]["limiar_1.2"]["roda_em"] == []
    assert r.resume(fora, outra_politica=True)["variacoes"]["limiar_1.2"]["roda_em"] == ["S6Ex12"]


def test_names_and_environment():
    assert r.NOME.search("pr23_S6Ex08_N12_seed9903").groups() == ("S6Ex08", "9903")
    assert r.selecoes("a.json", None)["CARDL_FAMILIES_SELECTION"] == "off"
