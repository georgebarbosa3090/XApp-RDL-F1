# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 22: termo de SLA medido por fatia (B3F) e critério da campanha, só com medidas reais."""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.closed_loop import comparar_pr22 as p
from scripts.closed_loop import refazer_b3f as rf
from src.closed_loop.window_decision import DEFAULT_ARM, WindowBaseline
from src.core.reasoning import Reasoning
from src.core.slice_throughput import SliceThroughput
from tests.dados_locais import RUNS

ROOT = Path(__file__).resolve().parents[2]
PR18 = json.loads((ROOT / "reports/avaliacao/rdl_n1_pr18_resultado_20261224.json").read_text(encoding="utf-8"))["execucoes"]


def pedido(nome, teto, parametro="PRB_QUOTA"):
    return SimpleNamespace(action_id=nome, node_id="gnb_0", parameter=parametro, value=teto)


def janelas(run):
    linhas = (RUNS / run / "raw/closed_loop_log.jsonl").read_text(encoding="utf-8").splitlines()
    return [w["kpm"] for w in map(json.loads, linhas) if w["type"] == "window"]


def notas(run, alto):
    """Notas do teto alto e do de 40 % na primeira janela em que as duas têm previsão."""
    m = SliceThroughput()
    for kpm in janelas(run):
        m.observe(kpm)
        s = m.service_scores([pedido("alto", alto), pedido("baixo", 40.0)])
        if s and {alto, 40.0} <= {c for c, _, _ in m.measured("gnb_0")}:
            return s
    return None


def test_a_nota_segue_o_sentido_medido_em_cada_carga():
    s8, s8c = notas("pr18_S8_B2_seed18401", 79.0), notas("pr18_S8Cx04_B3_seed18401", 64.0)
    assert s8["baixo"] > s8["alto"]                      # célula saturada: o teto alto tira da URLLC
    assert s8c["alto"] > s8c["baixo"]                    # a eMBB é que falta: baixar o teto é errado


def test_sem_medida_vale_o_termo_original():
    m = SliceThroughput()
    assert m.service_scores([pedido("a", 79.0), pedido("b", 40.0)]) is None
    for kpm in janelas("pr18_S1_B3_seed18401"):          # sem fatiamento, nada é medido
        m.observe(kpm)
    assert m.measured("gnb_0") == [] and m.service_scores([pedido("a", 79.0)]) is None
    assert m.service_scores([pedido("a", 1.0, "TX_POWER")]) is None and m.service_scores([]) is None


@pytest.mark.parametrize("run,muda", [("pr18_S8_B3_seed18401", True), ("pr18_S1_B3_seed18403", False),
                                      ("pr18_S7_B3_seed18401", False)])
def test_decisoes_gravadas_refeitas(run, muda):
    r = rf.compara(RUNS / run)
    assert r["repete_o_gravado"] and r["janelas_com_proposta"] > 0 and (r["janelas_com_outra_decisao"] > 0) is muda
    if muda:
        assert r["primeira"]["com_b3f"] == ["isac_radar PRB_QUOTA 40"]


def linhas(novo):
    """Medidas reais do pré-registro 18, com as sementes daqui. O B3F repete o braço ``novo``; a S8E, que ele não rodou,
    repete a S8D."""
    out = []
    for c in p.CARGAS:
        for s in p.SEMENTES:
            for b in ("B2", "B3", "B3F"):
                origem = ("S8D" if c == "S8E" else c, s - 100, novo.get(c, "B3") if b == "B3F" else b)
                r = next(e for e in PR18 if (e["cenario"], e["semente"], e["braco"]) == origem)
                out.append({**r, "cenario": c, "semente": s, "braco": b})
    return out


def test_sem_mudanca_mantem_o_b3():
    c = p.decide(linhas({}))
    assert c["decisao"] == "manter o B3" and c["pioram"] == {}
    assert c["H22.1 (S8, melhor que o B3)"] == c["H22.4 (S8 e S8B, não perde do B2)"] == "refutada"


def test_ganho_no_s8_so_vira_proposta_com_a_carga_nova_e_sem_piora():
    c = p.decide(linhas({"S8": "B2"}))
    assert c["H22.1 (S8, melhor que o B3)"] == "confirmada" and c["decisao"] == "manter o B3"
    c = p.decide(linhas({k: "B2" for k in p.CARGAS}))    # agir como o B2 em tudo perde na S8C
    assert c["H22.4 (S8 e S8B, não perde do B2)"] == "confirmada"
    assert "satisfacao" in c["pioram"]["S8C"] and c["decisao"] == "manter o B3"


def test_falta_de_execucao_nao_vira_resposta():
    r = [x for x in linhas({}) if (x["cenario"], x["semente"], x["braco"]) != ("S8E", 18503, "B3F")]
    c = p.decide(r)
    assert c["H22.2 (S8E, carga nova, melhor que o B3)"] == "sem resposta" and c["cargas_incompletas"] == ["S8E"]
    assert "| S8E | satisfacao |" in p.tabela(r, c)


def test_so_as_sementes_do_desenho_e_o_plano_da_campanha():
    assert not p.na_comparacao("pr22_S8_B3F_seed18500") and p.na_comparacao("pr22_S8Ex04_B3F_seed18505")
    plano = subprocess.run(["bash", str(ROOT / "scripts/campanha_pr22.sh"), "listar"], capture_output=True, text=True,
                           check=True).stdout.split("\n")[:-1]
    assert len(plano) == len(set(plano)) == 75
    assert plano[:4] == ["S8 B2 18501", "S8 B3 18501", "S8 B3F 18501", "S8 B3 18502"]
    assert all(p.na_comparacao("pr22_{}_{}_seed{}".format(*x.split())) for x in plano)


def test_termo_medido_e_o_padrao_e_o_b3_continua_original(monkeypatch):
    """Decisão do autor de 2026-12-24: o padrão mudou; o que cada braço publicado faz, não."""
    monkeypatch.delenv("RDL_SLICE_SERVICE", raising=False)
    assert DEFAULT_ARM == "B3F"
    assert Reasoning(None).slice_service is not None and Reasoning(None).slice_throughput is None
    assert Reasoning(None, {"slice_service": False}).slice_service is None
    monkeypatch.setenv("RDL_SLICE_SERVICE", "false")
    assert Reasoning(None).slice_service is None
    monkeypatch.delenv("RDL_SLICE_SERVICE")
    for braco, ligado in (("B3", False), ("B3TR", False), ("B3F", True)):
        w = WindowBaseline(braco)
        try:
            assert (w.stream.app.reasoning.slice_service is not None) is ligado
        finally:
            w.close()
