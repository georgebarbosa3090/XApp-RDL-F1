"""Critério do pré-registro 18 (scripts/closed_loop/comparar_pr18.py). Os valores são os do pré-registro 17."""

import json
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr18 as p

ROOT = Path(__file__).resolve().parents[2]
RUNS = json.loads((ROOT / "reports/avaliacao/rdl_n1_pr17_resultado_20261223.json").read_text(encoding="utf-8"))["execucoes"]


def rows(new="B2"):
    """Medidas reais do B2 e do B3 (pré-registro 17), renumeradas para as sementes daqui; o B3TR repete o braço ``new``.
    S8B a S8D e a segunda metade do S1 não existem lá: repetem o S8 e as cinco sementes do S1."""
    out = []
    for c in p.CENARIOS:
        source = "S8" if c.startswith("S8") else c
        for i, seed in enumerate(p.SEMENTES[c]):
            for arm in ("B2", "B3", "B3TR"):
                r = next(e for e in RUNS if (e["cenario"], e["semente"], e["braco"])
                         == (source, 18301 + i % 5, new if arm == "B3TR" else arm))
                out.append({**r, "cenario": c, "semente": seed, "braco": arm})
    return out


def test_names():
    assert p.NOME.search("pr18_S8Cx04_B3TR_seed18401").groups() == ("S8C", "B3TR", "18401")
    assert p.NOME.search("pr18_S1_B3_seed18410").groups() == ("S1", "B3", "18410")


def test_validation_seed_stays_out():
    assert not p.na_comparacao("pr18_S8_B3TR_seed18400") and not p.na_comparacao("pr18_S8_B3_seed18406")
    assert p.na_comparacao("pr18_S1_B3_seed18410") and p.na_comparacao("pr18_S8Dx04_B2_seed18405")


def test_acting_like_static_priority_wins_s8_and_s1_but_fails_safety():
    c = p.decide(rows("B2"))
    assert c["H18.1 (S8, termo de vazão)"] == "confirmada"
    h2 = c["H18.2 (S1, trava)"]
    assert h2["sementes_com_trava_no_B3"] == [18404, 18405, 18409, 18410] and h2["resultado"] == "confirmada"
    assert c["comandos_inseguros_B3TR"] > 0 and c["H18.3 (nada piora e nenhum comando inseguro)"] == "refutada"
    assert c["retorno na trava"] == c["termo de vazão medido"] == "manter o B3"


def test_no_change_is_refuted_and_missing_runs_give_no_answer():
    same = rows("B3")
    c = p.decide(same)
    assert (c["H18.1 (S8, termo de vazão)"], c["H18.2 (S1, trava)"]["resultado"]) == ("refutada", "refutada")
    assert c["H18.3 (nada piora e nenhum comando inseguro)"] == "confirmada" and c["retorno na trava"] == "manter o B3"
    c = p.decide([r for r in same if (r["cenario"], r["semente"], r["braco"]) not in {("S8", 18403, "B3TR"),
                                                                                    ("S1", 18401, "B3")}])
    assert c["H18.1 (S8, termo de vazão)"] == c["H18.2 (S1, trava)"]["resultado"] == "sem resposta"
    assert c["cenarios_incompletos"] == ["S8", "S1"] and "| S8 | satisfacao |" in p.tabela(same, c)


def test_one_correction_can_be_proposed_without_the_other():
    b2 = {(r["cenario"], r["semente"]): r for r in rows("B2") if r["braco"] == "B3TR"}
    mixed = [b2[r["cenario"], r["semente"]] if r["braco"] == "B3TR" and r["cenario"].startswith("S8") else r
             for r in rows("B3")]
    c = p.decide(mixed)
    # sair do teto em que o B3 fica preso custa uma reversão por execução, que é tolerada; duas, não
    assert c["comparacoes"]["S8"]["reversoes"]["B3"]["media"] == 1 and c["pioram"] == {}
    assert (c["termo de vazão medido"], c["retorno na trava"]) == ("propor", "manter o B3")
    twice = [{**r, "reversoes": {"total": 2}} if (r["cenario"], r["braco"]) == ("S8", "B3TR") else r for r in mixed]
    c = p.decide(twice)
    assert c["pioram"] == {"S8": ["reversoes"]} and c["termo de vazão medido"] == "manter o B3"


def test_which_correction_acted():
    ev = [{"event": "window_decision", "decision": {"resolutions": [{"throughput_term": "measured"}, {}],
                                                     "service_returns": [{"action_id": "a", "after_ms": 200.0}]}}]
    assert p.correcoes(ev) == {"termo_medido": 1, "termo_original": 0, "retornos_na_trava": 1}


@pytest.mark.parametrize("scenario,n", [("S1", 10), ("S8", 5)])
def test_seeds(scenario, n):
    assert len(p.SEMENTES[scenario]) == n
