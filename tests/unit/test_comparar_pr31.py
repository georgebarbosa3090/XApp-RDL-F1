"""Critério do pré-registro 31 (scripts/closed_loop/comparar_pr31.py): as mudanças partem do resultado publicado do 19."""

import json
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr31 as p

PR19 = Path(__file__).resolve().parents[2] / "reports/avaliacao/rdl_n1_pr19_resultado_20261225.json"
H1, H2, H3, H4 = ("H31.1 (B3F atende melhor que B2, por degrau)", "H31.2 (B3F com menos reversões que B2, por degrau)",
                  "H31.3 (nenhum comando inseguro do B3F)", "H31.4 (toda decisão do B3F cabe na janela)")


@pytest.fixture
def linhas():
    """As 20 execuções medidas com 6 e 12 xApps, postas nos lugares de 20 e 30 só para exercitar a conta."""
    out = []
    for r in json.loads(PR19.read_text(encoding="utf-8"))["execucoes"]:
        if r["xapps"] in (6, 12):
            out.append({**r, "xapps": {6: 20, 12: 30}[r["xapps"]], "semente": r["semente"] - 19100 + 31000,
                        "braco": {"B3": "B3F"}.get(r["braco"], r["braco"])})
    assert len(out) == 20
    return out


def test_names():
    assert p.na_comparacao("pr31_S6Ex20_B3F_seed31001") and p.na_comparacao("pr31_S6Ex30_B2_seed31005")
    for name in ("pr31_S6Ex20_B3F_seed31000", "pr31_S6Ex12_B2_seed31001", "pr31_S6Ex20_B3_seed31001"):
        assert not p.na_comparacao(name)


def test_same_verdicts_as_the_published_result(linhas):
    c = p.decide(linhas)
    assert c[H1] == {20: "refutada", 30: "confirmada"}                 # 6 xApps: igual; 12 xApps: +0,089
    assert c["comparacoes"][30]["satisfacao"]["media"] == pytest.approx(0.089, abs=0.001)
    assert c[H3] == "confirmada" and c["comandos_inseguros"]["B2"][30] == 26 and not c["degraus_incompletos"]
    assert "| 30 | satisfacao |" in p.tabela(linhas, c)


def test_missing_run_leaves_only_its_step_without_answer(linhas):
    c = p.decide([r for r in linhas if (r["xapps"], r["semente"], r["braco"]) != (20, 31003, "B2")])
    assert c[H1] == {20: "sem resposta", 30: "confirmada"} and c[H2][20] == c[H3] == c[H4] == "sem resposta"


def test_one_unsafe_command_or_one_slow_decision_refutes(linhas):
    alvo = next(r for r in linhas if r["braco"] == "B3F")
    alvo["comandos_inseguros_na_captura"] = 1
    alvo["decisao_ms"] = {**alvo["decisao_ms"], "maximo": p.JANELA_MS + 1}
    c = p.decide(linhas)
    assert c[H3] == c[H4] == "refutada"
