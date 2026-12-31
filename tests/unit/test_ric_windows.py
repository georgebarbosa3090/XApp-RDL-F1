"""Decisão por janela no RIC real (``src/closed_loop/ric_windows.py`` e modo window da kpm-probe).

Os dados são de execuções gravadas: o registro por janela da malha nativa (``experiments/runs``) e os bytes das
Indications capturadas na E2 (``experiments/e2_dissection``)."""

import gzip
import hashlib
import importlib.util
import itertools
import json
import os
import sys
from pathlib import Path

import pytest

from src.closed_loop.ric_windows import CatalogProposals, RicWindows, WindowAssembler, gnb_of_node_id
from src.closed_loop.ric_xapps import NativeKpm, RanState
from src.closed_loop.xapps_loop import ProposalWindow
from src.e2.v3 import codec

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts" / "certification"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import run_conflict_experiment as rce  # noqa: E402
from scripts.closed_loop.drivers import ReplayDriver  # noqa: E402
from scripts.closed_loop.orchestrator import F2_ROOT, WindowBaseline  # noqa: E402
from scripts.closed_loop import registro_nori3  # noqa: E402
from tests.dados_locais import DISSECACAO, RUNS, raiz  # noqa: E402

CATALOG = rce.load_catalog()
CLOSED_LOOP = json.loads((ROOT / "simulations/ns3/conflicts/closed_loop.json").read_text(encoding="utf-8"))
NATIVE = "aq_adqp_S5_N12_completo_seed16801"
E2_RUN = "nori_S8_B3_xapps_seed9601"
E2_PDUS = ROOT / "tests/fixtures/e2/nori_S8_B3_xapps_seed9601_indications.jsonl"


@pytest.fixture(autouse=True)
def clean_sdl(monkeypatch):
    """Cada execução de teste apaga o próprio namespace do SDL ao fechar."""
    original = RicWindows.close

    def close(self):
        original(self)
        from src.infrastructure.sdl_repository import SdlRepository
        sdl = SdlRepository(namespace=self.sdl_namespace)
        sdl.clear()
        sdl.close()

    monkeypatch.setattr(RicWindows, "close", close)


def meid_of(gnb: int) -> str:
    return f"gnb_001_001_{gnb + 1:08x}"          # nome do nó no E2Mgr: gNB ID igual ao ID da célula


def kpm_of(window) -> dict:
    """KPM nativo gravado no formato do montador: a célula e os UEs dela, com o UE pelo IMSI."""
    return {meid_of(c["gnb"]): {"node": c, "ues": [{"ue_id": u["ue"] + 1} for u in window["kpm"]["ues"]
                                                  if u["gnb"] == c["gnb"]]} for c in window["kpm"]["cells"]}


