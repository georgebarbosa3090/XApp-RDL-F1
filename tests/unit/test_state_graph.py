"""Grafo de estado da rede (docs/02 §4.5.1): memória da RDL, cópia no SDL, ligação com a decisão e ida ao Neo4j.

Dados de execuções gravadas: a malha nativa do S5 (várias células) e as Indications do S8 capturadas na E2."""

import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.closed_loop.ric_windows import RicWindows
from src.infrastructure.sdl_repository import SdlIndisponivel, SdlRepository
from tests.unit.test_ric_windows import (CATALOG, CLOSED_LOOP, Rmr, captured, clean_sdl, feed, kpm_of,  # noqa: F401
                                         meid_of, native_windows, probe)

ROOT = Path(__file__).resolve().parents[2]


def _load(name, path):
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(monkeypatch, on, windows=None, run_id="estado"):
    """O S5 gravado, decidido de novo janela a janela. Devolve (execução, decisões)."""
    monkeypatch.setenv("RDL_STATE_GRAPH", "true" if on else "false")
    run = RicWindows("S5", "B3", CATALOG, f"{run_id}-{on}", closed_loop=CLOSED_LOOP, proposals="xapps", window_s=0.2)
    out = []
    for w in native_windows()[:windows]:
        messages = [dict(p, node_id=meid_of(p["gnb"]), ue=p["ue"] + 1 if p["ue"] >= 0 else -1) for p in w["proposals"]]
        t_ms, kpm = int(round(w["t"] * 1000)), kpm_of(w)
        run.observe_state(t_ms, kpm)
        out.append(run.decide(t_ms, kpm, messages))
        run.save_window()
    return run, out


def _choice(d):
    return d["t_ms"], d["decision"].get("selected"), [(c["meid"], c["parameter"], c["value"]) for c in d["controls"]]


def test_the_graph_does_not_change_any_decision(monkeypatch):
    run, on = _run(monkeypatch, True)
    run.close()
    other, off = _run(monkeypatch, False)
    assert other.state_graph is None and other.save_window() is None
    other.close()
    assert [_choice(d) for d in on] == [_choice(d) for d in off] and any(d["controls"] for d in on)
    assert [(d["decision"].get("kg_queries"), d["decision"].get("kg_writes")) for d in on] \
        == [(d["decision"].get("kg_queries"), d["decision"].get("kg_writes")) for d in off]


def test_each_decision_points_to_the_state_in_the_sdl(monkeypatch):
    run, decisions = _run(monkeypatch, True)
    try:
        kg, repo = run.app.knowledge_graph, SdlRepository(namespace=run.sdl_namespace)
        ids = [n.id for n in kg.nodes("decision")]
        assert ids
        for did in ids:
            (sid,) = kg.successors(did, "OBSERVED")
            ref = kg.node(sid).attrs
            assert ref["sdl_namespace"] == run.sdl_namespace
            saved = json.loads(run.app.memory._storage.get(ref["sdl_namespace"], {ref["sdl_key"]})[ref["sdl_key"]])
            assert saved["state_id"] == sid and saved["t_ms"] == ref["t_ms"]
        # toda janela atualiza o atual; só as que tiveram proposta são guardadas
        assert repo.load_state_graph()["t_ms"] == decisions[-1]["t_ms"]
        assert set(run.state_graph._kept) == {d["t_ms"] for d in decisions if d["proposals"]}
        repo.close()
    finally:
        run.close()


def test_ue_is_connected_only_to_its_cell_in_each_window(monkeypatch):
    run, _ = _run(monkeypatch, True)
    try:
        data = run.state_graph.history()
        ids = {n["id"] for n in data["nodes"]}
        assert all(e["src"] in ids and e["dst"] in ids for e in data["edges"])
        serving = [e["src"] for e in data["edges"] if e["relation"] == "CONNECTED_TO"]
        assert serving and len(serving) == len(set(serving))
        assert any(e["relation"] == "NEIGHBOR_OF" for e in data["edges"])
    finally:
        run.close()


def test_old_states_leave_the_memory_the_sdl_and_the_knowledge_graph(monkeypatch):
    monkeypatch.setenv("RDL_STATE_MAX_SNAPSHOTS", "3")
    run, decisions = _run(monkeypatch, True, run_id="retencao")
    try:
        kept = sorted(run.state_graph._kept)
        assert len(kept) == 3 and kept == sorted(d["t_ms"] for d in decisions if d["proposals"])[-3:]
        assert set(run.app.memory.keys("state:*")) == {"state:current", *(f"state:{t}" for t in kept)}
        kg = run.app.knowledge_graph
        kg.max_events = 5
        kg._evict()
        assert {n.id for n in kg.nodes("state")} == {s for d in kg.nodes("decision") for s in kg.successors(d.id, "OBSERVED")}
    finally:
        run.close()


def test_sdl_failure_does_not_stop_the_decision(monkeypatch):
    run, _ = _run(monkeypatch, True, windows=0, run_id="falha")
    try:
        original = run.app.memory.save_state_graph
        rows = [w for w in native_windows() if w["proposals"]][:2]

        def fail(*a):
            raise SdlIndisponivel("fora do ar")
        for w, save in zip(rows, (fail, original)):
            run.app.memory.save_state_graph = save
            messages = [dict(p, node_id=meid_of(p["gnb"]), ue=p["ue"] + 1 if p["ue"] >= 0 else -1) for p in w["proposals"]]
            t_ms = int(round(w["t"] * 1000))
            run.observe_state(t_ms, kpm_of(w))
            assert run.decide(t_ms, kpm_of(w), messages)["decision"]["proposal_ids"]
            info = run.save_window()
            assert ("error" in info) == (save is fail)
        times = {int(round(w["t"] * 1000)) for w in rows}          # a segunda gravação levou a primeira
        assert {f"state:{t}" for t in times} <= set(run.app.memory.keys("state:*"))
    finally:
        run.close()


