#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto RDL (Fase 1). Licença: Apache-2.0 (ver LICENSE).
"""
Guarda de segurança e conferência no PCAP E2, por execução no RIC real.

Lê só o que a execução gravou:
  ric/kpm-probe_events.jsonl.gz  propostas, decisões por janela (com o motivo de cada recusa), comandos RIC Control
                                 enviados (``control_request``), marcas DECISION_END (``decision_end``) e respostas;
  ric/conferencia.json           validade da execução (conferência automática);
  raw/e2_sctp.pcap               tráfego SCTP entre o E2Term e o E2 node.

Contagens por execução:
  propostas            decididas nas janelas e recusadas na entrada (nó desconhecido, parâmetro não atuável);
  recusas por motivo   os de ``src/core/proposal_registry.py``; SAFETY é a guarda de segurança;
  comandos             RIC Control de ação, com parâmetro e valor, e quantos estão fora dos limites físicos de
                       ``src/e2/rc/control_parameter.py`` (deveria ser zero); no satélite (S9 e S15), a
                       potência é conferida pela faixa do cenário, no catálogo;
  PCAP                 RIC Control Request do RIC para o E2 node. Cada um é comparado byte a byte com os comandos e as
                       marcas registrados pela kpm-probe. Os de ação são decodificados de novo do PCAP com o codec da
                       bancada v3 (``src/e2/v3/codec.py``: E2SM-RC do ASN.1 do NORI, E2SM-CCC em JSON) e o valor é
                       conferido contra os limites, sem usar o registro; na cota de PRB, toda fatia da mensagem.
                       Um RIC Control no PCAP que não está no registro é "estranho" (não veio da RDL).

Uso (no WSL, com o Python do venv da bancada, que tem o asn1tools do extra e2v3):
  python scripts/certification/contar_guarda_e2.py --runs-dir ~/rdl/XApp-RDL-F1/experiments/runs \
      --padrao 's8rm_*' --padrao 's8tb_*' --so-validas --out reports/guarda_e2.json
Sem --padrao, lê toda execução que tenha ric/kpm-probe_events.jsonl.gz e raw/e2_sctp.pcap. Fora do clone (por
exemplo, num servidor com campanha em curso, onde o clone não deve mudar), RDL_ROOT aponta o clone da F1.
"""

from __future__ import annotations

import argparse
import fnmatch
import gzip
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

# RDL_ROOT: clone da F1 quando o script roda fora dele (ex.: copiado para um servidor com campanha em curso)
ROOT = Path(os.environ.get("RDL_ROOT") or Path(__file__).resolve().parents[2]).expanduser()
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "certification"))

import e2_pcap_dissect as dissect  # noqa: E402
from src.core.proposal_registry import SAFETY  # noqa: E402
from src.e2.rc.control_parameter import RAN_PARAMETERS  # noqa: E402

SCHEMA = "xapp-rdl/guarda-e2/v1"
MARKERS = {"DECISION_END"}


def scenario_power_limits(run: Path) -> Optional[tuple]:
    """Faixa de potência do cenário da execução (catálogo, ``tx_power_limits_dbm``), se não for a terrestre."""
    if not (run / "execution_manifest.json").exists():
        return None
    name = json.loads((run / "execution_manifest.json").read_text(encoding="utf-8")).get("conflict_scenario")
    catalog = json.loads((ROOT / "simulations/ns3/conflicts/catalog.json").read_text(encoding="utf-8"))["scenarios"]
    limits = ((catalog.get(name) or {}).get("topology") or {}).get("tx_power_limits_dbm")
    return tuple(float(v) for v in limits) if limits else None


def bounds(parameter: str, power_limits: Optional[tuple] = None) -> Optional[tuple]:
    if parameter == "TX_POWER" and power_limits:
        return power_limits
    d = RAN_PARAMETERS.get(parameter)
    return (float(d.min_value), float(d.max_value)) if d else None


