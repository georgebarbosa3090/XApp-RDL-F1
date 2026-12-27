"""Alcance dos conflitos na rede (src/core/network_state.py) e o braço N12A, sobre uma execução gravada no RIC real."""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.closed_loop.window_decision import FOOTPRINT_CELLS, FOOTPRINT_UES_FRAC, route_by_footprint
from src.core.network_state import NetworkStateGraph

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "experiments/runs/pr23ref_S6Ex10_N12_seed9901"
F2 = Path(os.getenv("RDL_F2_ROOT") or ROOT.parent / "XApp-RDL-F2")
gravada = pytest.mark.skipif(not (RUN / "raw/closed_loop_log.jsonl").exists(), reason="execução fora deste checkout")


def janela():
    with (RUN / "raw/closed_loop_log.jsonl").open(encoding="utf-8") as fh:
        return next(e for e in map(json.loads, fh) if e["type"] == "window" and e["proposals"])


def retrato(j):
    g = NetworkStateGraph()
    g.update(j["t"], j["kpm"])
    return g


def acao(gnb, parametro, valor=0.0, ue=None):
    return SimpleNamespace(node_id=f"gnb_{gnb}", parameter=parametro, value=valor, ue_id=ue)


def escuta(u, margem=6.0):
    """Células vizinhas que o UE recebe a até ``margem`` dB da que o atende, direto do registro."""
    r = {int(c) - 1: v for c, v in u["rsrp_dbm"].items()}
    return {c for c, v in r.items() if c != u["gnb"] and v >= r[u["gnb"]] - margem}


@gravada
def test_alcance_confere_com_o_kpm_gravado():
    j = janela()
    g, ues = retrato(j), [u for u in j["kpm"]["ues"] if u["connected"]]
    for c in {u["gnb"] for u in ues}:
        meus = [u for u in ues if u["gnb"] == c]
        fp = g.footprint([acao(c, "PRB_QUOTA")])
        assert (fp["cells"], fp["ues"], fp["ues_total"]) == ([c], len(meus), len(ues))
        potencia = {u["ue"]: u for u in ues if u["gnb"] == c or c in escuta(u)}
        fp = g.footprint([acao(c, "TX_POWER")])
        celulas = {c}.union(*({u["gnb"]} | escuta(u) for u in potencia.values()))
        assert fp["ues"] == len(potencia) and set(fp["cells"]) == celulas
        fp = g.footprint([acao(c, "A3_OFFSET")])
        assert fp["ues"] == sum(bool(escuta(u)) for u in meus)
    u = ues[0]
    destino = next(c for c in range(len(j["kpm"]["cells"])) if c != u["gnb"])
    fp = g.footprint([acao(u["gnb"], "HANDOVER", destino, u["ue"])])
    assert set(fp["cells"]) == {u["gnb"], destino} and fp["ues"] == 1


def test_n12a_exige_a_rdl_hierarquica_e_o_retrato_da_rede():
    with pytest.raises(RuntimeError):
        route_by_footprint(SimpleNamespace(), NetworkStateGraph())
    with pytest.raises(RuntimeError):
        route_by_footprint(SimpleNamespace(route=lambda c: None), None)


@gravada
@pytest.mark.skipif(not (F2 / "cardl/hierarchy.py").exists(), reason="exige o código da Fase 2")
def test_o_alcance_so_acrescenta_conflitos_a_rdl_n2(monkeypatch):
    pytest.importorskip("torch")
    from scripts.closed_loop.orchestrator import hierarchical_factory
    from src.closed_loop import ric_windows
    j, niveis = janela(), {}
    catalogo = json.loads((ROOT / "simulations/ns3/conflicts/catalog.json").read_text(encoding="utf-8"))
    malha = json.loads((ROOT / "simulations/ns3/conflicts/closed_loop.json").read_text(encoding="utf-8"))
    cenario = json.loads((RUN / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    for braco in ("N12", "N12A"):
        w = ric_windows.RicWindows("S6E", braco, catalogo, f"teste-alcance-{braco.lower()}", closed_loop=malha, proposals="xapps",
                       window_s=0.2, topology=cenario["_xapps"]["topology"], factory=hierarchical_factory)
        try:
            assert bool(w.info()["footprint_routing"]) == (braco == "N12A")
            # o caminho do pod: as propostas gravadas entram na janela como as da sonda, com o KPM dela
            monkeypatch.setattr(ric_windows, "events_from_messages", lambda m, t: (list(j["proposals"]), []))
            nos = {f"gnb_001_001_{c['cell_id']:08x}": {} for c in j["kpm"]["cells"]}
            if braco == "N12A":
                with pytest.raises(RuntimeError, match="KPM"):
                    w.decide(round(j["t"] * 1000), nos)
            out = w.decide(round(j["t"] * 1000), nos, native=j["kpm"])
            niveis[braco] = {tuple(sorted(r["involved"])): r for r in out["decision"]["resolutions"]}
        finally:
            w.close()
    n12, n12a = niveis["N12"], niveis["N12A"]
    assert set(n12) == set(n12a)
    for k, r in n12a.items():
        largo = r["footprint_cells"] >= FOOTPRINT_CELLS or r["footprint_ues"] >= FOOTPRINT_UES_FRAC * len(j["kpm"]["ues"])
        assert r["level"] == ("N2" if largo else n12[k]["level"])
    assert any(r["level"] != n12[k]["level"] for k, r in n12a.items())      # nesta janela, o alcance leva algum
