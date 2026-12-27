"""Critério do pré-registro 30 (scripts/closed_loop/comparar_pr30.py), com as medidas reais do pré-registro 19."""
import json
from pathlib import Path

from scripts.closed_loop import comparar_pr30 as p

ROOT = Path(__file__).resolve().parents[2]
PR19 = json.loads(next((ROOT / "reports/avaliacao").glob("rdl_n1_pr19*resultado*.json")).read_text(encoding="utf-8"))
REAIS = [r for r in PR19["execucoes"] if r["valida"] and r["braco"] == "B2" and r["xapps"] in p.DEGRAUS]


def linhas(tira=None):
    """As execuções B2 do pré-registro 19 nos dois braços: a diferença conhecida é zero."""
    return [{**r, "braco": b, "semente": r["semente"] - 19101 + 30001} for r in REAIS for b in p.BRACOS
            if (b, r["xapps"], r["semente"]) != tira]


def test_medidas_iguais_confirmam_e_par_que_falta_deixa_sem_resposta():
    assert len(REAIS) == 15
    h1, h2 = list(p.decide(linhas()).values())[:2]
    assert h1 == {8: "confirmada", 10: "confirmada", 12: "confirmada"}
    assert h2 == ("refutada" if any(r["comandos_inseguros_na_captura"] for r in REAIS) else "confirmada")
    h1 = list(p.decide(linhas(tira=("N12A", 10, 19103))).values())[0]
    assert h1 == {8: "confirmada", 10: "sem resposta", 12: "confirmada"}


def test_so_aceita_execucoes_da_campanha():
    assert p.NOME.match("pr30_S6Ex10_N12A_seed30001") and p.NOME.match("pr30_S6Ex08_N12_seed30005")
    for fora in ("val_pr30_S6Ex10_N12A_seed30000", "pr30_S6Ex06_N12_seed30001", "pr23ref_S6Ex10_N12_seed9901"):
        assert p.NOME.match(fora) is None