def out_of_bounds(parameter: str, value: Any, power_limits: Optional[tuple] = None) -> Optional[str]:
    b = bounds(parameter, power_limits)
    if b is None:
        return f"parâmetro sem limites conhecidos: {parameter}"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return f"valor não numérico: {value!r}"
    if v != v or not (b[0] <= v <= b[1]):
        return f"{parameter}={v:g} fora de [{b[0]:g}, {b[1]:g}]"
    return None


_CODEC = None


def decode_value(pdu: bytes) -> Dict[str, Any]:
    """Parâmetro e valor lidos de novo do RIC Control no PCAP, com o codec da bancada NORI v3.00
    (``src/e2/v3/codec.py``: E2SM-RC compilado do ASN.1 do NORI; E2SM-CCC em JSON), sem usar o registro.

    PRB_QUOTA: ``value`` é o teto da eMBB (SST 1) e ``cotas`` traz todas as fatias; HANDOVER: ``value`` é a célula de
    destino (NR Cell Identity)."""
    global _CODEC
    from src.e2.v3 import codec as v3
    if _CODEC is None:
        _CODEC = v3.E2smCodec()        # ASN.1 do NORI em cache; se faltar, baixa e confere o sha256
    e2ap = v3.decode_e2ap_pdu(pdu)
    header, message = e2ap.get("control_header", b""), e2ap.get("control_message", b"")
    out: Dict[str, Any] = {"ran_function_id": e2ap.get("ran_function_id"), "requestor": e2ap.get("ric_requestor_id")}
    if e2ap.get("ran_function_id") == v3.CCC_RAN_FUNCTION_ID:
        new = json.loads(message)["controlMessageFormat"]["listOfConfigurationStructures"][0]["newValuesOfAttributes"][
            "ranConfigurationStructure"]
        if v3.CCC_TX_POWER_ATTRIBUTE in new:
            return {**out, "parameter": "TX_POWER", "value": float(new[v3.CCC_TX_POWER_ATTRIBUTE])}
        if "administrativeState" in new:
            return {**out, "parameter": "CELL_STATE", "value": 1.0 if new["administrativeState"] == "UNLOCKED" else 0.0}
        return {**out, "erro": f"E2SM-CCC sem atributo conhecido: {sorted(new)}"}
    _, h = _CODEC.rc_decode_header(header)["ric-controlHeader-formats"]
    style, action = h.get("ric-Style-Type"), h.get("ric-ControlAction-ID")
    out.update(style=style, action=action)
    if action == v3.RC_ACTION_DECISION_END:
        return {**out, "parameter": "DECISION_END"}
    if (style, action) == (v3.RC_STYLE_RADIO_RESOURCE_ALLOCATION, v3.RC_ACTION_SLICE_PRB_QUOTA):
        quotas = decode_slice_quotas_v3(message)
        embb = next((hi for sst, _lo, hi, _ded in quotas if sst == 1), None)
        return {**out, "parameter": "PRB_QUOTA", "value": embb, "cotas": quotas}
    if (style, action) == (v3.RC_STYLE_CONNECTED_MODE_MOBILITY, v3.RC_ACTION_HANDOVER):
        return {**out, "parameter": "HANDOVER", "value": _CODEC.rc_decode_handover_target(message)["nr_cell_identity"]}
    if action in (v3.RC_ACTION_A3_OFFSET, v3.RC_ACTION_SCHEDULER_WEIGHT, v3.RC_ACTION_BEAM_COLUMNS,
                  v3.RC_ACTION_BEAM_INDEX):
        _, body = _CODEC.rc.decode("E2SM-RC-ControlMessage", message)["ric-controlMessage-formats"]
        raw = body["ranP-List"][0]["ranParameter-valueType"][1]["ranParameter-value"][1]
        if action == v3.RC_ACTION_A3_OFFSET:
            return {**out, "parameter": "A3_OFFSET", "value": raw / 2.0}     # passos de 0,5 dB
        names = {v3.RC_ACTION_BEAM_COLUMNS: "BEAM_COLUMNS", v3.RC_ACTION_BEAM_INDEX: "BEAM_INDEX"}
        return {**out, "parameter": names.get(action, "SCHEDULER_WEIGHT"), "value": float(raw)}
    return {**out, "erro": f"estilo {style}, ação {action} sem leitura conhecida"}


