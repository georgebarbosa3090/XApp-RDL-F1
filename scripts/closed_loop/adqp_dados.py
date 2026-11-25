# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Dados do AD e do QP originais do O-RAN SC a partir do KPM da malha fechada do ns-3 (docs/16 §10.18).

O AD (``ric-app-ad``) e o QP (``ric-app-qp``) leem relatórios de UE e de célula de um InfluxDB, com as colunas do
conjunto da Viavi que acompanha cada repositório (``ue.csv``, ``cells.csv``). Este módulo monta essas linhas a partir
de ``raw/closed_loop_log.jsonl``, com os mesmos nomes de coluna, para o treino (execuções de aquecimento) e para a
execução (uma janela por vez). Só biblioteca padrão: roda no venv da malha (Python 3.12) e no do AD/QP (3.11).

Mapeamento (o que o ns-3 mede -> coluna da Viavi):
- ``RF.serving.RSRP``, ``RF.serving.RSRQ``: RSRP e RSRQ da célula servidora (trace ReportUeMeasurements);
- ``RF.serving.RSSINR``: SINR médio da janela (DlDataSinr); das vizinhas o ns-3 não mede SINR, e a coluna fica de fora;
- ``rsrp_nb<i>``, ``rsrq_nb<i>``, ``nbCellIdentity_<i>``: vizinhas medidas, em ordem de RSRP (o AD as descarta no
  pré-processamento; o QP usa ``nbCell`` para saber as células do UE);
- ``x``, ``y``: posição do UE;
- ``RRU.PrbUsedDl``: uso de PRB da célula servidora, em %;
- ``DRB.UEThpDl``: vazão do UE dividida por 1024, porque o pré-processamento do AD a multiplica por 1024
  (``convert_gb_to_mb``) e a escala volta a Mb/s;
- ``targetTput``: taxa oferecida pela aplicação, na mesma escala (o AD a descarta);
- ``Viavi.UE.anomalies``: rótulo de validação. O ns-3 não tem rótulo de anomalia; vale a regra D3 do autor (vazão média
  do UE em 1 s abaixo de 50 % da taxa oferecida), a mesma do AD emulado. Só a escolha do modelo pelo F1 usa o rótulo;
- célula (QP): ``pdcpBytesDl`` = bytes entregues na janela (vazão × janela / 8); ``pdcpBytesUl`` = 0, porque os
  cenários só têm tráfego de descida.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)   # instante de referência para o tempo simulado
UE_COLUMNS = ["du-id", "measTimeStampRf", "nrCellIdentity", "RRU.PrbUsedDl", "targetTput", "DRB.UEThpDl", "x", "y",
              "RF.serving.RSRP", "RF.serving.RSRQ", "RF.serving.RSSINR", "nbCellIdentity_0", "rsrp_nb0", "rsrq_nb0",
              "nbCellIdentity_1", "rsrp_nb1", "rsrq_nb1", "Viavi.UE.anomalies", "ue-id"]
CELL_COLUMNS = ["du-id", "measTimeStampRf", "nrCellIdentity", "throughput", "x", "y", "pdcpBytesUl", "pdcpBytesDl"]
AD_WINDOW_S = 1.0          # regra D3: janela da média
AD_FRAC = 0.5              # regra D3: fração da taxa oferecida


def cell_name(cell_id: int, scenario: Optional[str] = None) -> str:
    """Identificador da célula para o AD e o QP. Com o cenário (``c1/S13``, no formato ``célula/banda`` do exemplo
    do QP, como ``c6/B2``), células de cenários diferentes não compartilham o modelo VAR do QP (um por célula; docs/16
    §10.24); sem o cenário, ``c1``."""
    return f"c{int(cell_id)}" + (f"/{scenario}" if scenario else "")


def timestamp(t: float) -> str:
    return (EPOCH + timedelta(seconds=float(t))).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]


