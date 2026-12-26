"""xApp de teste da margem do A3 e a análise dela (docs/preregistros/24), com séries fabricadas de efeito conhecido."""

import gzip
import importlib.util
import json
import random
from pathlib import Path

import numpy as np
import pytest

from scripts.closed_loop import analisar_a3 as an
from src.closed_loop.ric_windows import RicWindows
from src.greenran.common import CellSample
from src.xapps.proprias import A3Probe

ROOT = Path(__file__).resolve().parents[2]
CONFLICTS = ROOT / "simulations/ns3/conflicts"


class _T:
    on_result = None

    def send(self, p):
        return True


@pytest.fixture(autouse=True)
def fewer_draws(monkeypatch):
    monkeypatch.setattr(an.ap, "SORTEIOS", 2000)


def play(seed, cells=2, seconds=30):
    """[(t em ms, propostas)] da xApp, uma decisão por janela de 0,2 s."""
    x = A3Probe(transport=_T(), rng=random.Random(seed))
    out = []
    for i in range(1, seconds * 5):
        for g in range(cells):
            x.observe(CellSample(f"gnb_{g}", i / 5, load_pct=50))
        props = x.decide(i / 5)
        if props:
            out.append((i * 200, props))
    return out


def test_pulses_reach_every_cell_and_leave_time_to_measure():
    assert A3Probe(transport=_T()).decide(10.0) == []
    gaps = set()
    for seed in range(20):
        ev = play(seed)
        assert ev[0][0] == 1000 and all({p["node_id"] for p in ps} == {"gnb_0", "gnb_1"} for _, ps in ev)
        assert [{p["value"] for p in ps} for _, ps in ev] == [{an.ALTA} if k % 2 == 0 else {an.BAIXA} for k in range(len(ev))]
        times = [t for t, _ in ev]
        high, low = np.diff(times)[::2], np.diff(times)[1::2]
        assert set(low) <= {1600} and high.min() >= 3000 and high.max() <= 5000
        gaps |= set(high)
    assert len(gaps) > 5                                                   # a espera é sorteada


def test_rdl_accepts_every_pulse():
    """Sozinha no RIC, a xApp não tem disputa: a RDL (B3) precisa liberar cada mudança em todas as células."""
    load = lambda f: json.loads((CONFLICTS / f).read_text(encoding="utf-8"))
    run = RicWindows("S5", "B3", load("catalog.json"), "teste-a3-probe", closed_loop=load("closed_loop.json"), proposals="xapps")
    meids = {g: f"gnb_268_341_{g + 1:08x}" for g in range(2)}
    try:
        for t, props in play(3):
            sent = [{**p, "node_id": meids[int(p["node_id"][-1])], "xapp_id": "a3_probe", "ue": -1} for p in props]
            out = run.decide(t, {m: {} for m in meids.values()}, sent)
            assert sorted((c["gnb"], c["parameter"], c["value"]) for c in out["controls"]) == \
                [(g, "A3_OFFSET", props[0]["value"]) for g in (0, 1)], t
    finally:
        run.close()


