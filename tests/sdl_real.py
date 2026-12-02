"""SDL real para os testes: SdlRepository no DBaaS apontado por DBAAS_SERVICE_HOST/DBAAS_SERVICE_PORT.

Cada repositório criado aqui usa um namespace próprio do SDL (``teste-<uuid>``), apagado pelo ``conftest`` ao fim
do teste. Não há armazenamento em memória no lugar do SDL.
"""
import uuid
from typing import List

from src.infrastructure.sdl_repository import SdlRepository

_criados: List[SdlRepository] = []


def novo_sdl() -> SdlRepository:
    """Repositório no DBaaS, num namespace exclusivo deste teste."""
    repo = SdlRepository(namespace=f"teste-{uuid.uuid4().hex[:12]}")
    _criados.append(repo)
    return repo


def limpar_criados() -> None:
    while _criados:
        repo = _criados.pop()
        repo.clear()
        repo.close()