def read_log(run: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    header, windows = {}, []
    with open(Path(run) / "raw" / "closed_loop_log.jsonl", encoding="utf-8") as f:
        for line in f:
            j = json.loads(line)
            if j.get("type") == "header":
                header = j
            elif j.get("type") == "window":
                windows.append(j)
    return header, windows


class Rows:
    """Monta as linhas de UE e de célula janela a janela (treino e execução usam o mesmo código)."""

    def __init__(self, hello: Dict[str, Any]):
        self.offered = {str(k): float(v) for k, v in (hello.get("ue_offered_mbps") or {}).items()}
        self.gnb_of_cell = {int(g["cell_id"]): int(g["gnb"]) for g in hello.get("gnbs", [])}
        self.scenario = hello.get("scenario")
        self.hist: Dict[str, List[float]] = {}
        self.faulted: set = set()     # gNBs desligados pelo fault_injector (rótulo real; docs/16 §10.24)

    def actions(self, applied: List[Dict[str, Any]]) -> None:
        """Ações aplicadas na janela: o desligamento de célula pelo fault_injector marca os UEs da célula como
        anômalos até ela voltar (rótulo real, no lugar da regra D3)."""
        for a in applied or []:
            if a.get("xapp_id") == "fault_injector" and a.get("parameter") == "CELL_STATE":
                (self.faulted.add if float(a.get("value", 1)) == 0.0 else self.faulted.discard)(int(a["gnb"]))

    def window(self, kpm: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        t, w = float(kpm["t"]), float(kpm.get("window") or 0.2)
        ts = timestamp(t)
        cells = {int(c["cell_id"]): c for c in kpm.get("cells", [])}
        ue_rows = []
        n_hist = max(1, int(round(AD_WINDOW_S / w)))
        for u in kpm.get("ues", []):
            if not u.get("connected") or u.get("cell_id") is None:
                continue
            uid, serv = str(u["ue"]), int(u["cell_id"])
            rsrp = {int(c): float(v) for c, v in (u.get("rsrp_dbm") or {}).items() if v is not None}
            rsrq = {int(c): float(v) for c, v in (u.get("rsrq_db") or {}).items() if v is not None}
            if serv not in rsrp or serv not in rsrq or u.get("sinr_db") is None:
                continue
            thp = float(u.get("thp_mbps") or 0.0)
            hist = self.hist.setdefault(uid, [])
            hist.append(thp)
            del hist[:-n_hist]
            offered = self.offered.get(uid)
            # rótulo: real quando o ns-3 o dá (degradação controlada, gt_degraded) ou quando a célula do UE foi
            # desligada pelo fault_injector; senão, a regra D3 (docs/16 §10.18 e §10.24)
            gnb = int(u.get("gnb", self.gnb_of_cell.get(serv, -1)))
            if "gt_degraded" in u or gnb in self.faulted:
                label, label_src = int(bool(u.get("gt_degraded")) or gnb in self.faulted), "real"
            else:
                label = int(bool(offered) and len(hist) == n_hist and sum(hist) / n_hist < AD_FRAC * offered)
                label_src = "D3"
            nb = sorted((c for c in rsrp if c != serv), key=lambda c: -rsrp[c])
            pos = u.get("pos") or [None, None]
            cell = cells.get(serv, {})
            row = {"du-id": 1000 + int(u.get("gnb", self.gnb_of_cell.get(serv, 0))), "measTimeStampRf": ts,
                   "nrCellIdentity": cell_name(serv, self.scenario),
                   "RRU.PrbUsedDl": None if cell.get("prb_util") is None else round(100.0 * float(cell["prb_util"]), 3),
                   "targetTput": None if offered is None else offered / 1024.0, "DRB.UEThpDl": thp / 1024.0,
                   "x": pos[0], "y": pos[1], "RF.serving.RSRP": rsrp[serv], "RF.serving.RSRQ": rsrq[serv],
                   "RF.serving.RSSINR": float(u["sinr_db"]), "Viavi.UE.anomalies": label, "ue-id": uid,
                   "label_src": label_src}
            for i in range(2):
                c = nb[i] if i < len(nb) else None
                row[f"nbCellIdentity_{i}"] = None if c is None else cell_name(c, self.scenario)
                row[f"rsrp_nb{i}"] = None if c is None else rsrp[c]
                row[f"rsrq_nb{i}"] = None if c is None else rsrq.get(c)
            ue_rows.append(row)
        cell_rows = [{"du-id": 1000 + int(c["gnb"]), "measTimeStampRf": ts, "nrCellIdentity": cell_name(cid, self.scenario),
                      "throughput": float(c.get("thp_mbps") or 0.0), "x": 0.0, "y": 0.0,
                      # subida do aquecimento (docs/16 §10.24); sem ela, 0 (cenários só de descida)
                      "pdcpBytesUl": round(float(c.get("thp_ul_mbps") or 0.0) * 1e6 * w / 8.0, 1),
                      "pdcpBytesDl": round(float(c.get("thp_mbps") or 0.0) * 1e6 * w / 8.0, 1)}
                     for cid, c in sorted(cells.items())]
        return ue_rows, cell_rows


def extract(runs: Iterable[Path], min_t: float = 1.0) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Linhas de UE e de célula de várias execuções (a partir de min_t, quando já há tráfego)."""
    ues, cells = [], []
    for run in runs:
        header, windows = read_log(run)
        rows = Rows(dict(header.get("hello") or {}, scenario=header.get("scenario")))
        for w in windows:
            rows.actions(w.get("actions"))
            u, c = rows.window(w["kpm"])
            if float(w["t"]) >= min_t:
                ues += [dict(r, run=Path(run).name) for r in u]
                cells += [dict(r, run=Path(run).name) for r in c]
    return ues, cells


def write_csv(rows: List[Dict[str, Any]], columns: List[str], path: Path) -> None:
    import csv
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns + ["run"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def neighbors_of(row: Dict[str, Any]) -> List[str]:
    return [row[k] for k in ("nbCellIdentity_0", "nbCellIdentity_1") if row.get(k)]


def first(xs: Optional[List[Any]]) -> Any:
    return xs[0] if xs else None
