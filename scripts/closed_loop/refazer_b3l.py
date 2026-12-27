#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Refaz, sem simular, as decisões gravadas do B3 com a tabela fixa (B3) e com a medida (B3L) (docs/preregistros/21).

    python scripts/closed_loop/refazer_b3l.py --medidas resultado_pr21.json --json saida.json <execução B3> ...

As propostas, a ordem de chegada e as políticas A1 são as do ``raw/closed_loop_log.jsonl``; o decisor é o da bancada
(``RicWindows``). Se o B3 refeito não repete o gravado, a execução não conta. A tabela de cada execução é medida sem a
semente dela. Depois da primeira janela diferente a rede reagiria de outro modo: só a primeira diferença é exata.
Precisa do DBaaS (DBAAS_SERVICE_HOST e DBAAS_SERVICE_PORT).
"""

import argparse
import json
import sys
import uuid
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop.medir_dependencias import KPI, SEMENTES_MIN, passa

CATALOGO = ROOT / "simulations/ns3/conflicts/catalog.json"
MALHA = ROOT / "simulations/ns3/conflicts/closed_loop.json"
POLITICAS = {("20001", "greenran-rdl"): ("sla_weight", "energy_weight", "allow_neighbor_sleep", "low_power_threshold_dbm"),
             ("20000", "rdl-governance"): ("xapp_modes", "xapp_priority_caps")}       # a quarentena vem da rApp GO
SEMENTES_MUDAM = 4


def tabela_sem(semente, dependencias):
    """Dependências que passam sem os dados de ``semente``: {"local": {parâmetro: [KPI]}, "vizinha": {...}}."""
    out = {"local": defaultdict(set), "vizinha": defaultdict(set)}
    for nome, d in dependencias.items():
        parametro, grupo, kpi = nome.split(" | ")
        if d["resultado"] not in ("passa", "não passa"):
            continue
        r = {tuple(k.split()): v for k, v in d["por_cenario_e_semente"].items()}
        resto = {k: v for k, v in r.items() if k[1] != semente}
        if passa(resto, SEMENTES_MIN - (len(resto) < len(r))):
            out["vizinha" if grupo == "vizinha" else "local"][parametro].add(KPI[kpi])
    return {e: {p: sorted(k) for p, k in v.items()} for e, v in out.items()}


def observa_estado(w, janela):
    """Monta o grafo de estado da janela a partir do KPM gravado, como ``RicWindows.observe_state`` faz com o da E2."""
    from src.greenran.common import CellSample, SliceKpi, UeKpi
    kpm, t_ms = janela["kpm"], round(janela["t"] * 1000)
    nome = {str(c["cell_id"]): f"gnb_{c['gnb']}" for c in kpm["cells"]}
    amostras = {f"gnb_{c['gnb']}": CellSample(f"gnb_{c['gnb']}", janela["t"], load_pct=None if c.get("prb_util") is None
                                             else 100.0 * c["prb_util"]) for c in kpm["cells"]}
    for u in kpm["ues"]:
        if not u.get("connected"):
            continue
        s, sst = amostras[f"gnb_{u['gnb']}"], int(u.get("sst") or 1)
        s.ues.append(UeKpi(str(u["ue"]), s.cell_id, u.get("sinr_db"),
                           {nome[k]: v for k, v in (u.get("rsrp_dbm") or {}).items() if k in nome}, u["thp_mbps"], sst))
        fatia = s.slices.setdefault(sst, SliceKpi())
        fatia.ues, fatia.thp_mbps = fatia.ues + 1, fatia.thp_mbps + u["thp_mbps"]
    sid = w.state_graph.observe(t_ms, amostras, {f"gnb_{c['gnb']}": c for c in kpm["cells"]}, w.app.inter_cell_rules.neighbors)
    w.app.observed_state = {"id": sid, "run_id": w.run_id, "t_ms": t_ms}


def refaz(run, tabela, braco="B3"):
    """Ids escolhidos e conflitos por janela; ``tabela``: None ou a tabela medida (B3L); ``braco``: quem decide."""
    from src.closed_loop.ric_windows import RicWindows
    from src.core.learned_knowledge import apply_learned
    linhas = [json.loads(x) for x in (run / "raw/closed_loop_log.jsonl").read_text(encoding="utf-8").splitlines()]
    janelas = [w for w in linhas if w["type"] == "window"]
    cenario = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    potencia = {f"gnb_{c['gnb']}": c["tx_power_dbm"] for c in janelas[0]["kpm"]["cells"] if c.get("tx_power_dbm") is not None}
    w = RicWindows(linhas[0]["scenario"], braco, json.loads(CATALOGO.read_text(encoding="utf-8")),
                   f"refazer-{uuid.uuid4().hex[:12]}", closed_loop=json.loads(MALHA.read_text(encoding="utf-8")),
                   proposals="xapps", window_s=linhas[0]["window_s"], topology=(cenario.get("_xapps") or {}).get("topology"),
                   initial_power_dbm=potencia)
    try:
        if tabela is not None:
            apply_learned(w.app, {"seed_left_out": "", "file_sha256": None, **tabela})
        vigente, out = {}, []
        for j in janelas:
            for alvo, campos in POLITICAS.items():
                nova = {k: v for k, v in (j.get("a1") or {}).items() if k in campos}
                if nova and nova != vigente.get(alvo):
                    w.app.a1_policies.put_policy(*alvo, nova)
                    vigente[alvo] = nova
            w.baseline.observe_kpm(j["kpm"], None)              # só os braços com termo medido usam
            if w.app.state_advisor is not None:
                observa_estado(w, j)
            acoes, registro = w.baseline.decide(j["proposals"], j["t"])
            out.append((sorted(a["id"] for a in acoes),
                        sorted((r["conflict_type"], *sorted(r["involved"])) for r in registro.get("resolutions") or []),
                        registro.get("state_queries") or []))
        return janelas, out
    finally:
        w.app.memory.deferred = False
        from src.infrastructure.sdl_repository import SdlRepository
        nome = w.sdl_namespace
        w.close()
        sdl = SdlRepository(namespace=nome)
        sdl.clear()
        sdl.close()


def compara(run, dependencias):
    run = Path(run)
    semente = run.name.rsplit("seed", 1)[1]
    janelas, b3 = refaz(run, None)
    _, b3l = refaz(run, tabela_sem(semente, dependencias))
    gravado = [sorted(j["decision"].get("selected") or []) for j in janelas]
    muda = [i for i, (a, b) in enumerate(zip(b3, b3l)) if a[0] != b[0]]
    out = {"execucao": run.name, "cenario": run.name.split("_")[1], "semente": semente,
           "janelas_com_proposta": sum(bool(j["proposals"]) for j in janelas),
           "b3_repete_o_gravado": [x[0] for x in b3] == gravado,
           "janelas_com_outra_decisao": len(muda),
           "conflitos_b3": sum(len(x[1]) for x in b3), "conflitos_b3l": sum(len(x[1]) for x in b3l)}
    if muda:
        i = muda[0]
        out["primeira"] = {"t_s": janelas[i]["t"], "so_no_b3": sorted(set(b3[i][0]) - set(b3l[i][0])),
                           "so_no_b3l": sorted(set(b3l[i][0]) - set(b3[i][0])),
                           "conflitos_so_no_b3l": [list(c) for c in b3l[i][1] if c not in b3[i][1]],
                           "conflitos_so_no_b3": [list(c) for c in b3[i][1] if c not in b3l[i][1]]}
    return out


def resume(linhas):
    por = defaultdict(lambda: defaultdict(bool))
    for r in linhas:
        if r["b3_repete_o_gravado"]:
            por[r["cenario"]][r["semente"]] |= r["janelas_com_outra_decisao"] > 0
    tab = {c: {"sementes": len(s), "com_outra_decisao": sum(s.values())} for c, s in sorted(por.items())}
    return {"cenarios": tab, "nao_repetem": [r["execucao"] for r in linhas if not r["b3_repete_o_gravado"]],
            "propor_campanha": any(t["com_outra_decisao"] >= SEMENTES_MUDAM for t in tab.values())}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--medidas", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    dep = json.loads(Path(a.medidas).read_text(encoding="utf-8"))["dependencias"]
    with Pool(3) as p:
        linhas = p.starmap(compara, [(r, dep) for r in sorted(set(a.execucoes))], chunksize=1)
    out = {"resumo": resume(linhas), "tabela_sem_semente": {s: tabela_sem(s, dep) for s in sorted({x["semente"] for x in linhas})},
           "execucoes": linhas}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out["resumo"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
