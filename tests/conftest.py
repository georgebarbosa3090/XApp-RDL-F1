import os
import uuid

import pytest

# Variáveis padronizadas para os testes. O SDL é o real: DBaaS em DBAAS_SERVICE_HOST/DBAAS_SERVICE_PORT
# (no CI, o serviço ric-plt-dbaas do job; local, um DBaaS do RIC acessível, ex. por kubectl port-forward).
os.environ.setdefault("RDL_MODE", "OFFLINE_SIMULATION")
os.environ.setdefault("RAN_BACKEND", "NORI_NS3")


def pytest_sessionstart(session):
    """Sem DBaaS acessível a suíte não roda: a RDL não tem armazenamento de reserva."""
    from src.infrastructure.sdl_repository import SdlIndisponivel, conectar_dbaas
    try:
        conectar_dbaas().close()
    except SdlIndisponivel as exc:
        pytest.exit(f"DBaaS necessário para os testes: {exc}", returncode=3)


@pytest.fixture(autouse=True)
def sdl_isolado(monkeypatch):
    """Cada teste grava num namespace próprio do SDL (inclusive as RDLxApp criadas nele), apagado no fim."""
    from tests.sdl_real import limpar_criados
    from src.infrastructure.sdl_repository import SdlRepository
    namespace = f"teste-{uuid.uuid4().hex[:12]}"
    dbaas = {k: os.environ.get(k) for k in ("DBAAS_SERVICE_HOST", "DBAAS_SERVICE_PORT")}
    monkeypatch.setenv("RDL_SDL_NAMESPACE", namespace)
    yield namespace
    # A limpeza usa o DBaaS do início do teste (um teste pode ter apontado as variáveis para outro lugar);
    # o monkeypatch desfaz as trocas do teste logo depois
    for k, v in dbaas.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    limpar_criados()
    repo = SdlRepository(namespace=namespace)
    repo.clear()
    repo.close()


@pytest.fixture(autouse=True)
def reset_singletons():
    """Reseta singletons e estado global entre testes para isolamento completo."""
    from src.observability.causal_tracker import causal_tracker
    causal_tracker.reset()
    yield
    causal_tracker.reset()
