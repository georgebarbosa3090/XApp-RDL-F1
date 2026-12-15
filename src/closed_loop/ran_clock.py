# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Relógio da RAN para o refinamento da RDL no RIC (kpm-probe).

O intervalo mínimo entre Controls no mesmo alvo (``Refinement``, 1000 ms; 100 ms para ações críticas) é uma
regra sobre o que a RAN vive. No RIC, o refinamento media o relógio de parede do pod. Como a simulação do NORI
roda mais devagar que o relógio, 23 dos 213 intervalos entre Controls consecutivos da campanha de 2/12 passaram
pela trava de 1000 ms no relógio, mas ficaram com até 1 s no tempo simulado (docs/apresentacao_v5, relatório).

Aqui o tempo é contado em períodos de reporte do KPM: cada Indication de formato 1 (nó) de um E2 node avança
o relógio desse nó em um período (``KPM_REPORTING_PERIOD_MS``). O NORI envia uma Indication por período de
tempo simulado, então o relógio acompanha o tempo da RAN, e não o da estação. Uma Indication perdida atrasa o
relógio, o que só alonga a trava: o erro fica do lado seguro.

O ``colletStartTime`` do cabeçalho do KPM não serve de relógio, porque o NORI não o distingue entre períodos
(``src/closed_loop/kpm_pairing.py``).

Com vários E2 nodes, o tempo é o do nó mais adiantado. Quando todos se desconectam (fim da execução), o relógio
não volta: a execução seguinte continua de onde a anterior parou.
"""

from __future__ import annotations

import threading
from typing import Dict


class RanClock:
    """Tempo da RAN, em segundos, contado em períodos de reporte do KPM (chamável: ``clock()``)."""

    def __init__(self, reporting_period_ms: float) -> None:
        if reporting_period_ms <= 0:
            raise ValueError("período de reporte do KPM deve ser positivo")
        self.period_s = float(reporting_period_ms) / 1000.0
        self._periods: Dict[str, int] = {}
        self._base = 0.0            # tempo acumulado das execuções anteriores
        self._lock = threading.Lock()

    def tick(self, meid: str) -> float:
        """Uma Indication de formato 1 do nó ``meid``: avança um período; devolve o tempo atual."""
        with self._lock:
            self._periods[meid] = self._periods.get(meid, 0) + 1
            return self._now()

    def reset(self, meid: str) -> None:
        """O nó saiu (fim da execução). Sem nenhum nó, a próxima execução parte do tempo atual."""
        with self._lock:
            if meid not in self._periods:
                return
            now = self._now()
            del self._periods[meid]
            if not self._periods:
                self._base = now

    def periods(self, meid: str) -> int:
        with self._lock:
            return self._periods.get(meid, 0)

    def _now(self) -> float:
        return self._base + max(self._periods.values(), default=0) * self.period_s

    def __call__(self) -> float:
        with self._lock:
            return self._now()