def test_probe_saves_the_state_after_the_end_of_decision(probe):  # noqa: F811
    meid = meid_of(0)
    probe.ACTIVE_NODES.add(meid)
    probe.OWN_SUBID[meid], probe.PLMN[meid] = 241, bytes.fromhex("00f110")
    feed(probe, meid, captured())
    ev = probe.test_events()
    states = [e for e in ev if e["event"] == "state_graph"]
    assert states and not [e for e in states if "error" in e]
    assert [e["t_ms"] for e in states] == [e["t_ms"] for e in ev if e["event"] == "window_decision"]
    order = [(e["t_ms"], e["event"]) for e in ev if e["event"] in ("decision_end", "state_graph")]
    assert order == sorted(order, key=lambda x: (x[0], x[1] == "state_graph"))
    # o grafo traz as medidas do KPM e os ajustes em vigor da célula
    graph = probe.RUN["windows"].state_graph.current()
    by_kind = {}
    for n in graph["nodes"]:
        by_kind.setdefault(n["kind"], []).append(n)
    (cell,) = by_kind["cell_state"]
    assert cell["ues"] == len(by_kind["ue_state"]) > 0 and "prb_quota" in cell and cell["sleeping"] is False
    assert all("thp_mbps" in u for u in by_kind["ue_state"]) and by_kind["slice_state"]
    import rdl_pod
    assert rdl_pod.state_graph({})["state_id"] == graph["state_id"]
    assert rdl_pod.state_graph({"full": ["true"]}) == graph
    first = rdl_pod.state_graph({"history": ["true"], "limit": ["1"]})
    rest = rdl_pod.state_graph({"history": ["true"], "since": [str(first["last_t_ms"])]})
    assert rest["last_t_ms"] is None or first["last_t_ms"] < rest["last_t_ms"]


class _Neo4j:
    """API HTTP do Neo4j que guarda os nós e a marca de exportação, e a fonte ``/kg`` e ``/state`` da RDL."""

    def __init__(self, run, has_state=True):
        outer, self.nodes, self.posts = self, {}, []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, body, code=200):
                self.send_response(code)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def do_GET(self):
                from urllib.parse import parse_qs, urlparse
                url = urlparse(self.path)
                if url.path == "/kg":
                    return self._json(run.app.knowledge_graph.to_dict())
                if not has_state:
                    return self._json({}, 404)
                q = {k: int(v[0]) for k, v in parse_qs(url.query).items() if k in ("since", "limit")}
                self._json(run.state_graph.history(q["since"], q["limit"]))

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.posts.append(body["statements"])
                results = []
                for s in body["statements"]:
                    p = s.get("parameters", {})
                    if "RETURN max" in s["statement"]:
                        done = [n["t_ms"] for i, n in outer.nodes.items() if i.startswith(p["prefix"]) and n.get("exported")]
                        results.append({"data": [{"row": [max(done) if done else None]}]})
                    elif "SET n.exported" in s["statement"]:
                        for i in p["ids"]:
                            outer.nodes[i]["exported"] = True
                    elif "MERGE (n:RdlNode" in s["statement"]:
                        for r in p["rows"]:
                            outer.nodes.setdefault(r["id"], {}).update(r["props"])
                self._json({"results": results, "errors": []})

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def test_states_of_the_decisions_go_to_neo4j_once(monkeypatch):
    run, _ = _run(monkeypatch, True, run_id="neo4j")
    job = _load("export_kg_job_state", "deploy/helm/kg-neo4j/files/export_kg_job.py")
    db = _Neo4j(run)
    try:
        total = len(run.state_graph._kept)
        assert total > job.STATE_BATCH
        assert job.export_once(db.url, db.url, "neo4j", "u", "p")["states"] == total
        states = [i for i, n in db.nodes.items() if n["kind"] == "state" and n.get("exported")]
        assert len(states) == total
        assert job.export_once(db.url, db.url, "neo4j", "u", "p")["states"] == 0      # nada é reenviado
    finally:
        db.close()
        run.close()


def test_source_without_state_exports_only_the_knowledge_graph(monkeypatch):
    run, _ = _run(monkeypatch, True, windows=40, run_id="semestado")
    job = _load("export_kg_job_nostate", "deploy/helm/kg-neo4j/files/export_kg_job.py")
    db = _Neo4j(run, has_state=False)
    try:
        assert job.export_once(db.url, db.url, "neo4j", "u", "p")["states"] == 0 and db.nodes
    finally:
        db.close()
        run.close()


def test_view_without_a_run_answers_none():
    rdl_pod = _load("rdl_pod_state", "deploy/helm/xapp-kpm-probe/files/rdl_pod.py")
    rdl_pod._decider = None
    assert rdl_pod.state_graph({}) is None
    rdl_pod._decider = SimpleNamespace(app=object())              # decisor persistente: sem grafo de estado
    assert rdl_pod.state_graph({"full": ["true"]}) is None
