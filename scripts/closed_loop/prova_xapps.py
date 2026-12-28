#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Passa o KPM gravado de execuções reais pelas xApps de um cenário e conta o que elas pediriam (docs/preregistros/31).

    python scripts/closed_loop/prova_xapps.py S6Ex30 <execução> ...

Malha aberta: a rede não reage aos pedidos. Serve para conferir as xApps antes de simular, e não como resultado.
"""

import importlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.closed_loop import valores_ric as v
from src.greenran.common import samples_from_closed_loop


class SemEnvio:
    """No lugar da fila RMR: a prova só conta os pedidos."""

    def __init__(self, xapp_id):
        self.xapp_id, self.on_result = xapp_id, None

    def send(self, _proposal):
        return True


def xapps(cenario):
    variantes = v.scale(cenario)[1].get("variantes", {})
    valores = v.values(cenario, "xapps")
    for papel, modulo, nome in v.scenario_xapps(cenario):
        classe = getattr(importlib.import_module(modulo), nome)
        if papel in variantes:
            classe = type(nome, (classe,), {"XAPP_ID": papel,
                                            "DEFAULTS": {**classe.DEFAULTS, **variantes[papel]["params"]}})
        extra = {"neighbors": valores["window"]["neighbors"]} if nome in ("EnergySaver", "LoadBalancer") else {}
        if nome == "EnergySaver":
            extra["hour_of"] = lambda _t: 2                        # madrugada, como na malha nativa
        yield classe(**extra, transport=SemEnvio(classe.XAPP_ID), clock=lambda: 0.0)


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    total, janelas = Counter(), 0
    for run in sys.argv[2:]:
        apps = list(xapps(sys.argv[1]))
        total.update({a.XAPP_ID: 0 for a in apps})
        for linha in (Path(run) / "raw/closed_loop_log.jsonl").read_text(encoding="utf-8").splitlines():
            d = json.loads(linha)
            if d["type"] != "window":
                continue
            janelas += 1
            for app in apps:
                for amostra in samples_from_closed_loop(d["kpm"]).values():
                    app.observe(amostra)
                total[app.XAPP_ID] += len(app.step(now=d["t"]))
    print(f"{janelas} janelas, {sum(total.values())} propostas, {sum(n > 0 for n in total.values())} de {len(total)} xApps")
    for xapp, n in total.items():
        print(f"{xapp:22} {n:5}")


if __name__ == "__main__":
    main()
