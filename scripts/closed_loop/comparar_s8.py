#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Compara braços do S8 no NORI v3.00 (docs/preregistros/14): vazão e atraso por fatia, teto em vigor e quem decidiu.

    python scripts/closed_loop/comparar_s8.py [--linha-do-tempo] [--json saida.json] <execução> ...

Medidas do segundo 2 ao fim, de ``raw/rdl_kpi_por_ue.csv`` (UE 1 = eMBB, UE 2 = URLLC) e de ``ric/kpm-probe_events``.
"""

import argparse
import csv
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

INICIO_S, ALVO_EMBB_MBPS = 2.0, 30.0            # alvo da RANSlicer (embb_min_thp_mbps)


def eventos(run: Path):
    with gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        return [json.loads(x) for x in fh if x.strip()]


def analisa(run: Path, mostra: bool = False):
    ev = eventos(run)
    janelas = [e for e in ev if e["event"] == "window_decision"]
    ue = defaultdict(lambda: defaultdict(list))
    for r in csv.DictReader((run / "raw/rdl_kpi_por_ue.csv").open(encoding="utf-8")):
        t = float(r["t_end_s"])
        if t > INICIO_S:
            ue[int(r["imsi"])][int(t - 1e-6)].append((float(r["throughput_mbps"]), float(r["mean_delay_ms"])))
    seg = {u: {s: tuple(mean(x) for x in zip(*v)) for s, v in d.items()} for u, d in ue.items()}
    embb, urllc = ([seg[u][s] for s in sorted(seg[u])] for u in (1, 2))
    props, teto, em_vigor = {}, {}, None
    enviados = {(e["t_ms"]): e for e in ev if e["event"] == "control_request"}
    aceitos = {e["t_ms"] for e in ev if e["event"] == "control_outcome" and e["outcome"] == "ACK"}
    origem, motivos, prioridade, escolhas = Counter(), Counter(), Counter(), Counter()
    for w in janelas:
        props.update({p["id"]: p for p in w["proposals"]})
        for r in w["decision"].get("resolutions") or []:
            cands = [props[i] for i in r["involved"]]
            if r["conflict_type"] != "DIRECT":
                continue
            origem[r.get("source") or "H_RDL"] += 1
            if r.get("level") and r.get("source") != "MAPPO":
                motivos[r.get("fallback_reason") or r.get("route_reason")] += 1
            venc = [props[i] for i in r["winners"]]
            antigo = [c for c in cands if c["t"] < w["t_ms"] / 1000]
            manteve = bool(venc) and (venc[0]["t"] < w["t_ms"] / 1000)
            maior = max(c["priority"] for c in cands)
            prioridade["igual" if venc and venc[0]["priority"] == maior else "diferente"] += 1
            escolhas["manteve o teto" if manteve else (venc[0]["xapp_id"] if venc else "nenhuma")] += 1
            if mostra:
                print(f"  t={w['t_ms'] / 1000:4.0f} s  " + " | ".join(
                    f"{c['xapp_id']}:{c['value']:g}/p{c['priority']}{'*' if c in antigo else ''}" for c in cands)
                    + f"  -> {'mantém ' if manteve else ''}{venc[0]['value'] if venc else None:g}"
                    + f"  [{r.get('source') or 'RDL-N1'} {r.get('confidence') or ''} {r.get('fallback_reason') or ''}]")
        c = enviados.get(w["t_ms"])
        if c and w["t_ms"] in aceitos:
            em_vigor = c["value"]
            if mostra:
                print(f"  t={w['t_ms'] / 1000:4.0f} s  teto em vigor: {em_vigor:g} % ({c['xapp_id']})")
        teto[w["t_ms"]] = em_vigor
    n2 = next((e.get("rdl_n2") for e in ev if e["event"] == "window_run_start"), None) or {}
    m = re.search(r"_S8[BCD]?(?:x\d\d)?_(\w+)_seed(\d+)", run.name)
    valida = json.loads((run / "ric/conferencia.json").read_text(encoding="utf-8"))["valida"]
    return {"execucao": run.name, "braco": m[1], "semente": int(m[2]), "valida": valida,
            "modelo": (n2.get("policy_loaded_sha256") or "")[:8] or None,
            "urllc_mbps": round(mean(x[0] for x in urllc), 2), "embb_mbps": round(mean(x[0] for x in embb), 2),
            "total_mbps": round(mean(x[0] for x in urllc) + mean(x[0] for x in embb), 2),
            "embb_abaixo_do_alvo_pct": round(100 * mean(x[0] < ALVO_EMBB_MBPS for x in embb), 1),
            "urllc_atraso_ms": round(mean(x[1] for x in urllc), 2), "embb_atraso_ms": round(mean(x[1] for x in embb), 2),
            "teto_medio_pct": round(mean(v for t, v in teto.items() if v is not None and t >= 1000 * INICIO_S), 1),
            "controles": len(enviados), "disputas": sum(origem.values()), "decididas_por": dict(origem),
            "motivo_rdl_n1": dict(motivos), "escolhas": dict(escolhas), "segue_a_maior_prioridade": dict(prioridade)}


def por_teto(runs):
    """Vazão média por teto aplicado, sem os 0,25 s em volta de cada controle. Acrescentada depois das execuções."""
    grupos = defaultdict(list)
    for run in runs:
        tetos = {e["t_ms"] / 1000: e["value"] for e in eventos(run) if e["event"] == "control_request"}
        linhas = defaultdict(dict)
        for r in csv.DictReader((run / "raw/rdl_kpi_por_ue.csv").open(encoding="utf-8")):
            linhas[float(r["t_end_s"])][int(r["imsi"])] = float(r["throughput_mbps"])
        for t, v in linhas.items():
            antes = [x for x in tetos if x < t - 0.15]
            if antes and not any(abs(t - x) < 0.25 for x in tetos):
                grupos[tetos[max(antes)]].append((v[1], v[2]))
    return {f"{k:g}": {"amostras_100ms": len(v), "embb_mbps": round(mean(a for a, _ in v), 1),
                       "urllc_mbps": round(mean(b for _, b in v), 1), "total_mbps": round(mean(a + b for a, b in v), 1)}
            for k, v in sorted(grupos.items())}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--linha-do-tempo", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = []
    for x in a.execucoes:
        if a.linha_do_tempo:
            print(Path(x).name)
        out.append(analisa(Path(x), a.linha_do_tempo))
    tetos = por_teto([Path(x) for x in a.execucoes])
    texto = json.dumps({"execucoes": out, "por_teto": tetos}, ensure_ascii=False, indent=1)
    if a.json:
        Path(a.json).write_text(texto + "\n", encoding="utf-8")
    print("\n".join(json.dumps(r, ensure_ascii=False) for r in [*out, tetos]))


if __name__ == "__main__":
    main()
