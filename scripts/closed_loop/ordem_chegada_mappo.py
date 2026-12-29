#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""A ordem em que as propostas chegam muda a decisão da RDL hierárquica? (exploratório, docs/preregistros/23)

    python scripts/closed_loop/ordem_chegada_mappo.py [--json saida.json] <execução N12> ...

Refaz as decisões gravadas duas vezes: com a ordem real e com as xApps chegando na ordem inversa. As propostas, as
medidas e as políticas A1 são as mesmas. O controle é a RDL-N1 (B3) sobre as mesmas propostas. Uma janela muda quando
o conjunto de pedidos aceitos é outro; dali em diante a rede teria sido outra, e só a primeira diferença é exata.
Precisa do DBaaS (DBAAS_SERVICE_HOST e DBAAS_SERVICE_PORT) e da Fase 2 (RDL_F2_ROOT).
"""
import argparse
import json
import shutil
import sys
import tempfile
from collections import defaultdict
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def inverte(propostas):
    """As mesmas propostas com as xApps na ordem inversa; dentro de cada xApp, a ordem fica."""
    por_xapp = defaultdict(list)
    for p in propostas:
        por_xapp[p["xapp_id"]].append(p)
    return [{**p, "arrival": i} for i, p in enumerate((p for x in reversed(por_xapp) for p in por_xapp[x]), 1)]


def copia_invertida(run, pasta):
    raw = Path(pasta) / run.name / "raw"
    raw.mkdir(parents=True)
    shutil.copy(run / "raw/cenario_resolvido.json", raw)
    linhas = [json.loads(x) for x in (run / "raw/closed_loop_log.jsonl").read_text(encoding="utf-8").splitlines()]
    for e in linhas:
        if e["type"] == "window":
            e["proposals"] = inverte(e["proposals"])
    (raw / "closed_loop_log.jsonl").write_text("".join(json.dumps(e) + "\n" for e in linhas), encoding="utf-8")
    return raw.parent


def compara(run, braco):
    from scripts.closed_loop.refazer_b3l import refaz
    from scripts.closed_loop.refazer_mappo import refaz_com
    run = Path(run)
    with tempfile.TemporaryDirectory() as pasta:
        outra = copia_invertida(run, pasta)
        janelas, real = refaz_com(run, {}) if braco == "N12" else refaz(run, None)
        _, inversa = refaz_com(outra, {}) if braco == "N12" else refaz(outra, None)
    pedido = {p["id"]: [p["xapp_id"], p["gnb"], p["parameter"], round(p["value"], 2)] for j in janelas for p in j["proposals"]}
    aceitos = [[sorted(pedido[i] for i in x[0]) for x in lado] for lado in (real, inversa)]
    muda = [i for i, (a, b) in enumerate(zip(*aceitos)) if a != b]
    out = {"execucao": run.name, "braco": braco, "janelas_com_proposta": sum(bool(j["proposals"]) for j in janelas),
           "janelas_com_outra_decisao": len(muda)}
    if muda:
        i = muda[0]
        out["primeira"] = {"t_s": janelas[i]["t"], "ordem_real": aceitos[0][i], "ordem_inversa": aceitos[1][i]}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("execucoes", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--processos", type=int, default=6)
    a = ap.parse_args()
    with get_context("spawn").Pool(a.processos) as p:
        linhas = p.starmap(compara, [(r, b) for b in ("N12", "B3") for r in sorted(set(a.execucoes))], chunksize=1)
    resumo = {b: {k: sum(r[k] for r in linhas if r["braco"] == b) for k in ("janelas_com_proposta", "janelas_com_outra_decisao")}
              for b in ("N12", "B3")}
    if a.json:
        Path(a.json).write_text(json.dumps({"resumo": resumo, "execucoes": linhas}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(resumo, indent=1))


if __name__ == "__main__":
    main()
