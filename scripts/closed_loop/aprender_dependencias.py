# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Aprende dos registros quais indicadores cada parâmetro de controle move, na célula e nas vizinhas (braço B3L).

Para cada controle confirmado pela RAN (``control_request`` com ``control_outcome`` ACK), compara cada indicador
da célula antes (janelas em (t − 0,8 s, t]) e depois ((t + 0,2 s, t + 1,0 s]). A diferença é dividida pela
variação normal do mesmo indicador na mesma célula e execução, medida do mesmo jeito em instantes sem controle
nela (|z|). Um parâmetro move um indicador quando há pelo menos ``--min-eventos`` controles e a mediana de |z|
chega a ``--z``. Vizinha é a célula com UE que escuta a célula controlada (grafo de estado da rede). Controles com
outro controle na mesma célula em [t − 1 s, t + 1 s] ficam de fora (efeito misturado).

Indicadores, por célula: ``DRB.UEThpDl`` (soma dos UEs), ``RRU.PrbUsedDl`` (% dos PRBs), ``L1M.DL-sinr`` (média do
SINR dos UEs) e ``DRB.RlcSduDelayDl`` (média do atraso dos UEs), os nomes da tabela fixa da Percepção.

Saída: uma tabela por semente deixada de fora (``folds``), para a execução da semente S nunca usar dado dela, e a
tabela com todas (``todas``), só para leitura. Limiares fixados antes de qualquer execução do B3L.

