"""SDL (Shared Data Layer) do RIC sobre o DBaaS, pelo ``ricsdl``.

É o armazenamento da RDL em todos os modos: não há armazenamento local de reserva. O DBaaS é achado pelas
variáveis do próprio ``ricsdl`` (``DBAAS_SERVICE_HOST`` e ``DBAAS_SERVICE_PORT``); no cluster, o serviço
``service-ricplt-dbaas-tcp.ricplt:6379``. Sem DBaaS acessível, a criação do repositório falha.
"""
from typing import Any, Dict, Iterator, List, Optional
import hashlib
import json
import os
import threading
import time
from contextlib import contextmanager

from src.observability.logging import setup_logger

logger = setup_logger("SdlRepository")

DEFAULT_NAMESPACE = "iqos-xapp-rdl"


class SdlIndisponivel(RuntimeError):
    """DBaaS ausente ou inacessível: a RDL não roda sem o SDL."""


def conectar_dbaas() -> Any:
    """Cliente ``ricsdl.SyncStorage`` ligado ao DBaaS; levanta ``SdlIndisponivel`` se não houver conexão."""
    host = os.getenv("DBAAS_SERVICE_HOST", "")
    port = os.getenv("DBAAS_SERVICE_PORT", "")
    if not host:
        raise SdlIndisponivel(
            "DBAAS_SERVICE_HOST não definido: a RDL usa o SDL do RIC (DBaaS) em todos os modos. "
            "No cluster, service-ricplt-dbaas-tcp.ricplt e porta 6379.")
    try:
        from ricsdl.syncstorage import SyncStorage
    except ImportError as exc:
        raise SdlIndisponivel("biblioteca ricsdl ausente: instale ricsdl==3.1.3 (extra 'oran').") from exc
    try:
        storage = SyncStorage()
        ativo = storage.is_active()
    except Exception as exc:
        raise SdlIndisponivel(f"DBaaS inacessível em {host}:{port or '6379'}: {exc}") from exc
    if not ativo:
        raise SdlIndisponivel(f"DBaaS inacessível em {host}:{port or '6379'}.")
    return storage


def _encode(value: Any) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        return value.encode("utf-8")
    return json.dumps(value).encode("utf-8")


