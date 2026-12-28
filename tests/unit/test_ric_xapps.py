"""xApps reais na decisão por janela (``src/closed_loop/ric_xapps.py``) e valores do Helm por cenário.

O KPM dos testes são as Indications capturadas na E2 (``tests/fixtures/e2``) e os cenários do repositório."""

import importlib
import importlib.util
import json
from pathlib import Path

import pytest

from src.closed_loop.ric_xapps import NativeKpm, RanState, SlaMeter, offered_mbps, samples_from_nori
from src.e2.v3 import codec

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/e2/nori_S8_B3_xapps_seed9601_indications.jsonl"
MEID = "gnb_001_001_00000001"


def scenario(name):
    return json.loads((ROOT / f"simulations/nori/cenarios/{name}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def windows():
    """Janelas completas (nó e UEs) das Indications capturadas: instante -> KPM do nó."""
    e2sm, out = codec.E2smCodec(), {}
    for line in FIXTURE.read_text(encoding="utf-8").splitlines():
        pdu = codec.decode_e2ap_pdu(bytes.fromhex(json.loads(line)["pdu_hex"]))
        kpm = e2sm.kpm_decode_indication(pdu["indication_header"], pdu["indication_message"])
        out.setdefault(kpm["collect_start_raw"], {})["node" if kpm["format"] == 1 else "ues"] = \
            kpm["node"] if kpm["format"] == 1 else kpm["ues"]
    return {t: e for t, e in sorted(out.items()) if {"node", "ues"} <= set(e)}


def test_samples_follow_the_captured_kpm(windows):
    assert windows
    for t, entry in windows.items():
        s = samples_from_nori({MEID: entry}, t / 1000.0)["gnb_0"]
        assert s.load_pct == entry["node"].get("RRU.PrbTotDl")
        assert [u.ue_id for u in s.ues] == [str(u["ue_id"]) for u in entry["ues"]]
        total = sum(u["measurements"].get("DRB.UEThpDl", 0.0) for u in entry["ues"]) / 1000.0
        assert sum(x.thp_mbps for x in s.slices.values()) == pytest.approx(total)
        assert sum(x.ues for x in s.slices.values()) == len(entry["ues"])
        assert all(set(u.rsrp_dbm) <= {"gnb_0"} for u in s.ues)


def test_ran_state_changes_only_with_the_ack_and_goes_to_the_sdl():
    from src.infrastructure.sdl_repository import SdlRepository
    repo = SdlRepository(namespace="teste-ran-state")
    try:
        state = RanState(scenario("S5"), repo)
        assert repo.load_ran_state()["gnb_1"]["a3_offset_db"] == 3.0
        assert state.acknowledged(1, "A3_OFFSET", 4.0) and state.acknowledged(0, "CELL_STATE", 0)
        assert not state.acknowledged(1, "A3_OFFSET", 4.0) and not state.acknowledged(0, "HANDOVER", 1)
        seen = repo.load_ran_state()
        assert (seen["gnb_1"]["a3_offset_db"], seen["gnb_0"]["sleeping"], seen["gnb_0"]["a3_offset_db"]) == (4.0, True, 3.0)
        s = samples_from_nori({MEID: {"node": {}}}, 1.0, seen)["gnb_0"]
        assert s.tx_power_dbm is None and s.a3_offset_db == 3.0
    finally:
        repo.clear()
        repo.close()
    assert RanState(scenario("S1")).cells["gnb_0"]["a3_offset_db"] is None    # sem handover de margem ajustável


def test_native_kpm_matches_the_samples_of_the_xapps(windows):
    native = NativeKpm(scenario("S8"))
    for t, entry in windows.items():
        out = native.convert({MEID: entry}, t / 1000.0, RanState(scenario("S8")).cells)
        sample, cell = samples_from_nori({MEID: entry}, t / 1000.0)["gnb_0"], out["cells"][0]
        # a captura é anterior à medida RRU.PrbTotDl: carga ausente nos dois formatos
        assert cell["prb_util"] is None and sample.load_pct is None and cell["n_ues"] == len(sample.ues)
        assert cell["cell_id"] == 1 and cell["tx_power_dbm"] == 4.0 and cell["prb_quota"] == 100.0
        assert {u["ue"]: (u["sst"], u["sinr_db"]) for u in out["ues"]} == {int(u.ue_id): (u.sst, u.sinr_db) for u in sample.ues}


def test_native_kpm_offer_by_imsi_headers_and_lost_ue():
    s5, node = scenario("S5"), {"RRU.PrbTotDl": 50}
    ue = lambda i, kbps=4336.0: {"ue_id": i, "measurements": {"DRB.UEThpDl": kbps, "DRB.RlcSduDelayDl": 43.0,  # noqa: E731
                                                              "RF.RSRP.cell.1": -100.0, "RF.RSRP.cell.9": -90.0}}
    native = NativeKpm(s5)
    native.convert({MEID: {"node": node, "ues": [ue(i) for i in range(2, 25)]}}, 0.2)
    assert native.offered() == {}                                   # falta um UE: não dá para saber quem é quem
    out = native.convert({MEID: {"node": node, "ues": [ue(i) for i in range(2, 26)]}}, 0.4)   # o NORI começa no IMSI 2
    assert native.offered() == {i: pytest.approx(4.096) for i in range(2, 26)}
    assert out["ues"][0]["thp_mbps"] == pytest.approx(4.096) and out["ues"][0]["delay_ms"] == pytest.approx(4.3)
    assert out["ues"][0]["rsrp_dbm"] == {"1": -100.0}               # célula que não é da execução fica de fora
    out = native.convert({MEID: {"node": node, "ues": [ue(i) for i in range(3, 26)]}}, 0.6)
    assert [u["ue"] for u in out["ues"] if not u["connected"]] == [2] and out["cells"][0]["n_ues"] == 23


def test_offer_of_the_slice_comes_from_the_scenario():
    assert offered_mbps(scenario("S5")) == pytest.approx(24 * 512 * 8 / 1000)
    assert offered_mbps(scenario("S1")) == pytest.approx(14 * 1024 * 8 / 200)
    assert offered_mbps(scenario("S2")) == pytest.approx(10 * 1400 * 8 / 200)          # um terço dos 30 UEs
    assert offered_mbps(scenario("S1"), sst=2) == pytest.approx(6 * 128 * 8 / 1000)


def test_sla_meter_uses_the_last_seconds(windows):
    meter = SlaMeter(scenario("S8"), span_s=3.0)
    assert meter.view()["embb_thp_mbps"] is None
    for t, entry in windows.items():
        meter.add(t / 1000.0, {MEID: entry})
    used = [t for t in windows if t > 1000 and t > max(windows) - 3000
            and any(u["measurements"].get("DRB.NetworkSlicing.SST", 1) == 1 for u in windows[t]["ues"])]
    assert meter.view()["windows"] == len(used)


def _s6e_scales_from_2_to_30_xapps_over_the_same_network(mod):
    """S6E: cada degrau contém o anterior; o de 6 tem as xApps do S6 e o de 12, todas as do projeto com pod.

    Os de 20 e 30 acrescentam variantes (pré-registro 31): mesma classe, com id, parâmetros e permutação do KPM próprios."""
    previous = set()
    for n in (2, 4, 6, 8, 10, 12, 20, 30):
        v = mod.values(f"S6Ex{n:02d}", "xapps")
        names = {x["name"] for x in v["xapps"]}
        assert len(names) == n and previous < names and len({x["measPerm"] for x in v["xapps"]}) == n
        assert mod.values(f"S6Ex{n:02d}", "assinaturas") == n + 1
        sonda = mod.values(f"S6Ex{n:02d}", "sonda")["rc"]
        assert sonda["scenario"] == "S6E" and len(set(sonda["window"]["xapps"])) == n
        assert set(v["window"]["neighbors"]) == {"gnb_0", "gnb_1", "gnb_2", "gnb_3"}
        previous = names
        if n == 6:
            assert names == {x["name"] for x in mod.values("S6", "xapps")["xapps"]}
        if n == 12:
            assert names == {p[0] for p in mod.PODS.values()} and not any("xappId" in x for x in v["xapps"])
    variants = [x for x in v["xapps"] if "xappId" in x]
    assert len(variants) == 18 and not any(x["a1Types"] for x in variants)
    assert mod.A3_PROBE_POD[2] not in {x["measPerm"] for x in v["xapps"]}
    kinds = {p[1]: (m, c) for c, p in mod.PODS.items() for _, m, k in mod.scenario_xapps("S6Ex30") if k == c}
    configs = {(x["kind"], json.dumps({**getattr(importlib.import_module(kinds[x["kind"]][0]), kinds[x["kind"]][1]).DEFAULTS,
                                       **x.get("params", {})}, sort_keys=True)) for x in v["xapps"]}
    assert len(configs) == 30                                                            # nenhuma xApp repetida
    for x in variants:
        module, cls = kinds[x["kind"]]
        assert set(x["params"]) <= set(getattr(importlib.import_module(module), cls).DEFAULTS)
    for wrong in ("S6E", "S6Ex03", "S6x04"):
        with pytest.raises(SystemExit):
            mod.values(wrong, "xapps")
    per_slice = [offered_mbps(scenario("S6E"), sst) for sst in (1, 2, 3)]
    assert per_slice[0] > per_slice[1] > per_slice[2] > 0                                # três demandas diferentes


@pytest.mark.parametrize("name, xapps", [("S9", ["energysaver", "ts-gr"]), ("S10", ["energysaver", "ts-gr"]),
                                         ("S12", ["energysaver", "qslice"]), ("S14", ["isac-radar", "qslice"]),
                                         ("S15", ["energysaver", "rogue", "ts-gr"])])
def test_scenarios_s9_to_s15_follow_the_catalog(name, xapps):
    """O arquivo do NORI descreve a mesma rede e o mesmo tráfego dos argumentos do catálogo, e as xApps têm pod."""
    spec = importlib.util.spec_from_file_location("valores_ric", ROOT / "scripts/closed_loop/valores_ric.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert sorted(x["name"] for x in mod.values(name, "xapps")["xapps"]) == xapps
    catalog = json.loads((ROOT / "simulations/ns3/conflicts/catalog.json").read_text(encoding="utf-8"))["scenarios"]
    args = dict(a[2:].split("=", 1) for a in catalog[name]["args"])
    sc = json.loads((ROOT / f"simulations/nori/cenarios/{name}.json").read_text(encoding="utf-8"))
    radio = sc["radio"]
    assert (radio["canal"], sc["simTime"]) == (args["channel"], float(args["simTime"]))
    assert radio["larguraHz"] == float(args.get("bandwidth", 100e6)) and radio["frequenciaHz"] == float(args.get("centralFreq", 3.5e9))
    assert radio["potenciaDbm"] == float(args.get("txPowerDbm", 43))
    assert (radio.get("coordenadas") == "geograficas") == args["channel"].startswith("NTN")
    assert [g["posicao"] for g in sc["gnbs"]] == [[float(v) for v in g.split(",")] for g in args["gnbs"].split(";")]
    groups = [[float(v) for v in g.split(",")] for g in args["ueGroups"].split(";")]
    assert len(groups) == len(sc["ues"])
    for (n, cx, cy, rmin, rmax, ms, vx, vy, z), ue in zip(groups, sc["ues"]):
        assert (ue["quantidade"], ue["posicao"]["centro"], ue["posicao"]["raio"], ue["posicao"]["z"]) == (n, [cx, cy], [rmin, rmax], z)
        assert vx == vy == 0 and "mobilidade" not in ue
        assert ue["perfis"][0]["trafego"] == [{"bytes": int(args.get("packetSize", 1024)), "intervaloUs": ms * 1000}]


def test_helm_values_list_the_xapps_of_the_native_loop():
    spec = importlib.util.spec_from_file_location("valores_ric", ROOT / "scripts/closed_loop/valores_ric.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    s5 = mod.values("S5", "xapps")
    assert [x["name"] for x in s5["xapps"]] == ["load-balancer", "mro", "ts-gr"]
    assert s5["window"]["neighbors"] == {"gnb_0": ["gnb_1"], "gnb_1": ["gnb_0"]} and s5["kpm"]["reportingPeriodMs"] == 200
    assert mod.values("S5", "sonda")["rc"]["window"]["xapps"] == ["load_balancer", "mro", "traffic_steering"]
    assert mod.values("S5", "assinaturas") == 4
    _s6e_scales_from_2_to_30_xapps_over_the_same_network(mod)
    s13 = mod.values("S13", "xapps")                 # o injetor de falhas não é xApp; vizinhança nos dois sentidos
    assert [x["name"] for x in s13["xapps"]] == ["energysaver", "ts-gr"] and mod.values("S13", "assinaturas") == 3
    assert s13["window"]["neighbors"] == {"gnb_0": ["gnb_1", "gnb_2"], "gnb_1": ["gnb_0", "gnb_2"],
                                          "gnb_2": ["gnb_0", "gnb_1"]}
    for sc in ("S1", "S2", "S3", "S4", "S7"):
        perms = [x["measPerm"] for x in mod.values(sc, "xapps")["xapps"]]
        assert perms and len(perms) == len(set(perms))
