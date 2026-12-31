# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 21: seleção dos controles, medida por grupo e critério, só com execuções reais do repositório."""
import csv
import json
from pathlib import Path

import pytest

from scripts.closed_loop import medir_dependencias as md
from tests.dados_locais import RUNS

ROOT = Path(__file__).resolve().parents[2]
S7, S8, S11 = "pr18_S7_B2_seed18401", "pr18_S8_B2_seed18401", "pr20r1_S11_B3_seed18001"


@pytest.fixture(scope="module")
def ex():
    return {n: md.Execucao(RUNS / n) for n in (S7, S8, S11)}


def test_so_entram_controles_que_mudam_o_valor_e_estao_isolados(ex):
    for n, x in ex.items():
        achados = list(x.eventos())
        assert achados, n
        for i, g, p, sinal in achados:
            assert i >= 20 and i + md.FIM <= x.fim and sinal in (1, -1)
            assert sum(abs(i - c[0]) <= 10 for c in x.controles) == 1
    potencia = {i: s for i, _, _, s in ex[S7].eventos()}
    assert potencia[22] == -1 and potencia[62] == 1          # 45 -> 5 dBm em 2,2 s; 5 -> 45 dBm em 6,2 s
    assert [c[3] for c in ex[S8].controles if c[0] >= 160][:2] == [40.0, 40.0]
    assert not [e for e in ex[S8].eventos() if e[0] >= 160]   # teto repetido (40 % de novo) não é mudança


def test_instantes_calmos_ficam_longe_de_todo_controle(ex):
    for x in ex.values():
        assert x.quietos and all(abs(i - c[0]) > 10 for i in x.quietos for c in x.controles)


def test_vazao_da_celula_e_a_soma_dos_bytes_do_csv(ex):
    with (RUNS / S7 / "raw/rdl_kpi_por_ue.csv").open(encoding="utf-8") as fh:
        bytes_ = sum(float(r["rx_bytes"]) for r in csv.DictReader(fh)
                     if 40 < round(float(r["t_end_s"]) * 10) <= 48 and ex[S7].gnb_da_celula[int(r["cell_id"])] == 0)
    assert ex[S7].valor(("gnb", 0), "vazao", 40, 48) == pytest.approx(bytes_ * 8 / 0.8 / 1e6)


def test_grupos_por_fatia_e_por_usuario(ex):
    i, g, p, _ = next(ex[S8].eventos())
    grupos = ex[S8].grupos(i, g, p)
    assert grupos["fatia_1"] == ("ue", [1]) and grupos["fatia_2"] == ("ue", [2])
    x = ex[S11]
    for i, g, p, _ in x.eventos():
        grupos = x.grupos(i, g, p)
        assert all(x.serve[u][i] == g != x.serve[u][i + 4] for u in grupos.get("ue_movido", ("", []))[1])
        assert not set(grupos.get("ue_movido", ("", []))[1]) & set(grupos.get("ue_que_fica", ("", []))[1])


def test_a_contagem_nao_mostra_efeito():
    for e in md.mede(RUNS / S7, True):
        assert not {"z", "delta", "ruido"} & set(e)


def test_criterio_com_os_valores_publicados_do_pre_registro_20():
    v = json.loads((ROOT / "reports/avaliacao/rdl_n1_pr20_resultado_20261224.json").read_text(encoding="utf-8"))["criterio"]["atraso_ms"]
    r1 = {("S11", str(s)): x for s, x in zip(range(18001, 18006), v["r1"])}
    dif = {("S11", str(s)): x for s, x in zip(range(18001, 18006), v["diferencas"])}
    assert md.passa(r1) is True                                 # cinco valores do mesmo sinal, todos acima de 1,5
    assert md.passa({k: -x for k, x in r1.items()}) is True     # o sentido contrário também é um sentido
    assert md.passa(dif) is False                               # sinais misturados e mediana zero
    assert md.passa(dict(list(r1.items())[:4])) is None         # quatro sementes: sem resposta


def test_repeticoes_da_mesma_semente_valem_por_uma():
    v = json.loads((ROOT / "reports/avaliacao/rdl_n1_pr20_resultado_20261224.json").read_text(encoding="utf-8"))["execucoes"]
    medidas = [{"cenario": "S11", "semente": e["execucao"][-5:], "z": e["delay_conflict_ms"]} for e in v]
    assert len(medidas) == 15 and len(md.resume(medidas)) == 5


def test_sem_medida_nao_ha_veredito():
    assert {md.hipoteses({})[h] for h in ("H21.1", "H21.2", "H21.3")} == {"sem resposta"}
