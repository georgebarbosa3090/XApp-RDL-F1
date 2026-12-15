#!/usr/bin/env python3
# Autor: George Barbosa
"""
Orquestrador da malha fechada (docs/08 §3): ns-3 (5G-LENA) ↔ xApps ↔ baseline, janela a janela.

Fluxo de uma execução:
  1. Abre um socket Unix e chama o executor certificado (scripts/certification/run_ns3_certified.sh)
     com RDL_CONTROL_SOCKET e RDL_DECISION_WINDOW; o cenário ns-3 conecta-se ao socket
     (RdlActuation, rdl-nr-common.h) e envia a topologia ("hello").
  2. A cada janela de decisão o ns-3 pausa e envia o KPM da janela. Os drivers de xApp
     (scripts/closed_loop/drivers.py) recebem o KPM e devolvem propostas.
  3. O baseline decide as propostas da janela (B0, B1, B2 ou o pipeline real da RDL-N1: B3, B3A, B3M, B3S)
     e as ações voltam ao ns-3, aplicadas no mesmo instante simulado.
  4. Cada janela (KPM, propostas, decisão, ações) é gravada em raw/closed_loop_log.jsonl da execução,
     antes de as ações voltarem ao ns-3: o arquivo está completo quando o executor calcula os hashes.

Diferença para a malha aberta: no B0, as propostas de uma janela são aplicadas no fechamento dela,
na ordem de chegada (no executor de cronograma, cada uma é aplicada no instante em que é emitida).

Uso (Ubuntu do WSL, com o venv do projeto):
  python scripts/closed_loop/orchestrator.py --scenario S8 --baseline B3 --seed 16001 --xapps replay
"""

from __future__ import annotations

import argparse
import json
import os
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts" / "certification"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import run_conflict_experiment as rce  # noqa: E402
from src.core import baselines as bl  # noqa: E402
from scripts.closed_loop import portas  # noqa: E402
from scripts.closed_loop.drivers import ReplayDriver, XAppDriver  # noqa: E402

RUNS = ROOT / "experiments" / "runs"
EEVS = {"B3": "additive", "B3A": "additive", "B3M": "mean", "B3S": "additive", "N12": "additive", "N12X": "additive",
        "N12G": "additive", **{b: "additive" for b in rce.KNOWLEDGE_ABLATION}}
# N12: RDL hierárquica, RDL-N1 e RDL-N2 juntas (decisão do autor de 2026-11-20): o pipeline do B3 com o raciocínio
# trocado pelo roteador da Fase 2 (XApp-RDL-F2, cardl/hierarchy.py): baixa complexidade na RDL-N1 (TVS/EEVS), alta
# na RDL-N2 (MAPPO com restrições; fora do escopo do modelo, reserva na RDL-N1). A Fase 1 não importa a Fase 2:
# o caminho vem de RDL_F2_ROOT (padrão: repositório irmão XApp-RDL-F2).
HIERARCHICAL = {"N12", "N12X", "N12G"}
# N12G: ablação do grafo de conhecimento (2026-12-14). Igual ao N12, mas o roteador não usa o critério do grafo
# (conflito recorrente no mesmo alvo dentro de RDL_KG_LOOKBACK_S): só C(c, s) >= RDL_COMPLEXITY_THRESHOLD leva à
# RDL-N2. O grafo continua registrando conflitos e decisões; só deixa de pesar no roteamento.
KG_ABLATION = {"N12G"}
KG_DISABLED_THRESHOLD = 10 ** 9


def registrar_hash(run_dir: Path, arquivo: Path) -> None:
    """Acrescenta ao ``hashes.sha256`` da execução o sha256 de um arquivo gravado depois que o executor do ns-3 o
    fechou (o log das xApps originais, copiado no fim). Sem isso o arquivo fica fora dos hashes e a auditoria de
    proveniência (scripts/validate_provenance.py) reprova a execução."""
    import hashlib
    hashes = run_dir / "hashes.sha256"
    if not hashes.exists():
        return
    rel = arquivo.relative_to(run_dir).as_posix()
    linhas = [l for l in hashes.read_text(encoding="utf-8").splitlines() if not l.endswith(f"  {rel}")]
    linhas.append(f"{hashlib.sha256(arquivo.read_bytes()).hexdigest()}  {rel}")
    hashes.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def sdl_namespace_for(run_id: str) -> str:
    """Namespace do SDL de uma execução em malha fechada: ``cl-<run_id>`` (um por execução, pré-registro 11)."""
    return f"cl-{run_id}"
# N12X: rodada de exploração (docs/08 §10.23; docs/07 §8 da Fase 2). Igual ao N12, mas a RDL-N2 sorteia, nas famílias
# B, C, D, E e M, uma ação admissível com probabilidade EXPLORE_EPSILON (senão, a da RDL-N1) e registra a
# probabilidade. Só coleta dados de treino; nunca entra em comparação de braços.
EXPLORE_EPSILON = 0.5
F2_ROOT = Path(os.environ.get("RDL_F2_ROOT", str(ROOT.parent / "XApp-RDL-F2")))


def _git(repo: Path, *args: str) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=20,
                              check=True).stdout.strip()
    except Exception:
        return None