@pytest.mark.parametrize("name", ["S5x00", "S6Ex00"])
def test_step_00_deploys_only_the_probe(name):
    spec = importlib.util.spec_from_file_location("valores_ric_a3", ROOT / "scripts/closed_loop/valores_ric.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert [x["kind"] for x in mod.values(name, "xapps")["xapps"]] == ["a3_probe"] and mod.values(name, "assinaturas") == 2
    probe = mod.values(name, "sonda")["rc"]
    assert (probe["scenario"], probe["window"]["xapps"]) == (name[:-3], ["a3_probe"])


def run(seed, handover=True, gain=0.0):
    """20 UEs em duas células. A cada queda, dois UEs da borda trocam de célula e ganham ``gain`` de SINR em 0,4 s."""
    rng = np.random.default_rng(seed)
    n, ues = 151, 20
    kpi = 100 + rng.normal(0, 1, (4, ues, n))
    cel, vant = np.ones((ues, n)), np.full((ues, n), -20.0)
    vant[:4] = 3.0
    margin = [(t, ps[0]["value"], True) for t, ps in play(seed)]
    for t, value, _ in margin:
        i = t // 200
        if value == an.BAIXA:
            if handover:
                cel[:2, i + 2:] = 3 - cel[:2, i + 2:]
            kpi[2, :4, i + 2:i + 8] += gain
    return {"kpi": kpi, "cel": cel, "vant": vant, "margem": margin}


def campaign(**kw):
    return [((c, s), f"pr21_{c}x00_B3_seed{s}", an.medidas(run(100 * i + s, **kw))) for i, c in enumerate(("S5", "S6E")) for s in range(1, 6)]


def test_known_effect_on_the_border_is_found():
    res, d = an.compara(campaign(gain=8.0))
    assert d["controle_do_metodo"]["passa"] and res["borda", "L1M.DL-sinr"]["situacao"] == "passa"
    assert d["H24.1 (a margem move vazão ou PRB, como diz a tabela)"] == "refutada"
    assert d["H24.2 (a margem move SINR ou atraso, que a tabela não tem)"] == "confirmada"


def test_no_handover_means_no_answer():
    _, d = an.compara(campaign(handover=False, gain=8.0))
    assert not d["controle_do_metodo"]["passa"]
    assert {v for k, v in d.items() if k.startswith("H21")} == {"sem resposta"}


def test_no_effect_is_refuted_and_constant_kpi_is_kept():
    runs = campaign()
    assert not an.compara(runs)[1]["passam"]
    r = run(1)
    r["kpi"][2] = 40.0                                                     # não varia: o piso evita a exclusão (achado do pr20)
    r["kpi"][2][:4, [t // 200 + k for t, v, _ in r["margem"] if v == an.BAIXA for k in range(2, 8) if t // 200 + k < 151]] = 50.0
    z = [x["z"] for x in an.medidas(r)["linhas"] if x["chave"] == ("borda", "L1M.DL-sinr")]
    assert z and min(z) > 1


def test_counting_shows_no_effect_and_asks_for_more_runs():
    runs = campaign()
    assert all(x["basta"] for x in an.contar(runs).values()) and set(next(iter(an.contar(runs).values()))) == {"quedas", "grupos", "basta"}
    assert not any(x["basta"] for x in an.contar(runs[:7]).values())


def test_only_confirmed_and_isolated_pulses_count():
    r = run(1)
    pulses, quiet = an.instantes(r)
    times = [t for t, _, _ in r["margem"]]
    assert len(pulses) and all(min(abs(i * 200 - t) for t in times) > 1000 for i in quiet)
    first = next(k for k, m in enumerate(r["margem"]) if m[1] == an.BAIXA)
    r["margem"][first] = (*r["margem"][first][:2], False)                  # uma célula não confirmou
    assert len(an.instantes(r)[0]) == len(pulses) - 1


def test_reads_the_probe_file_and_refuses_other_controls(tmp_path):
    d = tmp_path / "pr21_S5x00_B3_seed1"
    (d / "ric").mkdir(parents=True)
    (d / "raw").mkdir()
    (d / "ric/conferencia.json").write_text('{"problemas": []}')
    (d / "raw/cenario_resolvido.json").write_text('{"janelaDecisao": 0.2, "simTime": 2, "gnbs": [{}, {}]}')
    ue = {"ue_id": 7, "DRB.UEThpDl": 5.0, "RF.RSRP.cell.1": -100.0, "RF.RSRP.cell.2": -97.0}
    control = {"event": "control_request", "t_ms": 1000, "parameter": "A3_OFFSET", "value": 6.0}
    ev = [{"event": "kpm", "meid": "gnb_268_341_00000001", "t_raw": 400, "ues": [ue]},
          {**control, "control_seq": 1, "cell_id": 1}, {**control, "control_seq": 2, "cell_id": 2},
          {"event": "control_outcome", "control_seq": 1, "outcome": "ACK"}, {"event": "control_outcome", "control_seq": 2, "outcome": "ACK"}]

    def write(events):
        with gzip.open(d / "ric/kpm-probe_events.jsonl.gz", "wt", encoding="utf-8") as fh:
            fh.writelines(json.dumps(e) + "\n" for e in events)

    write(ev)
    r = an.ler(d)
    assert (r["cel"][0, 2], r["vant"][0, 2], r["kpi"][0, 0, 2]) == (1, 3.0, 5.0) and r["margem"] == [(1000, 6.0, True)]
    write([*ev, {**control, "control_seq": 3, "cell_id": 1, "parameter": "HANDOVER", "value": 1}])
    with pytest.raises(SystemExit):
        an.ler(d)