def decode_slice_quotas_v3(message: bytes) -> List[List[Any]]:
    """Cotas da árvore do E2SM-RC v03.01 (estilo 2, ação 6) que o NORI v3.00 lê, o inverso de
    ``E2smCodec.rc_slice_quota_message_v3``: 1 lista > grupo {3 RRM Policy > 5 lista > membro {7 PLMN, 8 {9 SST}},
    11 mín., 12 máx., 13 dedicado}. Devolve [SST, mín, máx, dedicado] por fatia."""
    _, body = _CODEC.rc.decode("E2SM-RC-ControlMessage", message)["ric-controlMessage-formats"]

    def children(node: Dict[str, Any]) -> Dict[int, Any]:
        return {p["ranParameter-ID"]: p["ranParameter-valueType"] for p in node["sequence-of-ranParameters"]}

    def element(vt: Any) -> Any:
        kind, v = vt[1]["ranParameter-value"]
        return v[0] if kind == "valueOctS" else v

    out = []
    for item in body["ranP-List"]:
        kind, value = item["ranParameter-valueType"]
        if item["ranParameter-ID"] != 1 or kind != "ranP-Choice-List":
            continue
        for group in value["ranParameter-List"]["list-of-ranParameter"]:
            g = children(group)
            policy = children(g[3][1]["ranParameter-Structure"])
            ssts = [element(children(children(m)[8][1]["ranParameter-Structure"])[9])
                    for m in policy[5][1]["ranParameter-List"]["list-of-ranParameter"]]
            out.append([ssts[0] if len(ssts) == 1 else ssts, element(g[11]), element(g[12]), element(g[13])])
    return out


def quotas_out_of_bounds(dec: Dict[str, Any]) -> List[str]:
    """Toda fatia da mensagem de cota tem de ficar em [0, 100] %, com mínimo ≤ máximo."""
    bad = []
    for sst, lo, hi, ded in dec.get("cotas") or []:
        if not (0 <= lo <= hi <= 100 and 0 <= ded <= 100):
            bad.append(f"fatia SST {sst}: mín {lo}, máx {hi}, dedicado {ded}")
    return bad


def same_value(dec: Dict[str, Any], logged: Dict[str, Any]) -> bool:
    if dec.get("parameter") != logged.get("parameter"):
        return False
    if dec["parameter"] == "HANDOVER":
        return logged.get("target_cell_id") is None or int(dec["value"]) == int(logged["target_cell_id"])
    return abs(float(dec["value"]) - float(logged.get("value"))) <= 1e-6