def _decode(data: Optional[bytes]) -> Optional[Any]:
    if data is None:
        return None
    text = data.decode("utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


class SdlRepository:
    """Repositório da RDL no SDL do RIC. ``storage``: cliente ``SyncStorage`` já aberto (padrão: conecta ao
    DBaaS do ambiente); ``namespace``: namespace do SDL (padrão ``RDL_SDL_NAMESPACE`` ou ``iqos-xapp-rdl``)."""

    MAX_RECENT_ACTIONS = 5000

    def __init__(self, storage: Any = None, namespace: Optional[str] = None):
        self.namespace = namespace or os.getenv("RDL_SDL_NAMESPACE", "") or DEFAULT_NAMESPACE
        self._storage = storage if storage is not None else conectar_dbaas()
        # Ações recentes como objetos, para quem consulta o histórico curto; cada uma também vai ao SDL
        self._recent_actions: List[Any] = []
        # Registros da decisão à espera de gravação (``batch``); quem lê pelo repositório já os vê
        self._pending: Dict[str, bytes] = {}
        self._pending_lock = threading.Lock()
        self._batch = threading.local()
        self.deferred = False                       # True: só ``flush`` grava (quem chama grava depois do controle)

    def _set(self, key: str, value: Any) -> None:
        data = _encode(value)
        with self._pending_lock:
            self._pending.pop(key, None)            # o valor novo vale sobre o que esperava gravação
        try:
            self._storage.set(self.namespace, {key: data})
        except Exception as exc:
            raise SdlIndisponivel(f"falha ao gravar {key} no SDL ({self.namespace}): {exc}") from exc

    def _record(self, key: str, value: Any) -> None:
        """Registro da decisão: dentro de ``batch``, espera; fora, grava na hora."""
        if getattr(self._batch, "depth", 0) == 0:
            self._set(key, value)
            return
        data = _encode(value)
        with self._pending_lock:
            self._pending[key] = data

    @contextmanager
    def batch(self) -> Iterator[None]:
        """Junta numa só ida ao SDL os registros feitos por esta thread. Grava ao sair do bloco mais externo, também
        se ele falhou; com ``deferred``, fica para quem chamar ``flush``."""
        depth = getattr(self._batch, "depth", 0)
        self._batch.depth = depth + 1
        try:
            yield
        finally:
            self._batch.depth = depth
            if depth == 0 and not self.deferred:
                self.flush()

    def flush(self) -> int:
        """Grava os registros à espera. Devolve quantos; se falhar, eles continuam à espera."""
        with self._pending_lock:
            pending, self._pending = self._pending, {}
        if not pending:
            return 0
        try:
            self._storage.set(self.namespace, pending)
        except Exception as exc:
            with self._pending_lock:
                self._pending = {**pending, **self._pending}
            raise SdlIndisponivel(f"falha ao gravar {len(pending)} registros da decisão no SDL "
                                  f"({self.namespace}): {exc}") from exc
        return len(pending)

    def _get(self, key: str) -> Optional[Any]:
        with self._pending_lock:
            waiting = self._pending.get(key)
        if waiting is not None:
            return _decode(waiting)
        try:
            return _decode(self._storage.get(self.namespace, {key}).get(key))
        except Exception as exc:
            raise SdlIndisponivel(f"falha ao ler {key} do SDL ({self.namespace}): {exc}") from exc

    def keys(self, pattern: str = "*") -> List[str]:
        """Chaves deste namespace que casam com ``pattern`` (glob do Redis)."""
        return sorted(self._storage.find_keys(self.namespace, pattern))

    def clear(self) -> None:
        """Apaga todas as chaves deste namespace, e os registros à espera."""
        with self._pending_lock:
            self._pending = {}
        chaves = set(self._storage.find_keys(self.namespace, "*"))
        if chaves:
            self._storage.remove(self.namespace, chaves)

    def close(self) -> None:
        self._storage.close()

    # Implementações RF-19
    def save_subscription(self, sub_id: str, data: dict):
        self._set(f"subscriptions:{sub_id}", data)

    def save_e2_node(self, node_id: str, data: dict):
        self._set(f"e2_nodes:{node_id}", data)

    def save_latest_kpm_state(self, node_id: str, state: dict):
        self._set(f"latest_kpm_state:{node_id}", state)

    def save_action_proposal(self, proposal_id: str, data: dict):
        self._record(f"action_proposals:{proposal_id}", data)

    def save_rejection(self, rejection_id: str, data: dict):
        self._record(f"rejection:{rejection_id}", data)

    def get_rejection(self, rejection_id: str) -> Optional[dict]:
        return self._get(f"rejection:{rejection_id}")

    def save_decision(self, decision_id: str, data: dict):
        self._record(f"decisions:{decision_id}", data)

    def save_control_request(self, control_id: str, data: dict):
        self._set(f"control_requests:{control_id}", data if isinstance(data, dict) else {"raw": data})

    def get_control_request(self, control_id: str) -> Optional[dict]:
        return self._get(f"control_requests:{control_id}")

    def update_control_result(self, control_id: str, result: str):
        data = self._get(f"control_requests:{control_id}")
        if data and isinstance(data, dict):
            data["result"] = result
            data["updated_at"] = time.time()
            self._set(f"control_results:{control_id}", data)

    def get_control_result(self, control_id: str) -> Optional[dict]:
        return self._get(f"control_results:{control_id}")

    def record_rollback(
        self,
        control_id: str,
        status: str = "ROLLBACK_SENT_UNCONFIRMED",
        details: Optional[dict] = None,
    ):
        self._set(
            f"control_rollbacks:{control_id}",
            {"timestamp": time.time(), "status": status, "details": details or {}},
        )

    def get_rollback(self, control_id: str) -> Optional[dict]:
        return self._get(f"control_rollbacks:{control_id}")

    # Estado em vigor das células (closed_loop/ric_xapps.py): a RDL grava, as xApps leem
    def save_ran_state(self, cells: Dict[str, Any]) -> None:
        self._set("ran_state", cells)

    def load_ran_state(self) -> Dict[str, Any]:
        return self._get("ran_state") or {}

    # Grafo de estado (core/state_graph.py): o da última janela e o de cada janela com decisão
    STATE_PREFIX = "state:"

    @classmethod
    def state_key(cls, t_ms: Optional[int] = None) -> str:
        return cls.STATE_PREFIX + ("current" if t_ms is None else str(int(t_ms)))

    def save_state_graph(self, current: Optional[Dict[str, Any]], changed: Dict[int, Dict[str, Any]],
                         gone: List[int]) -> int:
        """Grava numa só ida ao SDL. Devolve os bytes gravados."""
        values = {self.state_key(t): _encode(g) for t, g in changed.items()}
        if current is not None:
            values[self.state_key()] = _encode(current)
        try:
            if values:
                self._storage.set(self.namespace, values)
            if gone:
                self._storage.remove(self.namespace, {self.state_key(t) for t in gone})
        except Exception as exc:
            raise SdlIndisponivel(f"falha ao gravar o grafo de estado no SDL ({self.namespace}): {exc}") from exc
        return sum(len(v) for v in values.values())

    def load_state_graph(self, t_ms: Optional[int] = None) -> Optional[Dict[str, Any]]:
        """Estado da última janela ou, com ``t_ms``, o de uma janela com decisão."""
        return self._get(self.state_key(t_ms))

    # Grafo de conhecimento: uma chave por evento (proposta, conflito ou decisão), com as arestas dele
    KG_PREFIX = "kg:"
    KG_BATCH = 500

    @classmethod
    def _kg_key(cls, node_id: str) -> str:
        return cls.KG_PREFIX + hashlib.sha256(node_id.encode("utf-8")).hexdigest()[:32]

    def save_graph_events(self, changed: Dict[str, Dict[str, Any]], gone: List[str]) -> None:
        """Grava os eventos alterados numa só ida ao SDL e apaga os que saíram do grafo."""
        try:
            if changed:
                self._storage.set(self.namespace, {self._kg_key(n): _encode(r) for n, r in changed.items()})
            if gone:
                self._storage.remove(self.namespace, {self._kg_key(n) for n in gone})
        except Exception as exc:
            raise SdlIndisponivel(f"falha ao gravar o grafo no SDL ({self.namespace}): {exc}") from exc

    def load_graph_events(self) -> List[Dict[str, Any]]:
        keys = self.keys(f"{self.KG_PREFIX}*")
        out: List[Dict[str, Any]] = []
        try:
            for i in range(0, len(keys), self.KG_BATCH):
                found = self._storage.get(self.namespace, set(keys[i:i + self.KG_BATCH]))
                out += [json.loads(v.decode("utf-8")) for v in found.values()]
        except Exception as exc:
            raise SdlIndisponivel(f"falha ao ler o grafo do SDL ({self.namespace}): {exc}") from exc
        return out

    def add_action(self, action):
        self._recent_actions.append(action)
        if len(self._recent_actions) > self.MAX_RECENT_ACTIONS:
            del self._recent_actions[:-self.MAX_RECENT_ACTIONS]
        # o id entra na chave: sem a ida ao SDL entre uma proposta e outra, o instante pode se repetir
        self.save_action_proposal(f"act_{time.time()}_{action.action_id}", {"parameter": action.parameter, "value": action.value})

    def add_conflict(self, conflict):
        self._record(f"conflict_{conflict.conflict_id}", {"type": conflict.conflict_type.name})

    def add_resolution(self, resolution):
        self.save_decision(f"res_{resolution.conflict_id}", {"strategy": resolution.strategy_used.name})

    def get_similar_resolutions(self, conflict) -> list:
        # Sem busca histórica por similaridade: lista vazia, para o Reasoning aplicar as regras TVS/EEVS
        return []

    def get_recent_actions(self, n=50) -> list:
        return self._recent_actions[-n:]
