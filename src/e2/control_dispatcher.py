import time
import uuid
import threading
from math import isfinite
from typing import Dict, Optional, List, Any, Tuple
from src.e2.rc_encoder import E2SMRCEncoder, ControlAction
from src.e2.e2ap.control import parse_ric_control_ack, parse_ric_control_failure, build_ric_control_request
from src.e2.e2ap.constants import (
    RIC_CONTROL_REQ,
    RIC_CONTROL_ACK,
    RIC_CONTROL_FAILURE,
)
from src.infrastructure.sdl_repository import SdlRepository
from src.infrastructure.ran_backend_adapter import RANBackendAdapter
from src.infrastructure.ric_request_id_allocator import get_ric_request_id_allocator
from src.infrastructure.rmr_transport import send_rmr_message
from src.conflict_types import RDLDecision as Decision, XAppAction
from src.observability.logging import setup_logger
from src.observability.causal_tracker import causal_tracker

logger = setup_logger("ControlDispatcher")

# Estados terminais de uma transação de controle (elegíveis para limpeza).
TERMINAL_STATUSES = frozenset({"ACKNOWLEDGED", "FAILED", "TIMEOUT"})


class ControlDispatcher:
    MAX_ROLLBACK_HISTORY = 1000

    def __init__(self, rmr_client, sdl_repo: SdlRepository,
                 backend: Optional[RANBackendAdapter] = None,
                 default_timeout_s: float = 5.0,
                 allocator=None):
        self.rmr = rmr_client
        self.sdl = sdl_repo
        self.backend = backend
        # A xApp no RIC passa o próprio alocador, ligado às suas subscrições (docs/01 §B.6.1)
        self.allocator = allocator if allocator is not None else get_ric_request_id_allocator()
        self.encoder = E2SMRCEncoder()
        self.default_timeout_s = default_timeout_s
        self.pending_requests: Dict[str, Dict[str, Any]] = {}
        # RICrequestID -> Controls pendentes, na ordem de envio. Com o ricInstanceID da subscrição própria
        # (docs/01 §B.6.1) o RICrequestID se repete; o nó responde na ordem e cada ACK/Failure fecha o mais antigo.
        self.req_key_to_id: Dict[Tuple[str, int, int, int], List[str]] = {}
        self.rollback_history: List[Dict[str, Any]] = []
        self._lock = threading.RLock()

    def _unlink_key(self, key: Tuple[str, int, int, int], control_request_id: str) -> None:
        """Tira o Control da fila do seu RICrequestID (chamar com o lock)."""
        ids = self.req_key_to_id.get(key)
        if not ids:
            return
        if control_request_id in ids:
            ids.remove(control_request_id)
        if not ids:
            del self.req_key_to_id[key]

    def _send(self, payload: bytes, meid: str) -> bool:
        """Envia RIC_CONTROL_REQUEST ao E2 Node ``meid`` (MEID obrigatório para roteamento no E2Term)."""
        return send_rmr_message(self.rmr, payload, RIC_CONTROL_REQ, meid)

    def prune_finalized(self, max_age_s: float = 300.0, now: Optional[float] = None) -> int:
        """Remove transações em estado terminal mais antigas que ``max_age_s`` (anti-leak)."""
        current_time = now if now is not None else time.time()
        with self._lock:
            stale = [
                ctrl_id for ctrl_id, info in self.pending_requests.items()
                if info.get("status") in TERMINAL_STATUSES
                and current_time - info.get("finalized_at", info.get("sent_at", current_time)) >= max_age_s
            ]
            for ctrl_id in stale:
                del self.pending_requests[ctrl_id]
        return len(stale)

    def dispatch_control(self, decision: Decision, decision_latency_ms: Optional[float] = None) -> Optional[str]:
        # Suporta tanto safety_result dict quanto safety_validation booleano
        is_safe = False
        if hasattr(decision, "safety_result") and isinstance(decision.safety_result, dict):
            is_safe = decision.safety_result.get("is_safe") is True
        elif hasattr(decision, "safety_validation"):
            is_safe = getattr(decision, "safety_validation") is True

        selected_act = None
        if hasattr(decision, "selected_actions") and decision.selected_actions:
            selected_act = decision.selected_actions[0]
        elif hasattr(decision, "selected_action"):
            selected_act = getattr(decision, "selected_action")

        if not is_safe or selected_act is None:
            logger.warning(f"Decisão {getattr(decision, 'decision_id', 'unknown')} ignorada por falha de safety guard ou ausência de ação.")
            return None

        if hasattr(selected_act, "action") and isinstance(selected_act.action, dict):
            action_data = selected_act.action
            param = action_data.get("parameter", "PRB_QUOTA")
            val = action_data.get("value", 50.0)
            target_node = getattr(decision, "affected_node", "gnb_01")
        else:
            param = getattr(selected_act, "parameter", "PRB_QUOTA")
            val = getattr(selected_act, "value", 50.0)
            target_node = getattr(selected_act, "node_id", getattr(decision, "affected_node", "gnb_01"))

        try:
            val = float(val)
        except (OverflowError, TypeError, ValueError):
            logger.error("Ação de controle rejeitada: valor não numérico.")
            return None
        if not isinstance(target_node, str) or not target_node.strip() or not isfinite(val):
            logger.error("Ação de controle rejeitada: nó ou valor inválido.")
            return None
        from src.e2.rc.control_parameter import validate_ran_parameter
        is_valid, _, validation_error = validate_ran_parameter(param, val)
        if not is_valid:
            logger.error(
                "Ação de controle rejeitada pela validação do parâmetro RC",
                parameter=param,
                value=val,
                reason=validation_error,
            )
            return None

        target_cell = getattr(decision, "affected_cell", "cell_01")
        action_id = getattr(selected_act, "action_id", str(uuid.uuid4())[:8])

        from src.e2.rc.capability_registry import (
            CapabilityNotDiscoveredError,
            rc_capability_registry,
        )
        try:
            capability = rc_capability_registry.get_action_capability(
                param, target_node, strict_mode=None
            )
            if not capability.min_value <= val <= capability.max_value:
                logger.error(
                    "Ação de controle fora da capacidade anunciada",
                    node_id=target_node,
                    parameter=param,
                    value=val,
                    min_value=capability.min_value,
                    max_value=capability.max_value,
                )
                return None
            ran_fn_id = rc_capability_registry.get_rc_function_id(target_node)
            style_type, ctrl_action_id, param_id = rc_capability_registry.resolve_action(
                param_name=param, node_id=target_node
            )
        except (CapabilityNotDiscoveredError, KeyError, ValueError) as exc:
            logger.error("Ação de controle sem capacidade RC válida", error=str(exc))
            return None

        # Alocar IDs
        req_id_obj = self.allocator.allocate(
            node_id=target_node,
            ran_function_id=ran_fn_id,
            decision_id=getattr(decision, "decision_id", None),
            action_id=action_id
        )
        if req_id_obj is None:
            logger.error(
                "Control bloqueado: o nó não tem subscrição própria desta xApp (docs/01 §B.6.1)",
                node_id=target_node,
            )
            return None
        control_request_id = str(uuid.uuid4())
        requestor_id = req_id_obj.requestor_id
        instance_id = req_id_obj.instance_id

        # Usa backend como fonte única de encoding, quando disponível
        try:
            if hasattr(selected_act, "t_encode_start"):
                selected_act.t_encode_start = time.time()
            if self.backend is not None:
                pdu_aper = self.backend.map_action_to_control_pdu(
                    selected_act, requestor_id=requestor_id, instance_id=instance_id
                )
            else:
                encoded = self.encoder.encode_control_parts(
                    node_id=target_node, parameter=param, value=val,
                    style_type=style_type, action_id=ctrl_action_id, param_id=param_id,
                )
                ctrl_ctx = build_ric_control_request(
                    node_id=target_node,
                    ran_function_id=ran_fn_id,
                    header_bytes=encoded.header_aper,
                    message_bytes=encoded.message_aper,
                    requestor_id=requestor_id,
                    instance_id=instance_id,
                    ack_request=1,
                )
                pdu_aper = ctrl_ctx.pdu_aper
        except Exception as exc:
            self.allocator.pop_correlation(target_node, ran_fn_id, requestor_id, instance_id)
            logger.error("Falha ao codificar RIC_CONTROL_REQUEST", error=str(exc))
            return None
        payload = pdu_aper

        # Armazenar tracking
        now = time.time()
        tracking_info = {
            "control_request_id": control_request_id,
            "requestor_id": requestor_id,
            "instance_id": instance_id,
            "ran_function_id": ran_fn_id,
            "meid": target_node,
            "decision_id": getattr(decision, "decision_id", control_request_id),
            "action_id": action_id,
            "parameter": param,
            "target_value": val,
            "strategy_used": getattr(decision, "strategy_used", "RDL_N1"),
            "conflict_id": getattr(decision, "conflict_id", None),
            "previous_safe_value": getattr(decision, "previous_safe_value", None),
            "style_type": style_type,
            "control_action_id": ctrl_action_id,
            "parameter_id": param_id,
            "sent_at": now,
            "timeout_at": now + self.default_timeout_s,
            "status": "SENT"
        }

        key = (target_node, ran_fn_id, requestor_id, instance_id)
        with self._lock:
            self.pending_requests[control_request_id] = tracking_info
            self.req_key_to_id.setdefault(key, []).append(control_request_id)

        correlation_id = causal_tracker.correlation_id(
            target_node, ran_fn_id, requestor_id, instance_id
        )
        causal_tracker.record_decision(
            action_id=action_id,
            decision_id=tracking_info["decision_id"],
            ric_request_id=correlation_id,
            node_id=target_node,
            parameter=param,
            old_val=tracking_info["previous_safe_value"],
            new_val=val,
            kpm_before=getattr(decision, "state", {}).get("kpm_before"),
            strategy=tracking_info.get("strategy_used", "RDL_N1"),
            decision_latency_ms=decision_latency_ms,
            conflict_id=tracking_info["conflict_id"],
            conflict_ids=getattr(decision, "conflict_ids", []),
        )

        try:
            self.sdl.save_control_request(control_request_id, tracking_info)
        except Exception as e:
            logger.warning(f"Não foi possível persistir no SDL: {e}")

        # Enviar via RMR (Message Type 12040 = RIC_CONTROL_REQUEST)
        logger.info(f"Enviando RIC_CONTROL_REQUEST {control_request_id} (ReqID {requestor_id}) para MEID {target_node}")
        try:
            if hasattr(selected_act, "t_dispatch_start"):
                selected_act.t_dispatch_start = time.time()
            sent = self._send(payload, target_node)
            if hasattr(selected_act, "t_dispatch_end"):
                selected_act.t_dispatch_end = time.time()
        except Exception as exc:
            sent = False
            logger.error("Exceção ao enviar RIC_CONTROL_REQUEST via RMR", error=str(exc))
        if not sent:
            tracking_info["status"] = "SEND_FAILED"
            with self._lock:
                self.pending_requests.pop(control_request_id, None)
                self._unlink_key(key, control_request_id)
            self.allocator.pop_correlation(target_node, ran_fn_id, requestor_id, instance_id)
            causal_tracker.record_send_failure(correlation_id)
            logger.error(f"RMR rejeitou RIC_CONTROL_REQUEST {control_request_id}; despacho cancelado.")
            return None
        return control_request_id

    def _find_request(self, parsed: Dict[str, Any], node_id: Optional[str]) -> Optional[Tuple[str, Tuple[str, int, int, int]]]:
        requestor_id = parsed["requestor_id"]
        instance_id = parsed["instance_id"]
        ran_function_id = parsed["ran_function_id"]
        with self._lock:
            if node_id:
                key = (node_id, ran_function_id, requestor_id, instance_id)
                ids = self.req_key_to_id.get(key)
                return (ids[0], key) if ids else None
            matches = [
                (key, ids[0])
                for key, ids in self.req_key_to_id.items()
                if ids and key[1:] == (ran_function_id, requestor_id, instance_id)
            ]
            if len(matches) != 1:
                logger.error(
                    "Resposta E2 sem nó de origem ou com correlação ambígua",
                    ran_function_id=ran_function_id,
                    requestor_id=requestor_id,
                    instance_id=instance_id,
                    matches=len(matches),
                )
                return None
            key, control_id = matches[0]
            return control_id, key

    def handle_ack(self, payload: bytes, node_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Trata o RIC_CONTROL_ACK decodificando a PDU E2AP canônica.
        """
        try:
            parsed = parse_ric_control_ack(payload)
            match = self._find_request(parsed, node_id)
            if not match:
                logger.warning("CORRELATION_ERROR: RIC_CONTROL_ACK sem requisição pendente correspondente.")
                return None
            ctrl_id, key = match
            req_id = parsed["requestor_id"]
            inst_id = parsed["instance_id"]
            accepted = False
            with self._lock:
                info = self.pending_requests.get(ctrl_id)
                if info is not None and info["status"] == "SENT":
                    info["status"] = "ACKNOWLEDGED"
                    info["ack_received_at"] = time.time()
                    info["finalized_at"] = info["ack_received_at"]
                    self._unlink_key(key, ctrl_id)
                    accepted = True
            if accepted and info is not None:
                rtt_ms = (info["ack_received_at"] - info["sent_at"]) * 1000.0
                try:
                    self.sdl.update_control_result(ctrl_id, "ACKNOWLEDGED")
                except Exception as exc:
                    logger.warning("Falha ao persistir ACK no SDL", control_request_id=ctrl_id, error=str(exc))
                correlation_id = causal_tracker.correlation_id(
                    info["meid"], info["ran_function_id"], req_id, inst_id
                )
                causal_tracker.record_ack(correlation_id, rtt_ms=rtt_ms)
                self.allocator.pop_correlation(info["meid"], info["ran_function_id"], req_id, inst_id)
                logger.info(f"Recebido RIC_CONTROL_ACK para req {ctrl_id} (ReqID {req_id}) - RTT: {rtt_ms:.2f} ms")
                return info
            else:
                logger.warning(f"RIC_CONTROL_ACK recebido para req não rastreado: {key}")
                return None
        except Exception as e:
            logger.error(f"Erro ao decodificar RIC_CONTROL_ACK: {e}")
            return None

    def handle_failure(self, payload: bytes, node_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Trata o RIC_CONTROL_FAILURE.

        Pela semântica E2AP, a falha indica que o E2 Node não executou o controle; o
        estado da RAN permanece o anterior, portanto nenhum rollback é emitido.
        """
        try:
            parsed = parse_ric_control_failure(payload)
            req_id = parsed["requestor_id"]
            inst_id = parsed["instance_id"]
            cause = parsed.get("cause", 1)
            match = self._find_request(parsed, node_id)
            if not match:
                logger.warning("CORRELATION_ERROR: RIC_CONTROL_FAILURE sem requisição pendente correspondente.")
                return None
            ctrl_id, key = match
            accepted = False
            with self._lock:
                info = self.pending_requests.get(ctrl_id)
                if info is not None and info["status"] == "SENT":
                    info["status"] = "FAILED"
                    info["cause"] = cause
                    info["finalized_at"] = time.time()
                    self._unlink_key(key, ctrl_id)
                    accepted = True
            if accepted and info is not None:
                try:
                    self.sdl.update_control_result(ctrl_id, "FAILED")
                except Exception as exc:
                    logger.warning("Falha ao persistir falha de controle no SDL", control_request_id=ctrl_id, error=str(exc))
                correlation_id = causal_tracker.correlation_id(
                    info["meid"], info["ran_function_id"], req_id, inst_id
                )
                causal_tracker.record_failure(correlation_id, cause_code=cause)
                logger.error(f"Recebido RIC_CONTROL_FAILURE para req {ctrl_id} (ReqID {req_id}, Cause {cause})")
                self.allocator.pop_correlation(info["meid"], info["ran_function_id"], req_id, inst_id)
                info["rollback_status"] = "NOT_REQUIRED"
                self._persist_rollback_status(ctrl_id, info)
                return info
            else:
                logger.warning(f"RIC_CONTROL_FAILURE recebido para req não rastreado: {key}")
                return None
        except Exception as e:
            logger.error(f"Erro ao decodificar RIC_CONTROL_FAILURE: {e}")
            return None

    def check_timeouts(self, now: Optional[float] = None) -> List[str]:
        """
        Varre requisições pendentes e dispara rollback seguro para requisições expiradas.
        """
        current_time = now if now is not None else time.time()
        timed_out_ids: List[str] = []
        timed_out: List[Tuple[str, Dict[str, Any]]] = []
        with self._lock:
            for ctrl_id, info in self.pending_requests.items():
                if info["status"] == "SENT" and current_time >= info["timeout_at"]:
                    info["status"] = "TIMEOUT"
                    info["finalized_at"] = current_time
                    key = (info["meid"], info["ran_function_id"], info["requestor_id"], info["instance_id"])
                    self._unlink_key(key, ctrl_id)
                    timed_out.append((ctrl_id, info))

        for ctrl_id, info in timed_out:
            logger.warning(f"Timeout de controle E2 detectado para {ctrl_id} (ultrapassou {info['timeout_at']})")
            timed_out_ids.append(ctrl_id)
            causal_tracker.record_timeout(
                causal_tracker.correlation_id(
                    info["meid"],
                    info["ran_function_id"],
                    info["requestor_id"],
                    info["instance_id"],
                )
            )
            self.allocator.pop_correlation(info["meid"], info["ran_function_id"], info["requestor_id"], info["instance_id"])
            self.trigger_rollback(ctrl_id)

        return timed_out_ids

    def trigger_rollback(self, control_request_id: str) -> bool:
        """
        Solicita rollback somente com valor anterior verificado.
        O envio não é considerado restauração confirmada sem um ACK próprio.
        """
        info = self.pending_requests.get(control_request_id)
        if not info:
            logger.warning(f"Tentativa de rollback para requisição desconhecida: {control_request_id}")
            return False

        target_node = info["meid"]
        param = info["parameter"]
        safe_val = info.get("previous_safe_value")
        if safe_val is None:
            info["rollback_status"] = "UNAVAILABLE"
            info["rollback_error"] = "No verified pre-control value is available."
            self._persist_rollback_status(control_request_id, info)
            logger.error(
                "Rollback não enviado: estado anterior real da RAN não está disponível",
                control_request_id=control_request_id,
            )
            return False
        try:
            safe_val = float(safe_val)
        except (TypeError, ValueError):
            info["rollback_status"] = "UNAVAILABLE"
            info["rollback_error"] = "Pre-control value is not numeric."
            self._persist_rollback_status(control_request_id, info)
            logger.error("Rollback rejeitado: valor anterior inválido", control_request_id=control_request_id)
            return False
        if not isfinite(safe_val):
            info["rollback_status"] = "UNAVAILABLE"
            info["rollback_error"] = "Pre-control value is not finite."
            self._persist_rollback_status(control_request_id, info)
            logger.error("Rollback rejeitado: valor anterior não finito", control_request_id=control_request_id)
            return False
        from src.e2.rc.control_parameter import validate_ran_parameter
        is_valid, _, validation_error = validate_ran_parameter(param, safe_val)
        if not is_valid:
            info["rollback_status"] = "UNAVAILABLE"
            info["rollback_error"] = f"Pre-control value rejected: {validation_error}"
            self._persist_rollback_status(control_request_id, info)
            logger.error("Rollback rejeitado: valor anterior fora dos limites", control_request_id=control_request_id)
            return False

        logger.warning(
            f"Executando Rollback de Segurança para controle {control_request_id}: "
            f"Restaurando nó {target_node} parâmetro {param} -> {safe_val}"
        )

        # O rollback é uma nova transação E2AP, sem pedido de ACK, e usa o mesmo caminho de codificação do
        # controle. No RIC, o RICrequestID é o da subscrição própria do nó (docs/01 §B.6.1).
        ran_fn_id = info["ran_function_id"]
        rollback_id = self.allocator.allocate(node_id=target_node, ran_function_id=ran_fn_id)
        if rollback_id is None:
            info["rollback_status"] = "UNAVAILABLE"
            info["rollback_error"] = "Node has no own E2 subscription for this xApp."
            self._persist_rollback_status(control_request_id, info)
            logger.error("Rollback bloqueado: o nó não tem subscrição própria desta xApp", node_id=target_node)
            return False
        try:
            pdu_aper = self._encode_rollback_pdu(info, safe_val, rollback_id.requestor_id, rollback_id.instance_id)
            if not self._send(pdu_aper, target_node):
                raise RuntimeError("RMR rejected the rollback request.")
        except Exception as e:
            logger.error(f"Erro ao emitir comando de rollback via RMR: {e}")
            info["rollback_status"] = "SEND_FAILED"
            info["rollback_error"] = str(e)
            self._persist_rollback_status(control_request_id, info)
            return False

        info["rollback_status"] = "SENT_UNCONFIRMED"
        info["rollback_sent_at"] = time.time()
        info["rollback_request_id"] = (rollback_id.requestor_id, rollback_id.instance_id)
        self._persist_rollback_status(control_request_id, info)
        self.rollback_history.append({
            "control_request_id": control_request_id,
            "node_id": target_node,
            "parameter": param,
            "requested_value": safe_val,
            "status": info["rollback_status"],
            "timestamp": info["rollback_sent_at"]
        })
        if len(self.rollback_history) > self.MAX_ROLLBACK_HISTORY:
            del self.rollback_history[:-self.MAX_ROLLBACK_HISTORY]
        return True

    def _encode_rollback_pdu(self, info: Dict[str, Any], safe_val: float, requestor_id: int, instance_id: int) -> bytes:
        """Codifica o rollback pelo mesmo backend do controle original, sem pedir ACK."""
        if self.backend is not None:
            rollback_action = XAppAction(
                xapp_id="hrdl_rollback",
                node_id=info["meid"],
                parameter=info["parameter"],
                value=safe_val,
                priority=100,
            )
            return self.backend.map_action_to_control_pdu(
                rollback_action, requestor_id=requestor_id, instance_id=instance_id, ack_request=0
            )
        encoded = self.encoder.encode_control_parts(
            node_id=info["meid"],
            parameter=info["parameter"],
            value=safe_val,
            style_type=info["style_type"],
            action_id=info["control_action_id"],
            param_id=info["parameter_id"],
        )
        return build_ric_control_request(
            node_id=info["meid"],
            ran_function_id=info["ran_function_id"],
            header_bytes=encoded.header_aper,
            message_bytes=encoded.message_aper,
            requestor_id=requestor_id,
            instance_id=instance_id,
            ack_request=0,
        ).pdu_aper

    def _persist_rollback_status(self, control_request_id: str, info: Dict[str, Any]) -> None:
        try:
            self.sdl.record_rollback(
                control_request_id,
                status=info["rollback_status"],
                details={
                    "node_id": info.get("meid"),
                    "parameter": info.get("parameter"),
                    "requested_value": info.get("previous_safe_value"),
                    "error": info.get("rollback_error"),
                },
            )
        except Exception as exc:
            logger.error(
                "Falha ao persistir status do rollback",
                control_request_id=control_request_id,
                error=str(exc),
            )