def f2_published() -> bool | None:
    """O commit da Fase 2 em uso está num ramo remoto (publicado)? ``None`` se o git não respondeu.

    As 34 execuções N12X de 2026-11-30 gravaram um commit da Fase 2 (``ab1eaedf``) que não existe em nenhum
    repositório: o código da coleta não pode ser auditado. Por isso o N12X exige commit publicado e árvore limpa."""
    out = _git(F2_ROOT, "branch", "-r", "--contains", "HEAD")
    return None if out is None else bool(out.strip())


def f2_collection_problem() -> str | None:
    """Motivo para recusar uma coleta N12X (árvore da Fase 2 com alterações ou commit não publicado), ou ``None``."""
    status = _git(F2_ROOT, "status", "--porcelain")
    if status is None:
        return "não foi possível ler o git da Fase 2"
    if status:
        return "a árvore da Fase 2 tem alterações não commitadas"
    if not f2_published():
        return "o commit da Fase 2 não está em nenhum ramo remoto (faça o push antes da coleta)"
    return None


def hierarchical_factory():
    """Fábrica do raciocínio N1 + N2 da Fase 2 e a proveniência dela (commit, checkpoint, limiares)."""
    if str(F2_ROOT) not in sys.path:
        sys.path.insert(0, str(F2_ROOT))
    os.environ.setdefault("CARDL_SELECTION", str(F2_ROOT / "experiments" / "training" / "selection.json"))
    from cardl.hierarchy import attach_hierarchical
    from cardl.engine import selected_checkpoint

    checkpoint, sha256 = selected_checkpoint()
    status = _git(F2_ROOT, "status", "--porcelain")
    info = {"f2_root_name": F2_ROOT.name, "f2_git_sha": _git(F2_ROOT, "rev-parse", "HEAD"),
            "f2_git_dirty": None if status is None else bool(status),
            "f2_dirty_paths": None if status is None else status.splitlines()[:50],
            "f2_git_published": f2_published(),
            "checkpoint": Path(checkpoint).relative_to(F2_ROOT).as_posix() if checkpoint else None,
            "checkpoint_sha256": sha256,
            "complexity_threshold": float(os.getenv("RDL_COMPLEXITY_THRESHOLD", "1.8")),
            "kg_recent_threshold": int(os.getenv("RDL_KG_RECENT_THRESHOLD", "1")),
            "kg_lookback_s": float(os.getenv("RDL_KG_LOOKBACK_S", "5")),
            "min_confidence": float(os.getenv("CARDL_MIN_CONFIDENCE", "0.5")),
            "time_budget_ms": float(os.getenv("CARDL_TIME_BUDGET_MS", "20"))}
    return attach_hierarchical, info
# B3S: ablação do slew-rate (docs/08, item 6a): o B3 com o Refinement limitando o passo em relação ao último
# valor aplicado (3 dB de potência, 30 pontos de PRB). Desligado no B3 porque muda a semântica pré-registrada.
SLEW_RATE = {"B3S"}


