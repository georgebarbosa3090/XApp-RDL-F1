# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Pré-registro 36: sementes e prefixos próprios, canal corrigido obrigatório e conferência do canal entre os braços."""

import json
from pathlib import Path

import pytest

from scripts.closed_loop import comparar_pr35 as antigo
from scripts.closed_loop import comparar_pr36 as a

ROOT = Path(__file__).resolve().parents[2]


def campanha(sinr):
    return [{"braco": b, "semente": s, "valida": True, "satisfacao": 0.5, "reversoes": {"total": 4}, "trocas": [[4000, 16, 9]] * (b == "troca"),
             "difere_do_b2_ms": 6000, "sinr": {(k, 16): 20.0 + sinr * (b == "troca") for k in range(4200, 8001, 200)},
             "kpi": {(k / 10, 16): ("1", "0") for k in range(300)}} for b, s in a.plano()]


def test_plano_proprio_sem_mudar_o_do_35():
    assert sorted({s for _, s in a.plano()}) == list(range(36001, 36006)) and len(set(a.plano())) == 10
    assert sorted({s for _, s in antigo.plano()}) == list(range(35001, 35006)) and antigo.PREFIXO["troca"] == "pr35t"
    assert a.da_campanha("pr36f_S6Gx06_N12_seed36001")
    for nome in ("pr36f_S6Gx06_N12_seed36000", "pr35t_S6Gx06_N12_seed35001", "canal_S6Gx06_N12_seed34100"):
        assert not a.da_campanha(nome)


@pytest.mark.parametrize("sinr,h1,conclusao", [
    (4, "confirmada", "propor a campanha da RDL contra a prioridade estática no S6G"),
    (-4, "refutada", "rever a regra da Beamformer antes de outra campanha com feixes")])
def test_hipoteses_com_o_numero_novo(sinr, h1, conclusao):
    d = a.decide(campanha(sinr))
    assert [v for k, v in d.items() if k.startswith("H36.")] == [h1, "refutada", "confirmada"] and d["conclusao"] == conclusao
    assert not any(k.startswith("H35") for k in d)


def test_o_cenario_tem_o_canal_exigido(tmp_path, monkeypatch):
    cen = json.loads((ROOT / "simulations/nori/cenarios/S6G.json").read_text(encoding="utf-8"))
    assert cen["radio"]["atualizacaoCanalMs"] == a.CANAL_MS
    monkeypatch.setattr(a.conta, "analisa", lambda run: {"valida": True})
    (tmp_path / "raw").mkdir()
    arq = tmp_path / "raw/cenario_resolvido.json"
    arq.write_text(json.dumps(cen), encoding="utf-8")
    manifesto = tmp_path / "execution_manifest.json"
    manifesto.write_text(json.dumps({"nori_patches": [{"file": "0014-x.patch"}]}), encoding="utf-8")
    assert a.analisa(tmp_path)["problemas"] == ["NORI sem os patches 0015"]
    manifesto.write_text(json.dumps({"nori_patches": [{"file": "0014-x.patch"}, {"file": "0015-y.patch"}]}), encoding="utf-8")
    assert a.analisa(tmp_path)["valida"]
    del cen["radio"]["atualizacaoCanalMs"]
    arq.write_text(json.dumps(cen), encoding="utf-8")
    assert not a.analisa(tmp_path)["valida"]


def test_mesmo_canal_nao_depende_da_potencia_da_celula():
    fixo = {(2200, 16): ("g1", 5, {5: -80.0, 6: -90.0}, 10.0), (2400, 16): ("g1", 5, {5: -80.0, 6: -90.0}, 10.0)}
    troca = {(2200, 16): ("g1", 5, {5: -83.0, 6: -93.0}, 7.0), (2400, 16): ("g1", 6, {5: -95.0, 6: -82.0}, 12.0)}
    assert a.mesmo_canal(troca, fixo) == (1, 2)
    assert a.confere_canal({36001: (troca, fixo)}) == {36001: {"amostras": 2, "mesmo_canal": 0.5, "feixes_diferentes": 1,
                                                              "prometido_db": -2.0, "obtido_db": 2.0}}
    assert a.mesmo_canal({(1, 1): ("g2", 5, {5: 1, 6: 2}, 1)}, {(1, 1): ("g1", 5, {5: 1, 6: 2}, 1)}) == (0, 0)
