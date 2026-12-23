"""Critério da H14.4 (scripts/closed_loop/comparar_pr13b.py). Vazão e atraso são de execuções gravadas do pré-registro 10."""

import json
from pathlib import Path

from scripts.closed_loop import comparar_pr13b as p
from tests.dados_locais import raiz

ROOT = Path(__file__).resolve().parents[2]
CATALOG = json.loads((ROOT / "simulations/ns3/conflicts/catalog.json").read_text(encoding="utf-8"))["scenarios"]


def rows(with_rules="B3", without="B1", same_decisions=False):
    """Medidas reais de dois braços da malha aberta (sementes 11001 a 11005), nos lugares do B3 e do B3C."""
    out = []
    for c in p.CENARIOS:
        for i, seed in enumerate(p.SEMENTES):
            for arm, source in ((p.COM, with_rules), (p.SEM, without)):
                csv = raiz() / f"experiments/runs/nr_{c}_{source}_seed{11001 + i}/raw/rdl_kpi_timeseries.csv"
                thp, delay = p.malha_aberta.window_stats(p.malha_aberta.read_csv(csv), *CATALOG[c]["conflict_window_s"])
                out.append({"cenario": c, "semente": seed, "braco": arm, "valida": True, "thp_conflict": thp,
                            "delay_conflict_ms": delay, "decisoes": {} if same_decisions else {"braco": arm},
                            "regras": {}})
    return out


def test_only_the_design_enters():
    assert p.NOME.search("pr13b_S13_B3C_seed18001").groups() == ("S13", "B3C", "18001")
    assert p.na_comparacao("pr13b_G2_B3_seed18005") and not p.na_comparacao("pr13b_G2_B3C_seed18000")
    assert not p.na_comparacao("pr13b_S15_B3_seed18001") and not p.na_comparacao("pr18_S8_B3_seed18401")


def test_verdict_with_recorded_measures():
    c = p.decide(rows())["cenarios"]
    assert c["S13"]["resultado"] == "atende" and c["S13"]["vazao_mbps"]["relativa"] > 0
    swapped = p.decide(rows("B1", "B3"))
    assert swapped["cenarios"]["S13"]["resultado"] == "não atende"
    assert next(iter(swapped.values())) == "refutada"


def test_equal_decisions_are_not_evidence_and_missing_runs_give_no_answer():
    equal = rows("B3", "B3", same_decisions=True)
    c = p.decide(equal)
    assert next(iter(c.values())) == "sem efeito a medir"
    c = p.decide([r for r in equal if (r["cenario"], r["semente"], r["braco"]) != ("G2", 18003, "B3C")])
    assert next(iter(c.values())) == "sem resposta" and c["cenarios"]["G2"]["faltam"] == ["B3C 18003"]


def test_margins_are_five_and_ten_percent():
    assert p.criterio({"relativa": -0.05}, {"relativa": 0.10})
    assert not p.criterio({"relativa": -0.051}, {"relativa": 0}) and not p.criterio({"relativa": 0}, {"relativa": 0.101})


def test_inter_cell_windows_from_a_recorded_run():
    log = raiz() / "experiments/runs/cl_s9s15_S13_B3_completo_seed16911/raw/closed_loop_log.jsonl"
    windows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    ev = [{"event": "window_decision", "decision": w["decision"]} for w in windows if w["type"] == "window"]
    expected = sum(any(r["conflict_type"] == "INTER_CELL" for r in e["decision"].get("resolutions") or []) for e in ev)
    assert p.regras_entre_celulas(ev)["janelas_com_conflito"] == expected