# --------------------------------------------------------------------------- baselines por janela
class WindowBaseline:
    """Decide as propostas de uma janela. B0/B1/B2 como no executor; B3* pelo pipeline real."""

    def __init__(self, baseline: str):
        self.baseline = baseline
        self.stream = None
        self.n2_info = None
        self._previous_eevs = os.environ.get("RDL_EEVS_AGGREGATION")
        self._previous_kg = os.environ.get("RDL_KG_RECENT_THRESHOLD")
        if baseline in KG_ABLATION:            # lido pelo roteador da Fase 2 ao montar o raciocínio (abaixo)
            os.environ["RDL_KG_RECENT_THRESHOLD"] = str(KG_DISABLED_THRESHOLD)
        if baseline in EEVS:
            os.environ["RDL_EEVS_AGGREGATION"] = EEVS[baseline]
            factory = None
            if baseline in HIERARCHICAL:
                factory, self.n2_info = hierarchical_factory()
            self.stream = rce.HrdlStream(reasoning_factory=factory,
                                         knowledge_ablation=rce.KNOWLEDGE_ABLATION.get(baseline, ()))
            if self.n2_info is not None:
                reasoning = self.stream.app.reasoning
                self.n2_info["policy_loaded_sha256"] = getattr(reasoning, "policy_sha256", None)
                # políticas das famílias B, D, E e M da RDL-N2 (docs/07 §8 da Fase 2): seleção e sha256 carregados
                self.n2_info["families"] = getattr(reasoning, "families_info", None) or None
                # N12X: ε da exploração (0 nos demais braços); a probabilidade de cada ação vai no traço da resolução
                self.n2_info["explore_epsilon"] = float(getattr(reasoning, "explore_epsilon", 0.0) or 0.0)
            if baseline in SLEW_RATE:
                self.stream.app.refinement.config["enforce_slew_rate"] = True

    def observe_kpm(self, kpm: Dict[str, Any], offered: Dict[str, float] | None) -> None:
        """KPM da janela ao raciocínio que o aceita (RDL-N2: observação das políticas das famílias; docs/08 §10.23).
        O B3 (RDL-N1) não tem ``observe_kpm`` e não muda."""
        reasoning = getattr(getattr(self.stream, "app", None), "reasoning", None) if self.stream is not None else None
        fn = getattr(reasoning, "observe_kpm", None)
        if callable(fn):
            fn(kpm, offered)

    def decide(self, group: List[Dict[str, Any]], t_close: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        if not group:
            return [], {"t_close": round(t_close, 6), "proposal_ids": [], "selected": [], "rule": "empty"}
        if self.stream is not None:
            ids, entry = self.stream.decide(group, t_close)
            by_id = {e["id"]: e for e in group}
            return [by_id[i] for i in ids if i in by_id], entry
        winners = bl.select(group, self.baseline, rce._target, rce._arrival, lambda e: e["priority"])
        rule = bl.B0_AT_WINDOW_CLOSE if self.baseline == "B0" else bl.RULES[self.baseline]
        return winners, {"t_close": round(t_close, 6), "proposal_ids": [e["id"] for e in group],
                         "selected": [w["id"] for w in winners], "rule": rule}

    def close(self) -> None:
        if self.stream is not None:
            self.stream.close()
        for name, previous in (("RDL_EEVS_AGGREGATION", self._previous_eevs),
                               ("RDL_KG_RECENT_THRESHOLD", self._previous_kg)):
            if previous is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = previous


# --------------------------------------------------------------------------- socket com o ns-3
class Ns3Link:
    def __init__(self, conn: socket.socket):
        self.conn = conn
        self.buf = b""

    def read(self) -> Dict[str, Any] | None:
        while b"\n" not in self.buf:
            chunk = self.conn.recv(1 << 16)
            if not chunk:
                return None
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return json.loads(line.decode("utf-8"))

    def send_actions(self, actions: List[Dict[str, Any]]) -> None:
        lines = [f"ACT {a['gnb']} {a['parameter']} {a['value']:g} {a['ue']} {a['xapp_id']} {a['id']}"
                 for a in actions]
        self.conn.sendall(("\n".join(lines + ["END"]) + "\n").encode("utf-8"))


SHIM_BUILD = os.environ.get("RDL_SHIM_BUILD", os.path.expanduser("~/xapps-originais/shim-build"))


def parse_xapp_args(items: List[str]) -> Dict[str, Dict[str, Any]]:
    """``--arg-xapp PAPEL.CHAVE=VALOR`` (execução pareada do QP: ``traffic_steering.qp_mode=original``): sobrepõe
    argumentos do driver do closed_loop.json nesta execução. O valor é lido como JSON e, se não for, como texto."""
    out: Dict[str, Dict[str, Any]] = {}
    for it in items:
        key, sep, val = it.partition("=")
        role, dot, name = key.partition(".")
        if not sep or not dot or not role or not name:
            raise SystemExit(f"--arg-xapp {it!r}: use PAPEL.CHAVE=VALOR")
        try:
            v: Any = json.loads(val)
        except ValueError:
            v = val
        out.setdefault(role, {})[name] = v
    return out


def build_drivers(kind: str, spec: Dict[str, Any], window: float, run_id: str,
                  derivado: tuple = (), xapp_args: Optional[Dict[str, Dict[str, Any]]] = None) -> List[XAppDriver]:
    if kind == "replay":
        return [ReplayDriver(rce.expand_proposals(spec), window)]
    if kind == "es-orange":
        # Gate E2: só o ES Orange original no laço (as demais xApps do cenário ficam de fora)
        from scripts.closed_loop.flexric_driver import FlexricXAppDriver
        work = os.path.join(tempfile.gettempdir(), f"rdl_xapp_es_{run_id}")
        return [FlexricXAppDriver("es-orange", "energy_saving", os.path.join(SHIM_BUILD, "xapp_es_with_cell_util_rdl"),
                                  "es", priority=60, workdir=work)]
    if kind == "completo":
        return build_full_drivers(spec, run_id, derivado, xapp_args)
    raise SystemExit(f"--xapps {kind}: desconhecido (replay | es-orange | completo)")


CLOSED_LOOP_CFG = ROOT / "simulations" / "ns3" / "conflicts" / "closed_loop.json"


class RAppStep:
    """
    rApp RO na malha fechada (Non-RT, A1): a cada ``period_s`` simulados planeja as três
    políticas (``rapps/ro.plan``) com a intenção do cenário, o relatório da RDL e o KPI da fatia
    eMBB (SST 1), e as entrega como chegariam pelo A1:
      - 20001 (RDL): ao gerenciador A1 da xApp RDL (B3*), que reaplica pesos e regras;
      - 21000 / 21001: às xApps RANSlicer-GreenRAN e EnergySaver-GreenRAN (mensagem 20010).
    O KPI é a média desde o passo anterior, sem a subida do tráfego (``min_observation_s``): sem medida, não há SLA a
    julgar. A vazão-alvo é ``sla_offer_fraction`` × a taxa oferecida pelos UEs da fatia (HELLO do ns-3), porque a do
    GreenRAN (6 câmeras × 5 Mb/s) não vale nos cenários sem câmeras. A intenção do cenário, se houver, tem precedência.
    Sem RDL no laço (B0), não há relatório.
    """

    INSTANCES = {"20001": "greenran-rdl", "21000": "greenran-ranslicer", "21001": "greenran-energysaver"}

    GOVERNANCE_INSTANCE = "rdl-governance"
    MODEL_INSTANCE = "rdl-n2-model"

    def __init__(self, drivers: List[XAppDriver], baseline: "WindowBaseline", intent: Dict[str, Any], hour: int,
                 ue_sst: Dict[int, int], period_s: float = 10.0, governance: bool = True,
                 sla_offer_fraction: float = 0.9, min_observation_s: float = 1.0):
        import importlib.util
        spec = importlib.util.spec_from_file_location("ro",
                                                      ROOT / "rapps" / "ro.py")
        self.rapp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.rapp)
        # Governança no Non-RT RIC (desde 2026-11-20, pedido do autor): o rApp de governança da Fase 1
        # (rapps/governance_rapp.py, nível 4) lê o relatório da RDL a cada período e publica a A1 20000
        # (quarentena e teto de prioridade por xApp); com a RDL-N2, a A1 20002 liga o MARL. Só com RDL no laço.
        self.governance_enabled = bool(governance) and getattr(baseline, "stream", None) is not None
        self.gov = None
        self._gov_prev: Dict[str, Any] | None = None
        self._gov_published: Dict[str, Any] | None = None
        self._model_policy_sent = False
        if self.governance_enabled:
            gspec = importlib.util.spec_from_file_location("governance_rapp", ROOT / "rapps" / "governance_rapp.py")
            self.gov = importlib.util.module_from_spec(gspec)
            gspec.loader.exec_module(self.gov)
        self.apps = {getattr(d, "app", None).XAPP_ID: d.app for d in drivers if getattr(d, "app", None) is not None}
        self.baseline, self.intent, self.hour, self.ue_sst, self.period_s = baseline, intent, hour, ue_sst, period_s
        self.next_t = 0.0
        self.sla_offer_fraction, self.min_observation_s = float(sla_offer_fraction), float(min_observation_s)
        self.offered: Dict[int, float] = {}
        self._reset_kpi()

    def on_hello(self, hello: Dict[str, Any]) -> None:
        self.offered = {int(u): float(v) for u, v in (hello.get("ue_offered_mbps") or {}).items()}

    def _reset_kpi(self) -> None:
        self._thp: List[float] = []
        self._delay_sum = self._delay_n = 0.0
        self._embb_ues: set = set()

    def _observe(self, kpm: Dict[str, Any]) -> None:
        """Acumula a vazão e o atraso (ponderado pelos pacotes) da fatia eMBB. UE sem conexão conta na oferta."""
        from src.greenran.common import ue_slice
        ues = [u for u in kpm.get("ues", []) if ue_slice(u, self.ue_sst) == 1]
        medidos = [u for u in ues if u.get("connected") and u.get("thp_mbps") is not None]
        self._embb_ues.update(int(u["ue"]) for u in ues)
        if not ues or (not medidos and any(u.get("connected") for u in ues)):
            return                                       # sem UE na fatia ou sem medida nesta janela
        self._thp.append(sum(float(u["thp_mbps"]) for u in medidos))
        for u in medidos:
            if isinstance(u.get("delay_ms"), (int, float)):
                n = float(u.get("rx_packets") or 0)
                self._delay_sum += float(u["delay_ms"]) * n
                self._delay_n += n

    def _kpi(self) -> Dict[str, Any]:
        return {"embb_thp_mbps": sum(self._thp) / len(self._thp) if self._thp else None,
                "embb_delay_ms": self._delay_sum / self._delay_n if self._delay_n else None,
                "embb_offered_mbps": sum(self.offered.get(u, 0.0) for u in self._embb_ues) or None}

    def _intent(self, offered: Optional[float]) -> Dict[str, Any]:
        if offered and not {"embb_target_mbps", "cameras", "camera_mbps"} & set(self.intent):
            return {**self.intent, "embb_target_mbps": self.sla_offer_fraction * offered}
        return dict(self.intent)

    def step(self, kpm: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        t = float(kpm["t"])
        if t > self.min_observation_s + 1e-9:
            self._observe(kpm)
        if t + 1e-9 < self.next_t:
            return None
        self.next_t = t + self.period_s
        kpi = self._kpi()
        self._reset_kpi()
        delivered = []
        stream = getattr(self.baseline, "stream", None)
        report = stream.app._governance_view() if stream is not None else None
        intent = self._intent(kpi["embb_offered_mbps"])
        out = self.rapp.plan(intent, self.hour, report=report, kpi=kpi)
        for type_id, body in out["policies"].items():
            if type_id == "20001":
                if stream is not None:
                    stream.app.a1_policies.put_policy("20001", self.INSTANCES[type_id], body)
                    delivered.append("20001->RDL")
                continue
            target = {"21000": "ranslicer_greenran", "21001": "energysaver_greenran"}[type_id]
            app = self.apps.get(target)
            if app is not None:
                app.handle_a1(json.dumps({"operation": "CREATE", "policy_type_id": int(type_id),
                                          "policy_instance_id": self.INSTANCES[type_id], "payload": body}).encode())
                delivered.append(f"{type_id}->{target}")
        event = {"t": t, "kpi": kpi, "intent": intent, "sla_at_risk": out["sla_at_risk"], "policies": out["policies"], "reasons": out["reasons"], "delivered": delivered}
        if self.governance_enabled and stream is not None:
            event["governanca"] = self._governance(stream.app, delivered)
        return event

    def _governance(self, app: Any, delivered: List[str]) -> Dict[str, Any]:
        """rApp de governança (A1 20000) e, com a RDL-N2, a política do modelo (A1 20002)."""
        out: Dict[str, Any] = {}
        reasoning = getattr(app, "reasoning", None)
        if not self._model_policy_sent and hasattr(reasoning, "apply_model_policy"):
            body = {"marl_enabled": True,
                    "min_confidence": float(os.getenv("CARDL_MIN_CONFIDENCE", "0.5"))}
            ok = app.a1_policies.put_policy("20002", self.MODEL_INSTANCE, body)[0]
            self._model_policy_sent = True
            out["20002"] = {"body": body, "accepted": bool(ok)}
            if ok:
                delivered.append("20002->RDL")
        decision = self.gov.decide(app._governance_view(), previous=self._gov_prev)
        self._gov_prev = decision
        data = decision["policy_data"]
        empty = not data["xapp_modes"] and not data["xapp_priority_caps"]
        # Publica só quando há o que aplicar (ou para desfazer o que já foi publicado)
        if data != self._gov_published and not (empty and self._gov_published is None):
            ok = app.a1_policies.put_policy("20000", self.GOVERNANCE_INSTANCE, data)[0]
            if ok:
                self._gov_published = data
                delivered.append("20000->RDL")
            out["20000"] = {"body": data, "accepted": bool(ok)}
        out["reasons"] = decision["reasons"]
        out["recommendations"] = decision["recommendations"]
        return out


def ue_sst_map(spec: Dict[str, Any], sc_cfg: Dict[str, Any], max_ues: int = 1024) -> Dict[int, int]:
    """Índice do UE -> SST, só para registros sem o campo ``sst`` no KPM (antes de 2026-11-21): o ns-3 agora
    reporta a fatia de cada UE, e ``src.greenran.common.ue_slice`` prefere o valor do KPM.

    - ``ue_sst_groups``: SST de cada grupo de --ueGroups, na ordem (scenario_rdl_multicell: G*, S9–S15);
    - ``ue_sst_cycle``: SST repetido em ciclo pelo índice do UE (S2: i mod 3 -> URLLC, eMBB, mMTC no programa);
    - ``ue_sst_counts``: pares [quantidade, SST] na ordem dos UEs (S3: UEs 0–9 URLLC).
    UE sem SST definido fica na fatia 1 (eMBB).
    """
    out: Dict[int, int] = {}
    if sc_cfg.get("ue_sst_cycle"):
        cyc = [int(x) for x in sc_cfg["ue_sst_cycle"]]
        return {u: cyc[u % len(cyc)] for u in range(max_ues)}
    if sc_cfg.get("ue_sst_counts"):
        u = 0
        for n, sst in sc_cfg["ue_sst_counts"]:
            for _ in range(int(n)):
                out[u] = int(sst)
                u += 1
        return out
    groups_sst = sc_cfg.get("ue_sst_groups", [])
    arg = next((a for a in spec.get("args", []) if a.startswith("--ueGroups=")), "")
    sizes = [int(g.split(",")[0]) for g in arg.split("=", 1)[1].split(";")] if arg else []
    u = 0
    for k, n in enumerate(sizes):
        for _ in range(n):
            out[u] = int(groups_sst[k]) if k < len(groups_sst) else 1
            u += 1
    return out


def ue_offered_mbps(spec: Dict[str, Any], default_packet_bytes: int = 1024) -> Dict[int, float]:
    """Índice do UE -> taxa oferecida pela aplicação (Mb/s): --packetSize × 8 ÷ intervalMs do grupo em --ueGroups.

    1024 B é o padrão de --packetSize no scenario_rdl_multicell.cc; os UEs seguem a ordem dos grupos.
    """
    args = spec.get("args", [])
    groups = next((a.split("=", 1)[1] for a in args if a.startswith("--ueGroups=")), "")
    size = next((int(a.split("=", 1)[1]) for a in args if a.startswith("--packetSize=")), default_packet_bytes)
    out, u = {}, 0
    for g in filter(None, groups.split(";")):
        f = g.split(",")
        for _ in range(int(f[0])):
            out[u] = size * 8 / (float(f[5]) * 1000.0)       # bytes/ms -> Mb/s
            u += 1
    return out


def build_full_drivers(spec: Dict[str, Any], run_id: str = "", derivado: tuple = (),
                       xapp_args: Optional[Dict[str, Dict[str, Any]]] = None) -> List[XAppDriver]:
    """Todas as xApps do cenário em malha fechada, pelo papel no catálogo e pelo closed_loop.json.

    ``derivado``: papéis que rodam com a derivada em Python no lugar do original (controle pareado, docs/08 §7).
    """
    import importlib
    from scripts.closed_loop.drivers import PythonXAppDriver
    from src.greenran.common import load_neighbors

    cfg = json.loads(CLOSED_LOOP_CFG.read_text(encoding="utf-8"))
    sc_cfg = {**cfg.get("defaults", {}), **cfg["scenarios"].get(spec.get("_id", ""), {})}
    ue_sst = ue_sst_map(spec, sc_cfg)
    hour = int(sc_cfg.get("hour", 2))
    # papéis do catálogo mais os da malha fechada (extra_roles do closed_loop.json; xApps sem papel no catálogo)
    roles = sorted({p["xapp_id"] for p in spec["proposals"]} | set(sc_cfg.get("extra_roles", [])))
    drivers: List[XAppDriver] = []
    made = set()
    for role in roles:
        rc = cfg["roles"].get(role)
        if rc is None:
            raise SystemExit(f"papel {role} sem xApp no closed_loop.json")
        if rc.get("same_as"):
            role, rc = rc["same_as"], cfg["roles"][rc["same_as"]]
        if role in made:
            continue
        made.add(role)
        if role in derivado:
            if "derivado" not in rc:
                raise SystemExit(f"--derivado {role}: o papel não tem derivada no closed_loop.json")
            rc = rc["derivado"]
        if rc.get("driver"):                      # original em processo próprio (docs/08 §4.3)
            cls = getattr(importlib.import_module(rc["driver"]), rc["class"])
            work = os.path.join(tempfile.gettempdir(), f"rdl_xapp_{role}_{run_id or os.getpid()}")
            kw = dict(rc.get("args", {}))
            kw.update((xapp_args or {}).get(role, {}))
            if kw.get("anomaly_mode") == "oferta":
                kw["ue_offered_mbps"] = ue_offered_mbps(spec)
            drivers.append(cls(workdir=work, **kw))
            continue
        if rc.get("replay_catalog"):
            events = [e for e in rce.expand_proposals(spec) if e["xapp_id"] == role]
            drv = ReplayDriver(events, float(rce.load_catalog().get("decision_window_s", 0.2)))
            drv.name = f"replay:{role}"
            drivers.append(drv)
            continue
        cls = getattr(importlib.import_module(rc["module"]), rc["class"])
        from scripts.closed_loop.drivers import _NullTransport
        kwargs: Dict[str, Any] = {"transport": _NullTransport()}
        if rc["class"] in ("EnergySaver", "LoadBalancer"):
            kwargs["neighbors"] = load_neighbors()
        if rc["class"] == "EnergySaver":
            kwargs["hour_of"] = lambda t, h=hour: h
        app = cls(**kwargs)
        drivers.append(PythonXAppDriver(f"{rc['xapp_impl']}:{app.XAPP_ID}", app, ue_sst, rc["xapp_impl"]))
    return drivers


# Deslocamento da degradação controlada por canal, calibrado em 2026-11-25 (docs/08 §10.24): com ele, a satisfação
# mediana dos UEs marcados cai para 0,63 (S5, UMa, 400 m) e 0,90 (S11, RMa, 1.500 m), contra 0,97 e 1,00 fora da
# degradação; com 250 m no RMa, só o RSRP caía (10 dB) e o rótulo sairia falso. RDL_AQ_DIST_M substitui (calibração).
DEGRADE_DIST_M = {"UMa": 400.0, "RMa": 1500.0}


def warmup_args(ns3_args: List[str]) -> List[str]:
    """Aquecimento do AD e do QP (docs/08 §10.24): subida de 512 B a cada 20 ms por UE e 6 degradações controladas de
    3 s (UE deslocado para longe do gNB mais próximo, ``DEGRADE_DIST_M`` pelo canal), começando entre 2 s e simTime − 4 s. As degradações só
    entram com canal 3GPP terrestre (--channel=UMa, RMa...): no canal padrão do 5G-LENA (S0, S3, S6, S7) o RSRP quase
    não depende da distância (2 valores distintos numa execução do S0), e nos NTN (S9, S15) o gNB está a 600 km; o
    rótulo sairia falso. Nesses, só a subida."""
    sim = 30.0
    for a in ns3_args:
        if a.startswith("--simTime="):
            sim = float(a.split("=", 1)[1])
    # subida fora dos cenários com SRS desligado (S4, S5): lá o 5G-LENA aborta com "gNB transmission overlaps in time
    # with UE transmission" (S5, 7,26 s, com ou sem degradação; docs/08 §10.24)
    out = [] if "--disableSrs=true" in ns3_args else ["--RdlUlIntervalMs=20", "--RdlUlPacketSize=512"]
    channel = [a.split("=", 1)[1] for a in ns3_args if a.startswith("--channel=")]
    if channel and not channel[-1].startswith("NTN"):
        out += ["--RdlDegradeEvents=6", f"--RdlDegradeSpanS={max(3.0, sim - 4.0):g}", "--RdlDegradeDurS=3",
                f"--RdlDegradeDistM={float(os.environ.get('RDL_AQ_DIST_M', DEGRADE_DIST_M.get(channel[-1], 400))):g}"]
    return out


def run(args) -> int:
    catalog = rce.load_catalog()
    spec = dict(catalog["scenarios"][args.scenario], _id=args.scenario)
    # Malha fechada (docs/08 §10.8): o closed_loop.json pode dar ao cenário argumentos ns-3 próprios (canal 3GPP,
    # tráfego que exercite as xApps) e a vizinhança das células; o catálogo e a malha aberta não mudam.
    cl_args: List[str] = []
    if args.xapps == "completo":
        sc_cl = json.loads(CLOSED_LOOP_CFG.read_text(encoding="utf-8"))["scenarios"].get(args.scenario, {})
        cl_args = list(sc_cl.get("ns3_args", []))
        # A fatia de cada grupo de UEs vai ao ns-3, que a reporta no KPM por UE (campo "sst"; 2026-11-21)
        if sc_cl.get("ue_sst_groups") and spec.get("ns3") == "scenario_rdl_multicell":
            cl_args.append("--ueGroupSst=" + ",".join(str(int(s)) for s in sc_cl["ue_sst_groups"]))
        if sc_cl.get("topology") and not spec.get("topology"):
            spec["topology"] = sc_cl["topology"]
    if getattr(args, "aquecimento", False):
        cl_args += warmup_args([*spec.get("args", []), *cl_args])
    window = float(catalog.get("decision_window_s", 0.2))
    run_id = args.run_id or f"cl_{args.scenario}_{args.baseline}_{args.xapps}_seed{args.seed}"
    run_dir = RUNS / run_id

    topo_file = None
    if spec.get("topology"):
        fd, topo_file = tempfile.mkstemp(suffix=".json", prefix="rdl_topology_")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(spec["topology"], fh)
        os.environ["RDL_TOPOLOGY_FILE"] = topo_file

    # SDL do RIC (pré-registro 11): cada execução grava num namespace próprio, limpo na partida, para que o
    # estado de uma execução (grafo, travas, decisões) não vaze para outra nem entre filas paralelas
    sdl_namespace = sdl_namespace_for(run_id)
    os.environ["RDL_SDL_NAMESPACE"] = sdl_namespace
    from src.infrastructure.sdl_repository import SdlRepository
    sdl = SdlRepository(namespace=sdl_namespace)
    sdl.clear()
    sdl.close()

    sock_path = os.path.join(tempfile.gettempdir(), f"rdl_ctl_{os.getpid()}.sock")
    if os.path.exists(sock_path):
        os.remove(sock_path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(sock_path)
    server.listen(1)

    env = dict(os.environ, RDL_CONTROL_SOCKET=sock_path, RDL_DECISION_WINDOW=f"{window}")
    cmd = ["bash", str(rce.RUNNER), "--scenario", spec["ns3"], "--seed", str(args.seed),
           "--baseline", args.baseline, "--run-id", run_id]
    if args.baseline in EEVS:
        cmd += ["--extra-source", "HRDL_RUNTIME"]
    if args.no_build:
        cmd += ["--no-build"]
    cmd += ["--", *spec.get("args", []), *cl_args, *args.sim_arg]
    if args.baseline == "N12X":
        problema = f2_collection_problem()
        if problema:
            sys.exit(f"N12X recusado: {problema}. A coleta precisa de código auditável (commit publicado).")
    print("$ " + " ".join(cmd), flush=True)
    proc = subprocess.Popen(cmd, env=env)

    if args.baseline == "N12X":
        os.environ["CARDL_EXPLORE"] = str(EXPLORE_EPSILON)
        os.environ["CARDL_EXPLORE_SEED"] = str(args.seed)
    baseline = WindowBaseline(args.baseline)
    xapp_args = parse_xapp_args(args.arg_xapp)
    drivers = build_drivers(args.xapps, spec, window, run_id, tuple(args.derivado), xapp_args)
    rapp = None
    if args.xapps == "completo":
        cfg = json.loads(CLOSED_LOOP_CFG.read_text(encoding="utf-8"))
        sc_cfg = {**cfg.get("defaults", {}), **cfg["scenarios"].get(args.scenario, {})}
        rapp = RAppStep(drivers, baseline, sc_cfg.get("intent", {}), int(sc_cfg.get("hour", 2)),
                        ue_sst_map(spec, sc_cfg), governance=not args.sem_governanca,
                        sla_offer_fraction=sc_cfg.get("sla_offer_fraction", 0.9))
    log_fh = chain_fh = chain = None
    use_chain = args.cadeia_e2 == "on" or (args.cadeia_e2 == "auto" and args.xapps == "completo")
    n_windows = n_props = n_actions = 0
    t = 0.0
    try:
        conn = None
        while conn is None:
            if proc.poll() is not None:
                print(f"[RDL-CTL] o executor terminou ({proc.returncode}) antes de conectar", flush=True)
                return proc.returncode or 1
            ready, _, _ = select.select([server], [], [], 1.0)
            if ready:
                conn, _ = server.accept()
        link = Ns3Link(conn)
        hello = link.read()
        if not hello or hello.get("type") != "hello":
            raise RuntimeError(f"esperava hello do ns-3, recebi {hello!r}")
        for d in drivers:
            # o cenário vai junto ao HELLO para o AD/QP qualificarem as células (c1/S13; docs/08 §10.24)
            d.on_hello(dict(hello, scenario=args.scenario))
        if rapp is not None:
            rapp.on_hello(hello)
        # fila dupla: nenhuma porta desta execução pode ter outro processo escutando (docs/07, achado 87)
        portas_execucao = portas.conferir_execucao()
        run_dir.joinpath("raw").mkdir(parents=True, exist_ok=True)
        log_fh = open(run_dir / "raw" / "closed_loop_log.jsonl", "w", encoding="utf-8")
        log_fh.write(json.dumps({"type": "header", "scenario": args.scenario, "baseline": args.baseline,
                                 "xapps": args.xapps, "drivers": [d.name for d in drivers], "seed": args.seed,
                                 "window_s": window, "hello": hello, "rdl_n2": baseline.n2_info,
                                 "knowledge_ablation": list(rce.KNOWLEDGE_ABLATION.get(args.baseline, ())),
                                 "sdl_namespace": sdl_namespace, "portas_tcp": portas_execucao,
                                 "driver_provenance": {d.name: d.provenance for d in drivers
                                                       if getattr(d, "provenance", None)},
                                 "xapp_args_override": xapp_args or None,
                                 "governanca": rapp.governance_enabled if rapp is not None else None},
                                ensure_ascii=False) + "\n")
        if use_chain:                             # ciclo NORI S8 (docs/08 §10.1): setup e subscrições
            from scripts.closed_loop.e2_chain import E2Chain
            chain_fh = open(run_dir / "raw" / "e2_chain.jsonl", "w", encoding="utf-8")
            chain = E2Chain(chain_fh, window)
            chain.setup(hello)
            chain.subscribe([d.name for d in drivers])
        while True:
            msg = link.read()
            if msg is None or msg.get("type") == "end":
                break
            t = float(msg["t"])
            if chain is not None:                 # KPM_t0 aos assinantes; ACK/Failure dos controles anteriores
                chain.indication(msg)
            a1_event = rapp.step(msg) if rapp is not None else None
            proposals: List[Dict[str, Any]] = []
            notes: List[Dict[str, Any]] = []
            for d in drivers:
                proposals += d.on_kpm(msg)
                dlog = getattr(d, "log", None)
                if dlog:
                    notes += [dict(n, driver=d.name) for n in dlog]
                    dlog.clear()
            proposals.sort(key=lambda e: (e["t"], e["id"]))
            baseline.observe_kpm(msg, hello.get("ue_offered_mbps"))
            actions, entry = baseline.decide(proposals, t)
            if chain is not None:                 # decisão gravada e uma RIC Control Request por ação
                actions = chain.dispatch(t, actions, entry)
            chosen = {a["id"] for a in actions}
            for d in drivers:
                d.on_decision(chosen)
            log_fh.write(json.dumps({"type": "window", "t": t, "kpm": msg, "a1": a1_event, "proposals": proposals,
                                     "xapp_controls": notes, "decision": entry, "actions": actions},
                                    ensure_ascii=False) + "\n")
            log_fh.flush()
            link.send_actions(actions)
            n_windows += 1
            if n_windows % max(1, round(5.0 / window)) == 0:
                portas.conferir_execucao()
            n_props += len(proposals)
            n_actions += len(actions)
        if chain is not None:
            summary = chain.close(t)
            chain_fh.close()
            chain_fh = None
            print("[RDL-E2] cadeia: " + " ".join(f"{k}={v}" for k, v in summary.items()), flush=True)
        log_fh.close()
        log_fh = None
        print(f"[RDL-CTL] {n_windows} janelas, {n_props} propostas, {n_actions} ações", flush=True)
        return proc.wait()
    finally:
        if log_fh is not None:
            log_fh.close()
        if chain_fh is not None:
            chain_fh.close()
        baseline.close()
        for d in drivers:
            d.close()
            out = getattr(d, "stdout_log", None)   # log do processo da xApp original, guardado na execução
            if out is not None and Path(out).exists():
                run_dir.joinpath("logs").mkdir(parents=True, exist_ok=True)
                destino = run_dir / "logs" / f"xapp_{d.name.split(':')[-1]}.log"
                shutil.copyfile(out, destino)
                registrar_hash(run_dir, destino)
        server.close()
        if os.path.exists(sock_path):
            os.remove(sock_path)
        if topo_file and os.path.exists(topo_file):
            os.remove(topo_file)
        if proc.poll() is None:
            time.sleep(0.5)
            if proc.poll() is None:
                proc.terminate()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--baseline", required=True,
                    choices=["B0", "B1", "B2", "B3", "B3A", "B3M", "B3S", "N12", "N12X", "N12G",
                             *rce.KNOWLEDGE_ABLATION],
                    help="N12: RDL hierárquica (RDL-N1 + RDL-N2 da Fase 2; ver HIERARCHICAL)")
    ap.add_argument("--sem-governanca", action="store_true",
                    help="desliga o rApp de governança (A1 20000) e a A1 20002 no Non-RT RIC simulado "
                         "(reproduz as rodadas anteriores a 2026-11-20)")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--xapps", default="replay", help="replay (gate E1) | originais (docs/08, E2–E4)")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--aquecimento", action="store_true",
                    help="aquecimento do AD/QP: subida e degradações controladas no ns-3 (docs/08 §10.24)")
    ap.add_argument("--sim-arg", action="append", default=[])
    ap.add_argument("--cadeia-e2", choices=["auto", "on", "off"], default="auto",
                    help="ciclo NORI S8 (docs/08 §10.1): auto = ligado com --xapps completo")
    ap.add_argument("--derivado", action="append", default=[], metavar="PAPEL",
                    help="papel que roda com a derivada em Python (controle pareado), ex.: traffic_steering")
    ap.add_argument("--arg-xapp", action="append", default=[], metavar="PAPEL.CHAVE=VALOR",
                    help="sobrepõe um argumento do driver do closed_loop.json, ex.: traffic_steering.qp_margem=conformal")
    args = ap.parse_args(argv)
    if os.name == "nt":
        raise SystemExit("rode no Ubuntu do WSL: o ns-3 e o socket Unix ficam no Linux")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
