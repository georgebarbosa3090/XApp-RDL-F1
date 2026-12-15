import time
import threading
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional, Any


@dataclass
class RicRequestId:
    requestor_id: int
    instance_id: int


class RicRequestIdAllocator:
    """
    Gerenciador thread-safe de identificadores RICrequestID para mensagens E2AP Control Request.
    Chave de correlação: (node_id, ran_function_id, requestor_id, instance_id).

    No Near-RT RIC do O-RAN SC (docs/01 §B.6.1), o SubMgr usa o ricInstanceID como identificador da
    subscrição, e o E2Term devolve o ACK/Failure do Control com o subid RMR igual ao ricInstanceID do
    pedido. Um ricInstanceID que coincida com a subscrição de outra xApp leva o ACK para ela. Por isso,
    com uma subscrição própria registrada para o nó (``bind_subscription_instance``), todo Control para
    esse nó usa o ricInstanceID dela; o RICrequestID se repete entre Controls pendentes e a correlação
    é pela ordem de envio (FIFO por chave). Com ``require_subscription`` ligado (xApp no RIC), um nó
    sem subscrição própria não recebe Control (``allocate`` devolve None). Sem isso (testes e uso
    fora do RIC), vale o contador circular de 16 bits (1..65535) por (nó, RAN Function).
    """

    MIN_ID = 1
    MAX_ID = 65535

    def __init__(self, base_requestor_id: int = 1001):
        self._base_requestor_id = max(self.MIN_ID, min(self.MAX_ID, int(base_requestor_id)))
        self._lock = threading.Lock()
        self._instance_counters: Dict[Tuple[str, int], int] = {}
        self._correlation_map: Dict[Tuple[str, int, int, int], List[Dict[str, Any]]] = {}
        self._subscription_instances: Dict[str, int] = {}
        self.require_subscription = False

    # --- subscrição própria por nó -------------------------------------------------------------
    def bind_subscription_instance(self, node_id: str, instance_id: int) -> None:
        """Registra o ricInstanceID (E2EventInstanceId do SubMgr) da subscrição desta xApp no nó."""
        instance_id = int(instance_id)
        if not self.MIN_ID <= instance_id <= self.MAX_ID:
            raise ValueError(f"ricInstanceID fora de 1..65535: {instance_id}")
        with self._lock:
            self._subscription_instances[node_id] = instance_id

    def unbind_subscription_instance(self, node_id: str) -> None:
        with self._lock:
            self._subscription_instances.pop(node_id, None)

    def subscription_instance(self, node_id: str) -> Optional[int]:
        with self._lock:
            return self._subscription_instances.get(node_id)

    # --- alocação e correlação -------------------------------------------------------------------
    def allocate(
        self,
        node_id: str,
        ran_function_id: int,
        decision_id: Optional[str] = None,
        action_id: Optional[str] = None
    ) -> Optional[RicRequestId]:
        with self._lock:
            instance_id = self._subscription_instances.get(node_id)
            if instance_id is None:
                if self.require_subscription:
                    return None
                key = (node_id, ran_function_id)
                current = self._instance_counters.get(key, 0)
                instance_id = self.MIN_ID if current >= self.MAX_ID else current + 1
                self._instance_counters[key] = instance_id

            requestor_id = self._base_requestor_id

            if decision_id or action_id:
                corr_key = (node_id, ran_function_id, requestor_id, instance_id)
                self._correlation_map.setdefault(corr_key, []).append({
                    "decision_id": decision_id or "",
                    "action_id": action_id or "",
                    "allocated_at": time.time()
                })

            return RicRequestId(requestor_id=requestor_id, instance_id=instance_id)

    def lookup_correlation(
        self,
        node_id: str,
        ran_function_id: int,
        requestor_id: int,
        instance_id: int
    ) -> Optional[Dict[str, Any]]:
        """Correlação do pedido pendente mais antigo com esse RICrequestID."""
        with self._lock:
            entries = self._correlation_map.get((node_id, ran_function_id, requestor_id, instance_id))
            return entries[0] if entries else None

    def pop_correlation(
        self,
        node_id: str,
        ran_function_id: int,
        requestor_id: int,
        instance_id: int
    ) -> Optional[Dict[str, Any]]:
        """Retira a correlação do pedido pendente mais antigo com esse RICrequestID."""
        with self._lock:
            corr_key = (node_id, ran_function_id, requestor_id, instance_id)
            entries = self._correlation_map.get(corr_key)
            if not entries:
                return None
            entry = entries.pop(0)
            if not entries:
                del self._correlation_map[corr_key]
            return entry

    def cleanup_expired(self, ttl_seconds: float = 300.0) -> int:
        now = time.time()
        removed = 0
        with self._lock:
            for key in list(self._correlation_map):
                kept = [e for e in self._correlation_map[key] if now - e.get("allocated_at", now) <= ttl_seconds]
                removed += len(self._correlation_map[key]) - len(kept)
                if kept:
                    self._correlation_map[key] = kept
                else:
                    del self._correlation_map[key]
        return removed


_global_allocator = RicRequestIdAllocator()


def get_ric_request_id_allocator() -> RicRequestIdAllocator:
    return _global_allocator
