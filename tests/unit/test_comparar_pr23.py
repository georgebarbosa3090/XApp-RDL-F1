"""Critério do pré-registro 23 (scripts/closed_loop/comparar_pr23.py), com as medidas reais do pré-registro 19."""
import json
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr23 as p

PR19 = json.loads((Path(__file__).resolve().parents[2] / "reports/avaliacao/rdl_n1_pr19_resultado_20261225.json")
                  .read_text(encoding="utf-8"))


def medidas(variacao):
    """As execuções reais do pré-registro 19, com o B2 no lugar da referência e o B3 no da variação: a conta aqui tem de
    dar os vereditos já publicados lá."""
    papel = {"B2": p.REF, "B3": variacao}
    return [{**r, "variacao": papel[r["braco"]], "semente": r["semente"] - 19100 + 9900} for r in PR19["execucoes"]]


@pytest.mark.parametrize("variacao", p.VARIACOES)
def test_same_measures_give_the_published_verdicts(variacao):
    linhas = medidas(variacao)
    comp = p.decide(linhas)["comparacoes"][variacao]
    for degrau in p.DEGRAUS:
        for medida, publicado in PR19["criterio"]["comparacoes"][str(degrau)].items():
            c = comp[degrau][medida]
            assert c["veredito"] == publicado["veredito"], (degrau, medida)
            assert c.get("media") == publicado.get("media") and c.get("ic95") == publicado.get("ic95")


def test_hypotheses_follow_the_satisfaction_verdict():
    nt, ajuste = p.decide(medidas("nt")), p.decide(medidas("limiar12"))
    for n in p.DEGRAUS:
        v = PR19["criterio"]["comparacoes"][str(n)]["satisfacao"]["veredito"]
        assert v != "incompleto"
        assert nt[p.H1][n] == ("confirmada" if v == "pior" else "refutada")
        assert ajuste[p.H2]["limiar12"][n] == ("confirmada" if v == "igual" else "refutada")
    assert set(nt[p.H2]["conf0"].values()) == {"não rodou"} == set(ajuste[p.H1].values())
    inseguros = sum(r["comandos_inseguros_na_captura"] for r in PR19["execucoes"])
    assert nt[p.H3] == ("refutada" if inseguros else "confirmada")
    assert "| nt | 8 | satisfacao |" in p.tabela(medidas("nt"), nt) and "conf0" not in p.tabela(medidas("nt"), nt)


def test_missing_run_leaves_the_step_unanswered():
    linhas = [r for r in medidas("nt") if (r["variacao"], r["xapps"], r["semente"]) != ("nt", 8, 9903)]
    c = p.decide(linhas)
    assert c[p.H1][8] == "sem resposta" and c[p.H1][10] != "sem resposta" and c[p.H3] in ("sem resposta", "refutada")


def test_only_registered_runs_enter():
    for nome in ("pr23ref_S6Ex06_N12_seed9901", "pr23limiar12_S6Ex12_N12_seed9905"):
        assert p.NOME.match(nome)
    for nome in ("val_pr23ref_S6Ex06_N12_seed9900", "s6e_p1_S6Ex06_N12_seed9901", "pr23ref_S6Ex04_N12_seed9901",
                 "pr23ref_S6Ex06_N12_seed9901__20261226T134332Z"):
        assert not p.NOME.match(nome)
        with pytest.raises(SystemExit):
            p.analisa(Path(nome))
