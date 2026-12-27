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
import struct
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Optional


MAX_E2_MESSAGE = 6000          # bytes: a maior Indication do NORI (KPM por UE em grupos de 6)


def e2term_free_bytes(pcap: Path) -> Optional[int]:
    """Menor espaço livre que o E2Term anunciou na fila SCTP (a_rwnd dos SACK). Se a fila enche, o SCTP corta a mensagem
    e o E2Term para de ler. Vem da captura porque o log do E2Term é descartado a cada 10 MB numa execução longa."""
    low = None
    with pcap.open("rb") as fh:
        header = {113: 16, 276: 20, 1: 14}[struct.unpack("<I", fh.read(24)[20:24])[0]]
        while len(rec := fh.read(16)) == 16:
            ip = fh.read(struct.unpack("<IIII", rec)[2])[header:]
            if len(ip) < 20 or ip[0] >> 4 != 4 or ip[9] != 132:
                continue
            sctp = ip[(ip[0] & 15) * 4:]
            chunk = sctp[12:]
            while struct.unpack(">H", sctp[:2])[0] == 36422 and len(chunk) >= 12:
                kind, _, size = struct.unpack(">BBH", chunk[:4])
                if size < 4:
                    break
                if kind == 3:
                    free = struct.unpack(">I", chunk[8:12])[0]
                    low = free if low is None else min(low, free)
                chunk = chunk[(size + 3) // 4 * 4:]
    return low


def without_destination(decision: Dict[str, Any]) -> int:
    """Propostas da janela sem destino registrado: nem aceitas, nem recusadas com motivo."""
    d = decision["decision"]
    known = set(d.get("selected") or []) | {r["action_id"] for r in d.get("rejections") or [] if r.get("reason")}
    return sum(p["id"] not in known for p in decision["proposals"])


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
    # resumo do patch 0007: em inglês desde 2026-12-17; as execuções anteriores têm a forma em português
    sync = re.search(r"\[RDL-SYNC\] (\d+) (?:window|janela)\(s\), (\d+) (?:without decision end|sem fim de decisão)",
                     stdout)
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
    free = e2term_free_bytes(run / "raw/e2_sctp.pcap")
    if free is None or free < MAX_E2_MESSAGE:
        problems.append(f"a fila SCTP do E2Term encheu (menor espaço livre: {free} bytes)")
    received = sum(1 for e in by("proposal") if e.get("accepted"))
    # o evento do cenário (falha de célula do S13) não chega pelo RMR
    decided = sum(sum(not p.get("scenario_event") for p in d["proposals"]) + len(d.get("refused_at_entry") or [])
                  for d in by("window_decision"))
    if received != decided:
        problems.append(f"a RDL recebeu {received} propostas e decidiu {decided}")
    starts = by("window_run_start")
    if len(starts) != 1:
        problems.append(f"{len(starts)} inícios de execução na RDL")
    n2 = (starts[0].get("rdl_n2") if starts else None) or {}
    if starts and (starts[0]["arm"] == "N12X") != bool(n2.get("explore_epsilon")):
        problems.append(f"braço {starts[0]['arm']} com sorteio ε = {n2.get('explore_epsilon')}")
    fixed = {"N12R": "regra", "N12RM": "regra_medida", "N12M": "modelo"}.get(starts[0]["arm"]) if starts else None
    if n2 and fixed and n2.get("family_a", "modelo") != fixed:
        problems.append(f"braço {starts[0]['arm']} com a família A decidida por: {n2.get('family_a')}")
    if starts and starts[0]["arm"] == "B2V" and (n := sum(map(without_destination, dec))):
        problems.append(f"{n} proposta(s) do B2V sem destino registrado")
    resolved = [r for d in dec for r in d["decision"].get("resolutions") or []]
    ms = sorted(d["decision_ms"] for d in dec)
    return {"run_id": run.name, "valida": not problems, "problemas": problems, "janelas": len(t),
            "rdl_n2": starts[0].get("rdl_n2") if starts else None,
            "conflitos": dict(Counter(f"{r['conflict_type']}:{r.get('family') or '-'}:{r.get('source') or r['strategy']}"
                                      for r in resolved)),
            "propostas": dict(Counter(p["xapp_id"] for d in dec for p in d["proposals"])),
            "janelas_com_acao": sum(bool(d["decision"].get("selected")) for d in dec),
            "controles": dict(Counter(c["parameter"] for c in controls)),
            "respostas": dict(Counter(f"{o['parameter']}:{o['outcome']}" for o in outcomes)),
            # pedidos aceitos pelo braço que o modelo de serviço não representa: não vão à RAN e não invalidam
            "nao_codificaveis": dict(Counter(f"{a['parameter']}:{a['value']:g}" for d in dec
                                             for a in d.get("not_actuated") or [] if a.get("code") == "NOT_ENCODABLE")),
            "fila_e2term_livre_min": free,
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
