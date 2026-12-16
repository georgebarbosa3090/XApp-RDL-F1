#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Confere uma execução do NORI v3.00 (scripts/run_nori3.sh) e grava ``ric/conferencia.json``.

Válida: a simulação terminou, todas as janelas foram decididas na ordem, com o aviso de todas as xApps, nenhum fim de
decisão faltou, todo controle teve resposta e o E2Term leu todas as mensagens. Uma recusa da RAN (Failure) não invalida: fica contada.

    python scripts/closed_loop/conferir_nori3.py experiments/runs/<execução>
"""

import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict


def check(run: Path) -> Dict[str, Any]:
    with gzip.open(run / "ric/kpm-probe_events.jsonl.gz", "rt", encoding="utf-8") as fh:
        ev = [json.loads(x) for x in fh if x.strip()]

    def by(name: str):
        return [e for e in ev if e["event"] == name]

    manifest = json.loads((run / "execution_manifest.json").read_text(encoding="utf-8"))
    scenario = json.loads((run / "raw/cenario_resolvido.json").read_text(encoding="utf-8"))
    dec, step = by("window_decision"), int(round(scenario["janelaDecisao"] * 1000))
    t = [d["t_ms"] for d in dec]
    stdout = (run / "logs/stdout.log").read_text(encoding="utf-8", errors="replace")
    sync = re.search(r"\[RDL-SYNC\] (\d+) janela\(s\), (\d+) sem fim de decisão", stdout)
    controls, outcomes = by("control_request"), by("control_outcome")
    problems = []
    if manifest["run_status"] != "SUCCESS":
        problems.append(f"simulação {manifest['run_status']} (código {manifest['exit_code']})")
    if not t or t != list(range(t[0], t[0] + step * len(t), step)):
        problems.append("janelas decididas fora de sequência")
    if not sync:
        problems.append("simulação sem o resumo da sincronia")
    elif int(sync[2]) or int(sync[1]) != len(t):
        problems.append(f"simulação com {sync[1]} janelas ({sync[2]} sem fim de decisão) e {len(t)} decididas")
    late = [d["t_ms"] for d in dec if d["missing_marks"]]
    if late:
        problems.append(f"{len(late)} janela(s) decididas sem o aviso de todas as xApps")
    if len(controls) != len(outcomes):
        problems.append(f"{len(controls)} controles e {len(outcomes)} respostas")
    for name in ("window_error", "kpm_outside_window", "kpm_decode_error", "control_outcome_foreign"):
        if by(name):
            problems.append(f"{len(by(name))} evento(s) {name}")
    lost = run / "ric/e2term_erros.log"           # execuções de antes de 16/12/2026 não têm o arquivo
    if lost.exists() and (n := len(lost.read_text(encoding="utf-8", errors="replace").splitlines())):
        problems.append(f"{n} mensagem(ns) do E2 que o E2Term não conseguiu ler")
    starts = by("window_run_start")
    if len(starts) != 1:
        problems.append(f"{len(starts)} inícios de execução na RDL")
    ms = sorted(d["decision_ms"] for d in dec)
    return {"run_id": run.name, "valida": not problems, "problemas": problems, "janelas": len(t),
            "rdl_n2": starts[0].get("rdl_n2") if starts else None,
            "propostas": dict(Counter(p["xapp_id"] for d in dec for p in d["proposals"])),
            "janelas_com_acao": sum(bool(d["decision"].get("selected")) for d in dec),
            "controles": dict(Counter(c["parameter"] for c in controls)),
            "respostas": dict(Counter(f"{o['parameter']}:{o['outcome']}" for o in outcomes)),
            "recusas_as_xapps": len(by("action_result")), "politicas_a1": len(by("a1_policy")),
            "decisao_ms": {"mediana": ms[len(ms) // 2], "maximo": ms[-1]} if ms else None}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    out = Path(sys.argv[1])
    result = check(out)
    (out / "ric/conferencia.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["valida"] else 1)