Uso: python scripts/closed_loop/aprender_dependencias.py --saida simulations/nori/conhecimento/dependencias_aprendidas.json \
         experiments/runs/nori3_*_N12_seed99* experiments/runs/s6e_p1_*_N12_seed99* experiments/antes_correc*/*
"""

import argparse
import gzip
import hashlib
import json
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.closed_loop.multicell_loop import cell_of_meid, gnb_index_of_cell  # noqa: E402
from src.core.network_state import NetworkStateGraph  # noqa: E402

KPIS = ("DRB.UEThpDl", "RRU.PrbUsedDl", "L1M.DL-sinr", "DRB.RlcSduDelayDl")
ANTES, DEPOIS_INI, DEPOIS_FIM, ISOLA = 0.8, 0.2, 1.0, 1.0


def gnb_of_meid(meid):
    c = cell_of_meid(meid)
    return gnb_index_of_cell(c) if c is not None and c >= 1 else None


def ler(run: Path):
    """Retratos por janela {t: NetworkStateGraph} e controles confirmados [(t, gNB, parâmetro)]."""
    f = run / "ric" / "kpm-probe_events.jsonl.gz"
    janelas, ultimo, pedidos, ok = defaultdict(dict), {}, [], set()
    for line in gzip.open(f, "rt", encoding="utf-8"):
        e = json.loads(line)
        ev = e.get("event")
        if ev == "kpm":
            m = e["meid"]
            if "node" in e and e.get("t_raw") is not None:
                ultimo[m] = round(e["t_raw"] / 1000, 3)
                janelas[ultimo[m]].setdefault(m, {})["node"] = e["node"]
            elif e.get("ues") and m in ultimo:
                entry = janelas[ultimo[m]].setdefault(m, {})
                known = {u.get("ue_id") for u in entry.get("ues", [])}
                entry["ues"] = entry.get("ues", []) + [u for u in e["ues"] if u.get("ue_id") not in known]
        elif ev == "control_request" and e.get("cell_id") is not None:
            pedidos.append((e["control_seq"], round(e["t_ms"] / 1000, 3), gnb_index_of_cell(int(e["cell_id"])), e["parameter"]))
        elif ev == "control_outcome" and e.get("outcome") == "ACK":
            ok.add(e["control_seq"])
    retratos = {}
    for t, kpm in sorted(janelas.items()):
        g = NetworkStateGraph(gnb_of_cell=gnb_index_of_cell)
        g.update(t, kpm, gnb_of_meid)
        retratos[t] = g
    return retratos, [(t, g, p) for s, t, g, p in pedidos if s in ok], hashlib.sha256(f.read_bytes()).hexdigest()


def media(retratos, ts, g, k):
    v = [retratos[t].cells[g][k] for t in ts if g in retratos[t].cells and retratos[t].cells[g].get(k) is not None]
    return st.mean(v) if v else None


def delta(retratos, T, t, g, k):
    a = media(retratos, [x for x in T if t - ANTES < x <= t + 1e-9], g, k)
    b = media(retratos, [x for x in T if t + DEPOIS_INI < x <= t + DEPOIS_FIM + 1e-9], g, k)
    return None if a is None or b is None else b - a


def eventos(run: Path):
    """[(parâmetro, escopo, KPI, |z|)] de uma execução."""
    retratos, ctl, _ = ler(run)
    T = sorted(retratos)
    por_celula = defaultdict(list)
    for t, g, _p in ctl:
        por_celula[g].append(t)
    quieto = lambda g, t: all(abs(t - x) > ISOLA for x in por_celula.get(g, ()))
    ruido = {}
    for g in {c for r in retratos.values() for c in r.cells}:
        for k in KPIS:
            d = [delta(retratos, T, t, g, k) for t in T if quieto(g, t)]
            d = [x for x in d if x is not None]
            ruido[g, k] = st.pstdev(d) if len(d) >= 10 else None
    out = []
    for t, g, p in ctl:
        if sum(abs(t - x) <= ISOLA for x in por_celula[g]) > 1:
            continue
        r = retratos.get(max((x for x in T if x <= t + 1e-9), default=None) or T[0])
        vizinhas = {u["cell"] for u in r.ues.values() if g in u["hears"] and u["cell"] != g}
        for escopo, celulas in (("local", {g}), ("vizinha", {c for c in vizinhas if quieto(c, t)})):
            for c in celulas:
                for k in KPIS:
                    d, s = delta(retratos, T, t, c, k), ruido.get((c, k))
                    if d is not None and s:
                        out.append((p, escopo, k, abs(d) / s))
    return out


def tabela(evs, z, n_min):
    agrupado = defaultdict(list)
    for p, escopo, k, v in evs:
        agrupado[p, escopo, k].append(v)
    res = {"local": defaultdict(list), "vizinha": defaultdict(list)}
    n = defaultdict(int)
    for (p, escopo, k), v in sorted(agrupado.items()):
        if escopo == "local":
            n[p] = max(n[p], len(v))
        if len(v) >= n_min and st.median(v) >= z:
            res[escopo][p].append(k)
    return {"local": dict(res["local"]), "vizinha": dict(res["vizinha"]), "eventos": dict(n),
            "mediana_z": {f"{p}|{e}|{k}": round(st.median(v), 3) for (p, e, k), v in sorted(agrupado.items())}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--saida", required=True)
    ap.add_argument("--z", type=float, default=1.5)
    ap.add_argument("--min-eventos", type=int, default=5)
    a = ap.parse_args(argv)
    runs = sorted({Path(r) for r in a.runs if (Path(r) / "ric" / "kpm-probe_events.jsonl.gz").exists()})
    if not runs:
        sys.exit("nenhuma execução com ric/kpm-probe_events.jsonl.gz")
    por_run, fontes = {}, []
    for r in runs:
        por_run[r] = eventos(r)
        fontes.append({"execucao": r.name, "origem": str(r.parent.name), "eventos": len(por_run[r]),
                       "sha256": hashlib.sha256((r / "ric" / "kpm-probe_events.jsonl.gz").read_bytes()).hexdigest()})
        print(r.name, len(por_run[r]), "medidas", file=sys.stderr)
    semente = lambda r: (re.search(r"_seed(\d+)", r.name) or [None, None])[1]
    sementes = sorted({semente(r) for r in runs if semente(r)})
    folds = {s: tabela([e for r in runs if semente(r) != s for e in por_run[r]], a.z, a.min_eventos) for s in sementes}
    sha = hashlib.sha256("".join(f["sha256"] for f in fontes).encode()).hexdigest()
    out = {"metodo": {"antes_s": ANTES, "depois_s": [DEPOIS_INI, DEPOIS_FIM], "isolamento_s": ISOLA, "z_mediana": a.z,
                      "min_eventos": a.min_eventos, "kpis": KPIS, "vizinha": "célula com UE que escuta a controlada (grafo de estado, margem de 6 dB)",
                      "programa": "scripts/closed_loop/aprender_dependencias.py"},
           "fontes": fontes, "sha256_fontes": sha, "folds": folds,
           "todas": tabela([e for r in runs for e in por_run[r]], a.z, a.min_eventos)}
    Path(a.saida).parent.mkdir(parents=True, exist_ok=True)
    Path(a.saida).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"sementes": sementes, "todas": {k: out["todas"][k] for k in ("local", "vizinha", "eventos")}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