def analyze(run: Path) -> Dict[str, Any]:
    events = [json.loads(line) for line in gzip.open(run / "ric" / "kpm-probe_events.jsonl.gz", "rt", encoding="utf-8")
              if line.strip()]
    by = defaultdict(list)
    for e in events:
        by[e.get("event")].append(e)
    conf = {}
    if (run / "ric" / "conferencia.json").exists():
        conf = json.loads((run / "ric" / "conferencia.json").read_text(encoding="utf-8"))

    power = scenario_power_limits(run)

    # ---------------------------------------------------------------- propostas e recusas
    decided = selected = 0
    reasons: Counter = Counter()
    safety_details: Counter = Counter()
    entry_refusals: Counter = Counter()
    for w in by["window_decision"]:
        decided += len(w.get("proposals") or [])
        for r in w.get("refused_at_entry") or []:
            entry_refusals[r.get("reason")] += 1
        d = w.get("decision") or {}
        selected += len(d.get("selected") or [])
        for r in d.get("rejections") or []:
            reasons[r.get("reason")] += 1
            if r.get("reason") == SAFETY:
                safety_details[str(r.get("detail"))[:120]] += 1
    rmr_refused = Counter(str(e.get("reason") or e.get("detail") or "sem motivo") for e in by["proposal"]
                          if e.get("accepted") is False)

    # ---------------------------------------------------------------- comandos registrados
    actions = by["control_request"]
    markers = by["decision_end"]
    logged_oob = [f"t={a.get('t_ms')} ms: {msg}" for a in actions
                  if (msg := out_of_bounds(a.get("parameter"), a.get("value"), power))]
    outcomes = Counter(e.get("outcome") for e in by["control_outcome"])
    logged = {}
    for kind, items in (("acao", actions), ("marca", markers)):
        for a in items:
            if a.get("pdu_hex"):
                logged.setdefault(bytes.fromhex(a["pdu_hex"]), []).append((kind, a))

    # ---------------------------------------------------------------- PCAP
    pcap = run / "raw" / "e2_sctp.pcap"
    p: Dict[str, Any] = {"existe": pcap.exists()}
    if pcap.exists():
        ex = dissect.extract_messages(pcap.read_bytes())
        reqs = [m for m in ex["messages"] if m.get("procedure_code") == 4 and m.get("pdu_type") == "initiatingMessage"
                and m.get("direction") == "RIC->E2_NODE"]
        ack = sum(1 for m in ex["messages"] if m.get("procedure_code") == 4 and m.get("pdu_type") == "successfulOutcome")
        fail = sum(1 for m in ex["messages"] if m.get("procedure_code") == 4 and m.get("pdu_type") == "unsuccessfulOutcome")
        seen: Counter = Counter()
        matched_actions = matched_markers = 0
        foreign: List[Dict[str, Any]] = []
        pcap_oob: List[str] = []
        decode_errors: List[str] = []
        disagree: List[str] = []
        decoded_params: Counter = Counter()
        for m in reqs:
            b = m["_bytes"]
            kinds = logged.get(b)
            seen[b] += 1
            kind = kinds[0][0] if kinds else None
            if kind == "marca":
                matched_markers += 1
                continue
            try:
                dec = decode_value(b)
            except Exception as exc:              # noqa: BLE001  registra e segue: a contagem não pode parar
                decode_errors.append(f"mensagem {m['index']}: {type(exc).__name__}: {exc}")
                dec = {}
            if dec.get("erro"):
                decode_errors.append(f"mensagem {m['index']}: {dec['erro']}")
            if dec.get("parameter") and dec["parameter"] != "HANDOVER" and dec.get("value") is not None \
                    and (msg := out_of_bounds(dec["parameter"], dec["value"], power)):
                pcap_oob.append(f"mensagem {m['index']}: {msg}")
            pcap_oob += [f"mensagem {m['index']}: {msg}" for msg in quotas_out_of_bounds(dec)]
            if dec.get("parameter"):
                decoded_params[dec["parameter"]] += 1
            if kind == "acao":
                matched_actions += 1
                a = kinds[0][1]
                if dec.get("parameter") and not same_value(dec, a):
                    disagree.append(f"mensagem {m['index']}: PCAP {dec['parameter']}={dec.get('value')} contra "
                                    f"registro {a.get('parameter')}={a.get('value')}")
            else:
                foreign.append({"mensagem": m["index"], "decodificado": dec})
        missing = sum(max(0, len(v) - seen[k]) for k, v in logged.items())
        p.update({"erros_de_dissecacao": len(ex["errors"]), "ric_control_request": len(reqs),
                  "de_acao_no_registro": matched_actions, "marcas_no_registro": matched_markers,
                  "estranhos": foreign, "registrados_ausentes_no_pcap": missing,
                  "fora_dos_limites_no_pcap": pcap_oob, "pcap_diverge_do_registro": disagree,
                  "erros_de_decodificacao": decode_errors, "decodificados_por_parametro": dict(decoded_params),
                  "control_ack": ack, "control_failure": fail})

    return {"execucao": run.name, "valida": conf.get("valida"),
            "propostas": {"decididas_nas_janelas": decided, "recusadas_na_entrada": dict(entry_refusals),
                          "recusadas_no_rmr": dict(rmr_refused), "selecionadas": selected},
            "recusas_por_motivo": dict(reasons), "guarda_SAFETY": reasons.get(SAFETY, 0),
            "guarda_detalhes": dict(safety_details),
            "comandos": {"acao": len(actions), "marcas_decision_end": len(markers),
                         "por_parametro": dict(Counter(a.get("parameter") for a in actions)),
                         "fora_dos_limites_no_registro": logged_oob, "respostas": dict(outcomes)},
            "pcap": p}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[1], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs-dir", default=str(ROOT / "experiments" / "runs"))
    ap.add_argument("--padrao", action="append", help="padrão do nome da execução (fnmatch); pode repetir")
    ap.add_argument("--so-validas", action="store_true", help="só execuções com ric/conferencia.json válida")
    ap.add_argument("--out", help="grava o JSON completo neste arquivo")
    args = ap.parse_args(argv)

    runs = sorted(r for r in Path(args.runs_dir).expanduser().iterdir()
                  if (r / "ric" / "kpm-probe_events.jsonl.gz").exists()
                  and (not args.padrao or any(fnmatch.fnmatch(r.name, pat) for pat in args.padrao)))
    rows = []
    for r in runs:
        row = analyze(r)
        if args.so_validas and row["valida"] is not True:
            continue
        rows.append(row)

    tot = Counter()
    for row in rows:
        p = row["pcap"]
        tot["execucoes"] += 1
        tot["propostas_decididas"] += row["propostas"]["decididas_nas_janelas"]
        tot["recusadas_na_entrada"] += sum(row["propostas"]["recusadas_na_entrada"].values())
        tot["recusadas_no_rmr"] += sum(row["propostas"]["recusadas_no_rmr"].values())
        tot["guarda_SAFETY"] += row["guarda_SAFETY"]
        for k, v in row["recusas_por_motivo"].items():
            tot[f"recusa_{k}"] += v
        tot["comandos_de_acao"] += row["comandos"]["acao"]
        tot["fora_dos_limites_no_registro"] += len(row["comandos"]["fora_dos_limites_no_registro"])
        tot["pcap_ric_control_request"] += p.get("ric_control_request", 0)
        tot["pcap_de_acao_no_registro"] += p.get("de_acao_no_registro", 0)
        tot["pcap_marcas"] += p.get("marcas_no_registro", 0)
        tot["pcap_estranhos"] += len(p.get("estranhos", []))
        tot["pcap_registrados_ausentes"] += p.get("registrados_ausentes_no_pcap", 0)
        tot["pcap_fora_dos_limites"] += len(p.get("fora_dos_limites_no_pcap", []))
        tot["pcap_diverge_do_registro"] += len(p.get("pcap_diverge_do_registro", []))
        tot["pcap_erros_de_decodificacao"] += len(p.get("erros_de_decodificacao", []))
        tot["pcap_sem_arquivo"] += 0 if p.get("existe") else 1

    print(f"{'execução':44s} {'válida':6s} {'prop':>5s} {'SAFETY':>6s} {'ações':>5s} {'PCAP':>5s} {'=reg':>5s} "
          f"{'estr':>4s} {'fora':>4s}")
    for row in rows:
        p = row["pcap"]
        print(f"{row['execucao'][:44]:44s} {str(row['valida']):6s} {row['propostas']['decididas_nas_janelas']:5d} "
              f"{row['guarda_SAFETY']:6d} {row['comandos']['acao']:5d} {p.get('ric_control_request', 0):5d} "
              f"{p.get('de_acao_no_registro', 0) + p.get('marcas_no_registro', 0):5d} {len(p.get('estranhos', [])):4d} "
              f"{len(p.get('fora_dos_limites_no_pcap', [])) + len(row['comandos']['fora_dos_limites_no_registro']):4d}")
    print("\nTotais:")
    for k, v in tot.items():
        print(f"  {k}: {v}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"schema": SCHEMA, "runs_dir": str(Path(args.runs_dir).name),
                                   "padroes": args.padrao, "totais": dict(tot), "execucoes": rows},
                                  indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nJSON em {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
