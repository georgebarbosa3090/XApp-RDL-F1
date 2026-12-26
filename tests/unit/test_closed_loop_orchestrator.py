"""
Testes da malha fechada sem ns-3 (docs/08, etapa E1): driver de reprodução do catálogo e baselines
por janela do orquestrador, contra o executor de cronograma (scripts/certification/run_conflict_experiment.py).
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts" / "certification"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import run_conflict_experiment as rce  # noqa: E402
from scripts.closed_loop.drivers import ReplayDriver  # noqa: E402
from scripts.closed_loop.orchestrator import WindowBaseline  # noqa: E402

CATALOG = rce.load_catalog()
WINDOW = float(CATALOG.get("decision_window_s", 0.2))


def _closed_loop_schedule(scenario, baseline):
    """Simula o laço do orquestrador: um KPM a cada janela, propostas do driver, decisão do baseline."""
    spec = CATALOG["scenarios"][scenario]
    events = rce.expand_proposals(spec)
    driver = ReplayDriver(events, WINDOW)
    decider = WindowBaseline(baseline)
    t_end = max(e["t"] for e in events) + 2 * WINDOW
    schedule = []
    try:
        k = 1
        while k * WINDOW <= t_end + 1e-9:
            t = round(k * WINDOW, 6)
            props = sorted(driver.on_kpm({"t": t}), key=lambda e: (e["t"], e["id"]))
            actions, _ = decider.decide(props, t)
            schedule += [(t, a["id"]) for a in actions]
            k += 1
    finally:
        decider.close()
    return events, schedule


def test_replay_delivers_each_proposal_once_in_its_window():
    events = rce.expand_proposals(CATALOG["scenarios"]["S6"])
    driver = ReplayDriver(events, WINDOW)
    seen = []
    for k in range(1, 400):
        for e in driver.on_kpm({"t": round(k * WINDOW, 6)}):
            assert k * WINDOW - WINDOW - 1e-9 <= e["t"] < k * WINDOW + 1e-9
            seen.append(e["id"])
    assert sorted(seen) == sorted(e["id"] for e in events)


@pytest.mark.parametrize("scenario", ["S1", "S5", "S8", "S12", "G1"])
@pytest.mark.parametrize("baseline", ["B1", "B2"])
def test_window_baselines_match_schedule_executor(scenario, baseline):
    _, closed = _closed_loop_schedule(scenario, baseline)
    _, _, schedule, _ = rce.decide(scenario, baseline, CATALOG)
    assert closed == [(round(r["time_s"], 6), r["action_id"]) for r in schedule]


@pytest.mark.parametrize("scenario", ["S2", "S8", "S13"])
def test_hrdl_stream_matches_b3m_schedule(scenario, monkeypatch):
    monkeypatch.delenv("RDL_TOPOLOGY_FILE", raising=False)
    if CATALOG["scenarios"][scenario].get("topology"):
        pytest.skip("cenário com topologia: o orquestrador passa o arquivo de topologia; coberto na E1 com ns-3")
    _, closed = _closed_loop_schedule(scenario, "B3M")
    _, _, schedule, _ = rce.decide(scenario, "B3M", CATALOG)
    assert closed == [(round(r["time_s"], 6), r["action_id"]) for r in schedule]


def test_b0_applies_every_proposal_at_window_close():
    events, closed = _closed_loop_schedule("S7", "B0")
    assert sorted(i for _, i in closed) == sorted(e["id"] for e in events)
    for t, i in closed:
        e = next(e for e in events if e["id"] == i)
        assert e["t"] < t <= e["t"] + WINDOW + 1e-9


def test_b3s_enforces_slew_rate_and_b3_does_not():
    """B3S (ablação, docs/08 item 6a): passo máximo de 30 pontos de PRB e 3 dB em relação ao último valor aplicado."""
    prb = lambda i, v: {"id": f"a{i}", "xapp_id": "xslice", "gnb": 0, "parameter": "PRB_QUOTA",  # noqa: E731
                        "value": v, "priority": 80}
    for baseline, esperado in (("B3S", [["a1"], [], ["a3"]]), ("B3", [["a1"], ["a2"], ["a3"]])):
        d = WindowBaseline(baseline)
        try:
            got = [[w["id"] for w in d.decide([prb(1, 50)], 0.2)[0]],
                   [w["id"] for w in d.decide([prb(2, 90)], 2.0)[0]],    # +40 pontos: acima do passo no B3S
                   [w["id"] for w in d.decide([prb(3, 75)], 4.0)[0]]]    # +25 em relação a 50: aceito
        finally:
            d.close()
        assert got == esperado, baseline


def _ho(i, ue, gnb=0, value=1, xapp="traffic_steering", prio=80):
    return {"id": f"h{i}", "t": 0.1, "xapp_id": xapp, "gnb": gnb, "parameter": "HANDOVER", "value": value,
            "priority": prio, "ue": ue}


def test_b3_handover_target_includes_the_ue():
    """docs/08 §10.9: handovers de UEs diferentes da mesma célula são alvos diferentes no B3, como no B1/B2.
    Antes, viravam propostas repetidas do alvo (gNB, HANDOVER) e só uma passava por janela."""
    d = WindowBaseline("B3")
    try:
        first = sorted(w["id"] for w in d.decide([_ho(1, 5), _ho(2, 6), _ho(3, 7)], 0.2)[0])
        # 0.4 s depois: o UE 5 está na histerese de 1 s do seu alvo; o UE 8 é um alvo novo
        second = sorted(w["id"] for w in d.decide([_ho(4, 5), _ho(5, 8)], 0.6)[0])
    finally:
        d.close()
    assert first == ["h1", "h2", "h3"]
    assert second == ["h5"]
    b1 = WindowBaseline("B1")
    try:
        assert sorted(w["id"] for w in b1.decide([_ho(1, 5), _ho(2, 6), _ho(3, 7)], 0.2)[0]) == ["h1", "h2", "h3"]
    finally:
        b1.close()


def test_b3_handover_without_ue_keeps_the_cell_target():
    """Sem UE (catálogo, ue = -1), o alvo continua (gNB, HANDOVER): sai um só. Entre xApps, vale a prioridade; da mesma
    xApp, a proposta mais recente (achado 117)."""
    def selected(second):
        d = WindowBaseline("B3")
        try:
            return [w["id"] for w in d.decide([_ho(1, -1), second], 0.2)[0]]
        finally:
            d.close()
    assert selected(_ho(2, -1, prio=70, xapp="load_balancer")) == ["h1"]
    assert selected(_ho(2, -1, prio=70)) == ["h2"]


def test_b3_ping_pong_needs_the_same_ue_when_both_handovers_name_one():
    """docs/08 §10.14: TS 0→1 do UE 5 e Load Balancer 1→0 do UE 9 não se desfazem; do mesmo UE, sim. Com um lado
    sem UE (catálogo, ue = -1), a regra continua pelo par de células."""
    def inter_cell(props):
        d = WindowBaseline("B3")
        try:
            _, entry = d.decide(props, 0.2)
        finally:
            d.close()
        return any(r["conflict_type"] == "INTER_CELL" for r in entry["resolutions"])

    lb = dict(gnb=1, value=0, xapp="load_balancer", prio=70)
    assert not inter_cell([_ho(1, 5, gnb=0, value=1), _ho(2, 9, **lb)])
    assert inter_cell([_ho(1, 5, gnb=0, value=1), _ho(2, 5, **lb)])
    assert inter_cell([_ho(1, 5, gnb=0, value=1), _ho(2, -1, **lb)])


def test_b3_confirmed_handover_of_other_ues_does_not_block_reverse_transfer():
    """S5, semente 16907, faixa 10–85 m (docs/08 §10.14): em t = 1,8 s o TS moveu os UEs 4 e 18 da gNB1 para a
    gNB0; em t = 6,2 s a proteção do ping-pong recusava o Load Balancer movendo os UEs 2 e 14 no sentido oposto.
    Outros UEs não são volta: as duas transferências passam. A volta do mesmo UE continua recusada."""
    d = WindowBaseline("B3")
    try:
        assert _ids(d, [_ho(1, 4, gnb=1, value=0), _ho(2, 18, gnb=1, value=0)], 1.8) == ["h1", "h2"]
        lb = dict(gnb=0, value=1, xapp="load_balancer", prio=70)
        assert _ids(d, [_ho(3, 2, **lb), _ho(4, 14, **lb)], 6.2) == ["h3", "h4"]
        assert _ids(d, [_ho(5, 14, gnb=1, value=0)], 6.4) == []                 # volta do UE 14 pelo TS
    finally:
        d.close()


def _ids(d, props, t):
    return sorted(w["id"] for w in d.decide(props, t)[0])


def test_b3_keeps_recent_handover_against_reverse_within_pingpong_window():
    """docs/08 §10.10: o Load Balancer (70) transfere da gNB0 para a gNB1; a volta do TS (80) em menos de 5 s é
    recusada, porque não supera a prioridade do handover confirmado pela margem de 20 pontos."""
    d = WindowBaseline("B3")
    try:
        assert _ids(d, [_ho(1, -1, gnb=0, value=1, xapp="load_balancer", prio=70)], 0.2) == ["h1"]
        sel, entry = d.decide([_ho(2, 5, gnb=1, value=0), _ho(3, 6, gnb=1, value=0)], 0.8)
        assert sel == []
        # a recusa aparece no log de decisão, como as resoluções do TVS/EEVS
        assert [(r["strategy"], r["winners"]) for r in entry["resolutions"]] == [("PINGPONG_GUARD", ["h1"])]
        # fora da janela de ping-pong (5 s), a volta passa
        assert _ids(d, [_ho(4, 5, gnb=1, value=0)], 6.0) == ["h4"]
    finally:
        d.close()


def test_b3_reverse_handover_with_clearly_higher_priority_passes():
    d = WindowBaseline("B3")
    try:
        _ids(d, [_ho(1, -1, gnb=0, value=1, xapp="load_balancer", prio=70)], 0.2)
        assert _ids(d, [_ho(2, 5, gnb=1, value=0, prio=95)], 0.8) == ["h2"]   # 95 >= 70 + 20
    finally:
        d.close()


def test_b3_confirmed_handover_does_not_form_indirect_conflict():
    """Um handover confirmado é um evento passado: um teto de PRB proposto depois na mesma célula não forma
    conflito indireto com ele (antes, o EEVS resolvia esses pares sem efeito)."""
    d = WindowBaseline("B3")
    try:
        _ids(d, [_ho(1, 5, gnb=0, value=1)], 0.2)
        prb = {"id": "p1", "t": 2.0, "xapp_id": "load_balancer", "gnb": 0, "parameter": "PRB_QUOTA", "value": 90,
               "priority": 70, "ue": -1}
        sel, entry = d.decide([prb], 2.2)
    finally:
        d.close()
    assert [w["id"] for w in sel] == ["p1"]
    assert not any(r["conflict_type"] == "INDIRECT" for r in entry["resolutions"])


def test_b3_log_records_the_reason_of_a_refusal_without_conflict():
    """docs/08 §10.15: no S5 com mobilidade, a volta do UE 6 pelo próprio TS foi recusada pelo limite de frequência do
    Safety Guard (1 s por alvo), sem conflito. O registro da janela agora guarda o motivo ("rejections")."""
    d = WindowBaseline("B3")
    try:
        assert _ids(d, [_ho(1, 6, gnb=1, value=0)], 26.0) == ["h1"]
        sel, entry = d.decide([_ho(2, 6, gnb=1, value=0)], 26.6)
    finally:
        d.close()
    assert sel == [] and entry["resolutions"] == []
    assert [(r["action_id"], r["reason"]) for r in entry["rejections"]] == [("h2", "HYSTERESIS")]
    assert "Control frequency exceeded" in entry["rejections"][0]["detail"]


@pytest.mark.parametrize("scenario,extra", [("S1", "propria:ue_scheduler"), ("S6", "propria:cco")])
def test_extra_roles_of_closed_loop_config_join_the_scenario(scenario, extra):
    """docs/08 §10.17: xApps sem papel no catálogo entram pelo extra_roles do closed_loop.json."""
    from scripts.closed_loop.orchestrator import build_full_drivers
    spec = dict(CATALOG["scenarios"][scenario], _id=scenario)
    names = [d.name for d in build_full_drivers(spec, run_id="teste")]
    assert extra in names and "propria:qslice" in names


def test_n12x_requires_published_clean_f2(monkeypatch):
    """Coleta N12X só com a Fase 2 limpa e com o commit num ramo remoto (código auditável)."""
    from scripts.closed_loop import orchestrator as orq

    respostas = {}
    monkeypatch.setattr(orq, "_git", lambda repo, *args: respostas.get(args[0]))
    respostas.update(status="", branch="  origin/main")
    assert orq.f2_collection_problem() is None and orq.f2_published() is True
    respostas.update(status=" M cardl/engine.py")
    assert "alterações" in orq.f2_collection_problem()
    respostas.update(status="", branch="")
    assert "ramo remoto" in orq.f2_collection_problem() and orq.f2_published() is False
    respostas.update(status=None)
    assert "não foi possível" in orq.f2_collection_problem()