def native_windows(path=None):
    path = path or RUNS / NATIVE / "raw/closed_loop_log.jsonl"
    with open(path, encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    return [r for r in rows if r["type"] == "window"]


def key(p):
    return (p["xapp_id"], p["gnb"], p["parameter"], p["value"], p["ue"])


def test_node_names():
    assert gnb_of_node_id("gnb_1") == 1 and gnb_of_node_id(meid_of(1)) == 1
    assert gnb_of_node_id("gnb_001_001_00000000") is None and gnb_of_node_id(None) is None


def test_recorded_native_run_gives_the_same_decisions():
    """As propostas gravadas, entregues como mensagens 30000, têm a mesma decisão da execução nativa."""
    recorded = native_windows(raiz() / "experiments/runs/cl_p3v5_S5_B3_completo_seed16907/raw/closed_loop_log.jsonl")
    run = RicWindows("S5", "B3", CATALOG, "teste-ric-windows", closed_loop=CLOSED_LOOP, proposals="xapps")
    handovers = 0
    try:
        for w in recorded:
            a1 = w.get("a1") or {}
            policies = {"20001:greenran-rdl": p for p in [(a1.get("policies") or {}).get("20001")] if p}
            gov = (a1.get("governanca") or {}).get("20000")
            if gov and gov.get("accepted"):
                policies["20000:rdl-governance"] = gov["body"]
            sent = [{"xapp_id": p["xapp_id"], "node_id": meid_of(p["gnb"]), "parameter": p["parameter"],
                     "value": p["value"], "priority": p["priority"], "ue": p["ue"] + 1 if p["ue"] >= 0 else -1,
                     **{k: p[k] for k in ("ad", "qp") if p.get(k)}} for p in w["proposals"]]
            out = run.decide(round(w["t"] * 1000), kpm_of(w), sent, policies)
            selected = set(w["decision"].get("selected") or [])
            expected = sorted((x, g, par, v, u + 1 if u >= 0 else u)
                              for x, g, par, v, u in (key(p) for p in w["proposals"] if p["id"] in selected))
            chosen = set(out["decision"]["selected"])
            assert sorted(key(p) for p in out["proposals"] if p["id"] in chosen) == expected, w["t"]
            for c in out["controls"]:
                if c["parameter"] == "HANDOVER":
                    handovers += 1
                    assert c["meid"] == meid_of(c["gnb"]) and c["target_cell_id"] == int(c["value"]) + 1
    finally:
        run.close()
    assert handovers > 0


@pytest.mark.parametrize("arm", ["B1", "B2", "B2V", "B3", "B3C"])
@pytest.mark.parametrize("scenario", [f"S{i}" for i in range(9)])
def test_catalog_proposals_give_the_native_decisions(scenario, arm):
    """Mesmas propostas e janelas da malha fechada nativa (``ReplayDriver`` e ``WindowBaseline`` do orquestrador)."""
    run = RicWindows(scenario, arm, CATALOG, f"teste-ric-{scenario}-{arm}".lower())
    native = WindowBaseline(arm)
    replay = ReplayDriver(rce.expand_proposals(CATALOG["scenarios"][scenario]), run.window_s)
    nodes = {meid_of(g): {} for g in range(8)}
    decided = 0
    try:
        for k in range(1, max(run.catalog.by_window) + 2):
            t_ms = round(k * run.window_s * 1000)
            group = sorted(replay.on_kpm({"t": t_ms / 1000}), key=lambda e: (e["t"], e["id"]))
            _, entry = native.decide(group, t_ms / 1000)
            out = run.decide(t_ms, nodes)
            assert out["decision"]["proposal_ids"] == entry["proposal_ids"]
            assert out["decision"]["selected"] == entry["selected"], t_ms
            decided += len(entry["selected"])
        assert not run.catalog.by_window and decided > 0
    finally:
        native.close()
        run.close()


def test_cell_failure_of_s13_enters_with_real_xapps_once():
    """A falha de célula do catálogo é decidida na janela dela, marcada como evento do cenário, e só no S13."""
    nodes = {meid_of(g): {} for g in range(3)}
    for scenario, expected in (("S13", [(15200, "fault_injector", "CELL_STATE", 0.0, "gnb_0")]), ("G2", [])):
        run = RicWindows(scenario, "B3C", CATALOG, f"teste-evento-{scenario}".lower(), closed_loop=CLOSED_LOOP,
                         proposals="xapps")
        try:
            seen = []
            for t_ms in range(14800, 15800, 200):
                out = run.decide(t_ms, nodes)
                seen += [(t_ms, p["xapp_id"], p["parameter"], p["value"], p["node_id"]) for p in out["proposals"]]
                assert all(p["scenario_event"] for p in out["proposals"])
                assert len(out["controls"]) == len(out["proposals"])
            assert seen == expected
        finally:
            run.close()


def test_unknown_arm_and_missing_n2_are_refused():
    with pytest.raises(ValueError, match="braço"):
        RicWindows("S1", "N99", CATALOG, "x")
    with pytest.raises(ValueError, match="semente"):
        RicWindows("S1", "N12X", CATALOG, "x")
    with pytest.raises(RuntimeError, match="N12"):
        RicWindows("S1", "N12", CATALOG, "teste-ric-sem-n2")


# --------------------------------------------------------------------------- RDL-N2 da Fase 2 (repositório ao lado)
needs_f2 = pytest.mark.skipif(not (F2_ROOT / "cardl" / "hierarchy.py").exists(), reason="repositório da Fase 2 ausente")


def n2_factory():
    if str(F2_ROOT) not in sys.path:
        sys.path.insert(0, str(F2_ROOT))
    from cardl.hierarchy import attach_hierarchical
    return attach_hierarchical, {"checkpoint": None}


def mobility_conflicts(arm, run_id, n=30):
    """Margem do A3 em vigor e, a cada 0,4 s, o handover de outro UE na mesma célula (o conflito do S5)."""
    run = RicWindows("S5", arm, CATALOG, run_id, closed_loop=CLOSED_LOOP, proposals="xapps", factory=n2_factory)
    kpm = {meid_of(g): {"node": {}, "ues": []} for g in (0, 1)}
    found = []
    try:
        for k in range(n + 1):
            p = {"xapp_id": "mro", "node_id": meid_of(0), "parameter": "A3_OFFSET", "value": 4.0, "priority": 60} if not k \
                else {"xapp_id": "load_balancer", "node_id": meid_of(0), "parameter": "HANDOVER", "value": 1.0,
                      "priority": 70, "ue": k + 1}
            out = run.decide(1000 + 400 * k, kpm, [p], native={"cells": [], "ues": []}, offered={})
            found += [(r, out["decision"]["selected"]) for r in out["decision"].get("resolutions") or []]
    finally:
        run.close()
    return run, found


@needs_f2
def test_n12x_draws_with_the_seed_of_the_run(monkeypatch):
    monkeypatch.delenv("CARDL_SELECTION", raising=False)
    monkeypatch.setenv("CARDL_FAMILIES_SELECTION", "off")
    monkeypatch.setenv("CARDL_EXPLORE", "0.9")                       # valor do pod: não pode valer para braço nenhum
    run, drawn = mobility_conflicts("N12X", "teste-ric_S5_N12X_seed7")
    assert run.info()["rdl_n2"]["explore_epsilon"] == 0.5 and os.environ["CARDL_EXPLORE"] == "0.9"
    assert drawn and all(r["family"] == "M" and r["propensity"] > 0 for r, _ in drawn)
    held = [(r, s) for r, s in drawn if not any("HANDOVER" in w for w in r["winners"])]
    assert held and all(s == [] for _, s in held)                    # o handover segurado não chega à RAN
    again = mobility_conflicts("N12X", "teste-ric2_S5_N12X_seed7")[1]
    assert [r["family_action"] for r, _ in again] == [r["family_action"] for r, _ in drawn]
    run, plain = mobility_conflicts("N12", "teste-ric_S5_N12_seed7")
    assert run.info()["rdl_n2"]["explore_epsilon"] == 0.0 and plain and not any("propensity" in r for r, _ in plain)


@needs_f2
def test_family_policy_decides_with_the_kpm_of_the_e2(monkeypatch):
    """Uma política da família M (modelo de teste, que segura o handover) decide com o KPM convertido da E2."""
    monkeypatch.delenv("CARDL_SELECTION", raising=False)
    monkeypatch.setenv("CARDL_FAMILIES_SELECTION", "off")
    attach, info = n2_factory()
    from cardl.families import HOLD_SECOND, FamilyPolicy
    from cardl.marl import env_familias as ef
    seen = []

    class Model:
        dims = type("D", (), {"obs": ef.OBS_DIM, "actions": ef.ACTION_DIM})()

        def probabilities(self, obs, mask):
            seen.append(obs)
            return [float(a == HOLD_SECOND) for a in range(ef.ACTION_DIM)]

    def with_policy(app, clock):
        reasoning = attach(app, clock)
        reasoning.families.register(FamilyPolicy(family="M", model=Model(), sha256="teste", max_candidates=2,
                                                 observe=ef.make_observe("M", ef.OBS_DIM), order=ef.order_actions,
                                                 mask=ef.mask_actions))
        reasoning.families_info = {"families": {"M": {"sha256": "teste"}}}
        return reasoning

    scenario = json.loads((ROOT / "simulations/nori/cenarios/S5.json").read_text(encoding="utf-8"))
    native, state = NativeKpm(scenario), RanState(scenario)
    kpm = {meid_of(g): {"node": {"RRU.PrbTotDl": load}, "ues": [
        {"ue_id": i, "measurements": {"DRB.UEThpDl": 4336.0, "RF.serving.RSSINR": 5.0, "RF.RSRP.cell.1": -100.0,
                                      "RF.RSRP.cell.2": -97.0}} for i in ids]}
           for g, load, ids in ((0, 86, range(2, 20)), (1, 40, range(20, 26)))}
    run = RicWindows("S5", "N12", CATALOG, "teste-ric-familia", closed_loop=CLOSED_LOOP, proposals="xapps",
                     factory=lambda: (with_policy, info))
    sent = [{"xapp_id": "mro", "node_id": meid_of(0), "parameter": "A3_OFFSET", "value": 4.0, "priority": 60},
            {"xapp_id": "load_balancer", "node_id": meid_of(0), "parameter": "HANDOVER", "value": 1.0, "priority": 70,
             "ue": 7}]
    try:
        with pytest.raises(RuntimeError, match="sem o KPM"):
            run.decide(800, kpm, [])
        for t, p in ((1000, sent[0]), (2000, sent[1])):
            out = run.decide(t, kpm, [p], native=native.convert(kpm, t / 1000.0, state.cells), offered=native.offered())
    finally:
        run.close()
    r = out["decision"]["resolutions"][0]
    assert (r["source"], r["family"], r["family_action"]) == ("MAPPO", "M", HOLD_SECOND) and out["controls"] == []
    obs = dict(zip(ef.OBS_FEATURES, seen[-1]))
    assert (obs["carga"], obs["carga_destino"], obs["satisfacao"]) == pytest.approx((0.86, 0.40, 1.0))
    assert obs["gap_rsrp"] == pytest.approx((3.0 + 20) / 40) and obs["sinr_ue"] == pytest.approx((5.0 + 10) / 40)


def test_scenario_only_in_the_ric_takes_the_topology_from_its_file():
    """S6E não está no catálogo da pilha nativa: só aceita propostas das xApps e leva a vizinhança no arquivo."""
    from src.core.inter_cell import InterCellRules
    topology = json.loads((ROOT / "simulations/nori/cenarios/S6E.json").read_text(encoding="utf-8"))["_xapps"]["topology"]
    for args in ({"proposals": "catalog", "topology": topology}, {"proposals": "xapps"}):
        with pytest.raises(ValueError, match="catálogo"):
            RicWindows("S6E", "B3", CATALOG, "x", **args)
    run = RicWindows("S6E", "B3", CATALOG, "teste-ric-s6e", closed_loop=CLOSED_LOOP, proposals="xapps", topology=topology)
    try:
        seen = InterCellRules.from_config(json.loads(Path(run._topology_file).read_text(encoding="utf-8")))
        assert seen.are_neighbors("gnb_0", "gnb_1") and not seen.are_neighbors("gnb_0", "gnb_3")
    finally:
        run.close()


def test_quarantine_and_priority_cap_hold_in_the_window_decision():
    """Achado 94 (S7): a ordem do rApp GO precisa barrar a xApp, não só aparecer como política em vigor."""
    run = RicWindows("S7", "B3", CATALOG, "teste-ric-quarentena", closed_loop=CLOSED_LOOP, proposals="xapps",
                     initial_power_dbm={"gnb_0": 4.0, "gnb_1": 4.0})
    kpm = {meid_of(0): {"node": {}, "ues": []}, meid_of(1): {"node": {}, "ues": []}}
    rogue = {"xapp_id": "rogue_xapp", "node_id": meid_of(0), "parameter": "TX_POWER", "value": 5.0, "priority": 95}
    gov = {"xapp_modes": ["rogue_xapp:QUARANTINED"], "xapp_priority_caps": ["qslice:60"]}
    try:
        assert len(run.decide(2200, kpm, [rogue])["controls"]) == 1
        out = run.decide(14200, kpm, [rogue], {"20000:rdl-governance": gov})
        assert out["controls"] == [] and out["decision"]["selected"] == []
        assert [r["reason"] for r in out["decision"]["rejections"]] == ["UNAUTHORIZED"]
        capped = []
        admit = run.app._admit
        run.app._admit = lambda a: admit(a) and (capped.append(a.priority) or True)
        quota = {"xapp_id": "qslice", "node_id": meid_of(1), "parameter": "PRB_QUOTA", "value": 25.0, "priority": 90}
        assert len(run.decide(14400, kpm, [quota], {"20000:rdl-governance": gov})["decision"]["selected"]) == 1
        assert capped == [60]
    finally:
        run.close()


# --------------------------------------------------------------------------- montador, com os instantes gravados
def test_assembler_waits_for_every_node():
    w1, w2 = native_windows()[:2]
    t1, t2 = round(w1["t"] * 1000), round(w2["t"] * 1000)
    k1, k2 = kpm_of(w1), kpm_of(w2)
    nodes = set(k1)
    a, b = sorted(nodes)
    asm = WindowAssembler(ue_grace_s=0.3)
    asm.add_kpm(a, t1, "node", k1[a]["node"], "", 10.0)
    asm.add_kpm(a, t1, "ues", k1[a]["ues"], "", 10.0)
    assert asm.ready(nodes, 20.0) is None             # falta o segundo gNB
    asm.add_kpm(b, t1, "node", k1[b]["node"], "", 20.0)
    assert asm.ready(nodes, 20.1) is None             # o segundo ainda pode mandar o KPM de UEs
    assert asm.ready(nodes, 20.31) == t1              # não mandou: célula sem UE
    closed = asm.close(t1)
    assert closed["kpm"][b]["ues"] == [] and closed["skipped"] == []
    assert not asm.add_kpm(a, t1, "node", k1[a]["node"], "", 21.0)      # atrasado: janela já fechada
    assert asm.add_kpm(a, t2, "node", k2[a]["node"], "", 21.0)


def test_assembler_waits_for_the_xapps():
    w = next(x for x in native_windows() if x["proposals"])
    t, kpm = round(w["t"] * 1000), kpm_of(w)
    xapps = sorted({p["xapp_id"] for p in w["proposals"]})
    asm = WindowAssembler(0.3, proposal_wait_s=2.0, proposers=xapps, wait_proposals=True)
    for m, e in kpm.items():
        asm.add_kpm(m, t, "node", e["node"], "", 1.0)
        if e["ues"]:
            asm.add_kpm(m, t, "ues", e["ues"], "", 1.0)
    assert asm.ready(set(kpm), 1.5) is None
    for x in xapps:
        for m in kpm:
            asm.add_mark(x, m, t)
    assert asm.ready(set(kpm), 1.5) == t
    asm.marks.clear()                                  # sem os avisos, decide no limite e diz quem faltou
    assert asm.ready(set(kpm), 4.0) == t
    assert asm.close(t)["missing_marks"] == [(x, m) for x in xapps for m in sorted(kpm)]


def test_assembler_counts_consecutive_windows_without_a_mark():
    """Achado 112: uma xApp sem a rota do KPM de uma célula nunca avisa; a contagem zera quando todas avisam."""
    windows = [x for x in native_windows() if x["proposals"]][:3]
    xapp = windows[0]["proposals"][0]["xapp_id"]
    asm, streaks = WindowAssembler(0.3, proposal_wait_s=2.0, proposers=[xapp], wait_proposals=True), []
    for i, w in enumerate(windows):
        t, kpm = round(w["t"] * 1000), kpm_of(w)
        for m, e in kpm.items():
            asm.add_kpm(m, t, "node", e["node"], "", 1.0)
            if i == 2:
                asm.add_mark(xapp, m, t)
        asm.close(t)
        streaks.append(asm.missing_streak)
    assert streaks == [1, 2, 0]


def test_assembler_requires_every_declared_ue():
    """O relatório por UE chega em partes; a janela só fecha com os UEs que a célula declara (RRC.ConnMean)."""
    w = next(x for x in native_windows() if any(len(e["ues"]) > 1 for e in kpm_of(x).values()))
    t = round(w["t"] * 1000)
    meid, e = next((m, e) for m, e in kpm_of(w).items() if len(e["ues"]) > 1)
    asm = WindowAssembler(ue_grace_s=0.3)
    asm.add_kpm(meid, t, "node", {**e["node"], "RRC.ConnMean": len(e["ues"])}, "n", 1.0)
    assert asm.ready({meid}, 100.0) is None            # sem KPM de UEs não é célula vazia: a janela não fecha
    asm.add_kpm(meid, t, "ues", e["ues"][:1], "a", 1.1)
    asm.add_kpm(meid, t, "ues", e["ues"][:1], "a", 1.2)                  # repetida não conta duas vezes
    assert asm.ready({meid}, 100.0) is None
    asm.add_kpm(meid, t, "ues", e["ues"][1:], "b", 1.3)
    assert asm.ready({meid}, 1.3) == t
    assert asm.close(t)["kpm"][meid]["ues"] == e["ues"]
    asm.add_kpm(meid, t + 200, "node", {**e["node"], "RRC.ConnMean": 0}, "n", 2.0)
    assert asm.ready({meid}, 2.0) == t + 200           # célula sem UE declarada: fecha na hora


def _quota_window(arm, names):
    """Uma janela em que as xApps ``names``, nesta ordem de chegada, pedem tetos diferentes na mesma célula."""
    pedidos = {"ranslicer_greenran": (35.0, 90), "isac_radar": (40.0, 85), "embb_throughput": (80.0, 60),
               "qslice": (25.0, 90)}
    window = ProposalWindow()
    for n in names:
        value, priority = pedidos[n]
        assert window.add(json.dumps({"xapp_id": n, "node_id": meid_of(0), "parameter": "PRB_QUOTA", "value": value,
                                      "priority": priority}).encode(), 0.0)
    run = RicWindows("S8", arm, CATALOG, f"teste-ric-chegada-{arm}".lower(), closed_loop=CLOSED_LOOP, proposals="xapps",
                     window_s=1.0)
    try:
        return run.decide(1000, {meid_of(0): {"node": {}, "ues": []}}, window.drain())
    finally:
        run.close()


@pytest.mark.parametrize("names", list(itertools.permutations(["ranslicer_greenran", "isac_radar", "embb_throughput"])))
def test_arms_without_rdl_follow_the_order_of_arrival(names):
    """A ordem é a de recepção no RMR. Antes valia o id da proposta, que começa pelo nome da xApp (achado 107)."""
    out = _quota_window("B1", names)
    assert [p["xapp_id"] for p in out["proposals"]] == list(names) and [p["arrival"] for p in out["proposals"]] == [1, 2, 3]
    assert [c["xapp_id"] for c in out["controls"]] == [names[0]]
    assert [c["xapp_id"] for c in _quota_window("B0", names)["controls"]] == list(names)
    assert [c["xapp_id"] for c in _quota_window("B2", names)["controls"]] == ["ranslicer_greenran"]


def test_static_priority_breaks_ties_by_arrival():
    for names in (("qslice", "ranslicer_greenran"), ("ranslicer_greenran", "qslice")):
        assert [c["xapp_id"] for c in _quota_window("B2", names)["controls"]] == [names[0]]


# --------------------------------------------------------------------------- kpm-probe, com Indications capturadas
class Rmr:
    RMR_OK, RMR_ERR_RETRY = 0, 10

    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def rmr_alloc_msg(self, ctx, size, payload=None, gen_transaction_id=True, mtype=None, meid=None):
        return type("M", (), {"payload": payload, "mtype": mtype, "meid": meid,
                              "contents": type("C", (), {"state": 12 if self.fail else 0})()})()

    def rmr_send_msg(self, ctx, sbuf):
        self.sent.append(sbuf)
        return sbuf

    def rmr_free_msg(self, sbuf):
        pass


def captured():
    """Doze primeiras Indications da subscrição da kpm-probe, extraídas de raw/e2_sctp.pcap da execução gravada; o
    sha256 de cada uma é conferido com o índice da captura versionado em experiments/e2_dissection."""
    index = {}
    rows = [r.split("\t") for r in (DISSECACAO / E2_RUN / "messages.tsv").read_text(encoding="utf-8").splitlines()]
    for r in rows[1:]:
        index[int(r[0])] = dict(zip(rows[0], r))
    out = []
    for line in E2_PDUS.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        pdu = bytes.fromhex(rec["pdu_hex"])
        assert hashlib.sha256(pdu).hexdigest() == index[rec["index"]]["sha256"]
        out.append(pdu)
    return out


@pytest.fixture()
def probe(tmp_path, monkeypatch):
    asn = os.environ.get("XAPP_RDL_ASN1_DIR")
    for k, v in {"XAPP_HTTP_HOST": "h", "XAPP_RMR_HOST": "r", "E2MGR_URL": "http://e", "SUBMGR_URL": "http://s",
                 "APPMGR_URL": "http://a", "EVENTS_FILE": str(tmp_path / "events.jsonl"), "RC_DECISION": "window",
                 "RC_CONTROL_ENABLED": "true", "KPM_REPORTING_PERIOD_MS": "1000", "XAPP_RDL_APP_DIR": str(ROOT),
                 "ASN_DIR": asn or str(tmp_path / "asn"), "RC_SCENARIO_FILE": str(tmp_path / "scenario"),
                 "RC_BASELINE_FILE": str(tmp_path / "baseline"), "RC_RUN_ID_FILE": str(tmp_path / "run_id")}.items():
        monkeypatch.setenv(k, v)
    (tmp_path / "scenario").write_text("S8")
    (tmp_path / "baseline").write_text("B3")
    (tmp_path / "run_id").write_text("teste-probe-window")
    files = ROOT / "deploy/helm/xapp-kpm-probe/files"
    monkeypatch.syspath_prepend(str(files))
    spec = importlib.util.spec_from_file_location("kpm_probe_window", files / "kpm_probe.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.E2SM = codec.E2smCodec(asn) if asn else codec.E2smCodec()
    mod.test_events = lambda: [json.loads(x) for x in (tmp_path / "events.jsonl").read_text("utf-8").splitlines()]
    yield mod
    if mod.RUN["windows"] is not None:
        mod.end_window_run()


def feed(mod, meid, pdus):
    """Entrega as Indications, uma a uma, e roda o laço a cada uma, como no pod."""
    rmr = Rmr()
    for p in pdus:
        mod.track_kpm(meid, p, "")
        mod.window_tick(rmr, None)
    return rmr


def test_probe_decides_every_window_and_releases_the_simulation(probe):
    meid = meid_of(0)
    pdus = captured()
    probe.ACTIVE_NODES.add(meid)
    probe.OWN_SUBID[meid], probe.PLMN[meid] = 241, bytes.fromhex("00f110")
    rmr = feed(probe, meid, pdus)
    ev = probe.test_events()
    assert not [e for e in ev if e["event"] == "window_error"], [e for e in ev if e["event"] == "window_error"]
    decisions = [e for e in ev if e["event"] == "window_decision"]
    ends = [e for e in ev if e["event"] == "decision_end"]
    controls = [e for e in ev if e["event"] == "control_request"]
    assert len(decisions) > 1 and [e["t_ms"] for e in ends] == [d["t_ms"] for d in decisions]
    assert len(rmr.sent) == len(ends) + len(controls) and all(m.mtype == 12040 for m in rmr.sent)
    assert controls and {c["parameter"] for c in controls} == {"PRB_QUOTA"}
    order = [(e["t_ms"], e["event"]) for e in ev if e["event"] in ("control_request", "decision_end")]
    assert order == sorted(order, key=lambda x: (x[0], x[1] == "decision_end"))   # o fim sai depois dos controles
    assert probe.RUN["windows"].app is not None
    probe.RUN["reset"] = True                          # os nós saíram: a execução seguinte começa do zero
    probe.window_tick(rmr, None)
    assert probe.RUN["windows"] is None and probe.ASSEMBLER.last_closed == -1


def test_probe_stops_when_a_xapp_never_reports(probe):
    """Achado 112: a execução já não valeria; parar cedo poupa a simulação até o fim."""
    meid = meid_of(0)
    probe.ACTIVE_NODES.add(meid)
    probe.OWN_SUBID[meid], probe.PLMN[meid] = 241, bytes.fromhex("00f110")
    probe.RC_MAX_MISSING_WINDOWS = 2
    probe.ASSEMBLER.proposers, probe.ASSEMBLER.wait_proposals, probe.ASSEMBLER.proposal_wait_s = ("qslice",), True, 0.0
    feed(probe, meid, captured())
    ev = probe.test_events()
    errors = [e for e in ev if e["event"] == "window_error"]
    assert len(errors) == 1 and f"qslice em {meid}" in errors[0]["detail"]
    assert len([e for e in ev if e["event"] == "decision_end"]) == 1        # só a primeira janela foi liberada


def test_probe_tells_the_xapp_why_it_was_refused(probe, monkeypatch):
    """Achado 111: a recusa chegava sempre como NOT_SELECTED, embora a RDL registrasse o motivo."""
    sent = []
    monkeypatch.setattr(probe, "_send_result", lambda rmr, ctx, body, xapp: sent.append(json.loads(body)) or ("t", "x", 0))
    w = next(x for x in native_windows() if len(x["proposals"]) >= 2)
    first, second = w["proposals"][:2]
    decision = {"proposals": [dict(p, node_id=f"gnb_{p['gnb']}") for p in (first, second)],
                "decision": {"selected": [], "rejections": [{"action_id": first["id"], "reason": "HYSTERESIS"}]}}
    probe.notify_window_refusals(None, None, decision)
    assert [(b["action_id"], b["reason"]) for b in sent] == [(first["id"], "HYSTERESIS"), (second["id"], "NOT_SELECTED")]


def test_late_kpm_of_a_dead_run_does_not_enter_the_next_one(probe):
    """Achado 106: o KPM da execução que morreu no meio chega depois do encerramento dela."""
    meid, pdus = meid_of(0), captured()
    feed(probe, meid, pdus[-2:])                       # nenhum nó ativo: a execução anterior já foi encerrada
    assert not probe.ASSEMBLER.pending and probe.RUN["windows"] is None
    probe.ACTIVE_NODES.add(meid)
    probe.OWN_SUBID[meid], probe.PLMN[meid] = 241, bytes.fromhex("00f110")
    feed(probe, meid, pdus)
    ev = probe.test_events()
    assert [e for e in ev if e["event"] == "kpm_late"] and not [e for e in ev if e["event"] == "kpm_outside_window"]
    decided = [e["t_ms"] for e in ev if e["event"] == "window_decision"]
    assert len(decided) > 1 and decided == sorted(decided)


def test_recorded_log_has_the_kpm_the_decision_saw(probe, tmp_path):
    """O registro por janela, refeito dos eventos, traz o KPM e a decisão do laço ao vivo."""
    meid, live = meid_of(0), []
    probe.ACTIVE_NODES.add(meid)
    probe.OWN_SUBID[meid], probe.PLMN[meid] = 241, bytes.fromhex("00f110")
    original = probe.RicWindows.decide

    def decide(self, t_ms, kpm, messages=(), a1=None, native=None, offered=None):
        live.append((native, offered))
        return original(self, t_ms, kpm, messages, a1, native, offered)

    probe.RicWindows.decide = decide
    try:
        for p in captured():
            probe.track_kpm(meid, p, hashlib.sha256(p).hexdigest())
            probe.window_tick(Rmr(), None)
    finally:
        probe.RicWindows.decide = original
    run = tmp_path / "x_S8_B3_seed1"
    (run / "raw").mkdir(parents=True)
    (run / "ric").mkdir()
    (run / "ric/kpm-probe_events.jsonl.gz").write_bytes(gzip.compress((tmp_path / "events.jsonl").read_bytes()))
    (run / "raw/cenario_resolvido.json").write_text((ROOT / "simulations/nori/cenarios/S8.json").read_text("utf-8"), "utf-8")
    (run / "execution_manifest.json").write_text(json.dumps({"seed": 1, "backend": "NORI_NS3"}))
    assert registro_nori3.write(run) == len(live) > 1
    header, *rows = [json.loads(x) for x in (run / "raw/closed_loop_log.jsonl").read_text("utf-8").splitlines()]
    assert [r["kpm"] for r in rows] == [json.loads(json.dumps(n)) for n, _ in live]
    assert header["hello"]["ue_offered_mbps"] == json.loads(json.dumps(live[-1][1])) and header["seed"] == 1
    assert [a["id"] for r in rows for a in r["actions"]] == [i for r in rows for i in r["decision"]["selected"]]


def test_probe_does_not_release_the_simulation_when_the_decision_fails(probe, tmp_path):
    (tmp_path / "baseline").write_text("N12")          # sem o pacote da Fase 2 no pod
    meid = meid_of(0)
    probe.ACTIVE_NODES.add(meid)
    probe.OWN_SUBID[meid], probe.PLMN[meid] = 241, bytes.fromhex("00f110")
    rmr = feed(probe, meid, captured())
    ev = probe.test_events()
    assert rmr.sent == [] and len([e for e in ev if e["event"] == "window_error"]) == 1


def _with_proposal(mod, monkeypatch, arm, tmp_path, parameter, value):
    """Roda as Indications gravadas com a Rogue pedindo ``value`` na primeira janela."""
    (tmp_path / "baseline").write_text(arm)
    meid = meid_of(0)
    mod.ACTIVE_NODES.add(meid)
    mod.OWN_SUBID[meid], mod.PLMN[meid] = 241, bytes.fromhex("00f110")
    original, sent = mod.RicWindows.decide, []

    def decide(self, t_ms, kpm, messages=(), *a):
        if self.catalog is not None:                       # as propostas vêm da xApp, não do catálogo
            self.catalog = None
        msg = [] if sent else [{"xapp_id": "rogue_xapp", "node_id": meid, "parameter": parameter, "value": value,
                                "priority": 95}]
        sent.append(t_ms)
        return original(self, t_ms, kpm, msg, *a)

    monkeypatch.setattr(mod.RicWindows, "decide", decide)
    rmr = feed(mod, meid, captured())
    return rmr, mod.test_events()


@pytest.mark.parametrize("arm", ["B0", "B1", "B2"])
def test_value_without_e2_message_is_recorded_and_the_run_goes_on(probe, monkeypatch, tmp_path, arm):
    """S7 sem guarda: a cota de 150 % não cabe no E2SM-RC; a execução não pode parar por isso (achado 108)."""
    rmr, ev = _with_proposal(probe, monkeypatch, arm, tmp_path, "PRB_QUOTA", 150.0)
    decisions = [e for e in ev if e["event"] == "window_decision"]
    assert not [e for e in ev if e["event"] in ("window_error", "control_request")]
    assert len(decisions) > 1 and len(rmr.sent) == len(decisions)          # só os fins de decisão foram à RAN
    first = decisions[0]
    assert len(first["decision"]["selected"]) == 1 and first["controls"] == []
    assert [(a["code"], a["value"], a["xapp_id"]) for a in first["not_actuated"]] == [("NOT_ENCODABLE", 150.0, "rogue_xapp")]


def test_unsafe_power_reaches_the_ran_only_without_the_rdl(probe, monkeypatch, tmp_path):
    """45 dBm cabe na mensagem E2: sem a RDL, o comando sai."""
    _, ev = _with_proposal(probe, monkeypatch, "B2", tmp_path, "TX_POWER", 45.0)
    assert [(e["parameter"], e["value"]) for e in ev if e["event"] == "control_request"] == [("TX_POWER", 45.0)]


@pytest.mark.parametrize("arm", ["B2V", "B3"])
@pytest.mark.parametrize("parameter,value", [("TX_POWER", 45.0), ("PRB_QUOTA", 150.0)])
def test_rdl_and_b2v_refuse_both_unsafe_requests_with_a_reason(probe, monkeypatch, tmp_path, parameter, value, arm):
    _, ev = _with_proposal(probe, monkeypatch, arm, tmp_path, parameter, value)
    first = next(e for e in ev if e["event"] == "window_decision")
    assert not [e for e in ev if e["event"] in ("window_error", "control_request")]
    assert first["not_actuated"] == [] and [r["reason"] for r in first["decision"]["rejections"]] == ["SAFETY"]


def test_other_encoding_errors_still_invalidate_the_run(probe, monkeypatch, tmp_path):
    def broken(*_a, **_k):
        raise codec.CodecError("falha qualquer")

    monkeypatch.setattr(probe, "build_window_control", broken)
    meid = meid_of(0)
    probe.ACTIVE_NODES.add(meid)
    probe.OWN_SUBID[meid], probe.PLMN[meid] = 241, bytes.fromhex("00f110")
    feed(probe, meid, captured())
    ev = [e["event"] for e in probe.test_events()]
    assert ev.count("window_error") == 1 and ev.count("window_decision") == 1


def test_catalog_numbers_ues_by_imsi():
    for spec in CATALOG["scenarios"].values():
        for group in CatalogProposals(spec, 0.2).by_window.values():
            assert all(p["ue"] == -1 or p["ue"] >= 1 for p in group)


# --------------------------------------------------------------------------- família A: regra fixa ou modelo
def _s8_windows(arm, run_id):
    """S8 com os valores medidos no NORI v3.00: teto em 79 % com a URLLC sem PRB, e a isac_radar pede 40 % no segundo 5."""
    topology = json.loads((ROOT / "simulations/nori/cenarios/S8B.json").read_text(encoding="utf-8"))["_xapps"]["topology"]
    run = RicWindows("S8B", arm, CATALOG, run_id, closed_loop=CLOSED_LOOP, proposals="xapps", topology=topology,
                     factory=_f2_factory if arm != "B3" else None)
    nodes = {meid_of(0): {"node": {}, "ues": [{"ue_id": 1}, {"ue_id": 2}]}}
    ue = {"cell_id": 1, "gnb": 0, "connected": True, "delay_ms": 2.0}
    native = {"cells": [{"gnb": 0, "cell_id": 1, "prb_util": 0.52}],
              "ues": [{**ue, "ue": 1, "sst": 1, "thp_mbps": 147.5}, {**ue, "ue": 2, "sst": 2, "thp_mbps": 77.2}]}
    out = []
    try:
        for t, props in ((4, (("ranslicer_greenran", 79, 90), ("embb_throughput", 80, 60))), (5, (("isac_radar", 40, 85),))):
            msgs = [{"xapp_id": x, "node_id": meid_of(0), "parameter": "PRB_QUOTA", "value": v, "priority": p}
                    for x, v, p in props]
            d = run.decide(1000 * t, nodes, msgs, None, {**native, "t": t}, {1: 300.0, 2: 300.0})
            out.append(d["decision"])
    finally:
        run.close()
    return run, out


def _f2_factory():
    if str(F2_ROOT) not in sys.path:
        sys.path.insert(0, str(F2_ROOT))
    from cardl.hierarchy import attach_hierarchical
    return attach_hierarchical, {"checkpoint": None}


@needs_f2
@pytest.mark.parametrize("arm, deployed, expected", [("N12", "regra", "regra"), ("N12", "modelo", "modelo"),
                                                     ("N12", None, "modelo"), ("N12R", "modelo", "regra"),
                                                     ("N12M", "regra", "modelo"), ("N12RM", "regra", "regra_medida"),
                                                     ("N12", "regra_medida", "regra_medida")])
def test_family_a_follows_the_deployment_unless_the_arm_fixes_it(monkeypatch, arm, deployed, expected):
    for name in ("CARDL_SELECTION", "CARDL_CHECKPOINT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CARDL_FAMILIES_SELECTION", "off")
    monkeypatch.setenv("CARDL_TIME_BUDGET_MS", "10000")
    if deployed is None:
        monkeypatch.delenv("CARDL_FAMILIA_A", raising=False)
    else:
        monkeypatch.setenv("CARDL_FAMILIA_A", deployed)
    run, (_, second) = _s8_windows(arm, f"teste-ric_S8B_{arm}_seed7")
    assert run.info()["rdl_n2"]["family_a"] == expected and os.environ.get("CARDL_FAMILIA_A") == deployed
    resolution = second["resolutions"][0]
    if expected != "modelo":
        assert resolution["source"] == {"regra": "REGRA_KPM", "regra_medida": "REGRA_MEDIDA"}[expected] and "PRB_QUOTA" in second["selected"][0]
        assert resolution["fallback_reason"] == "" and "isac_radar" in second["selected"][0]
    else:                                                            # sem modelo: a RDL-N1 mantém os 79 %
        assert resolution["fallback_reason"] == "sem checkpoint" and not second["selected"]


def test_probe_subscribes_only_after_the_last_node_settles(probe):
    """docs/07, achado 101: com 12 xApps, a simulação começava antes de o E2Term ter as rotas das últimas assinaturas,
    e o primeiro KPM era descartado. A sonda, cuja assinatura libera a simulação, espera a última gNB e mais 5 s."""
    s = probe.Settling(5.0)
    s.seen("g1", True, 100.0)
    assert not s.ready(104.0)
    s.seen("g2", True, 104.0)                  # a última conexão recomeça a espera
    s.seen("g1", True, 106.0)                  # nó já visto não recomeça
    assert not s.ready(108.9) and s.ready(109.0)
    s.seen("g1", False, 200.0)
    s.seen("g1", True, 210.0)                  # nova execução: espera de novo
    assert not s.ready(214.0) and s.ready(215.0)
