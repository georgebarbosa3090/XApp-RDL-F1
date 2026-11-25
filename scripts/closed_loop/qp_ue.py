#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
QP por UE: melhoria sugerida pelo autor (2026-11-24) para a previsão que o Traffic Steering original consome
(docs/20 §6; docs/16 §10.22).

**Problema.** A documentação do QP original (``ric-app-qp``, overview) promete, para cada UE pedido, a previsão da
vazão de descida e de subida em cada célula. O código prevê a série de bytes PDCP da **célula inteira** (VAR sobre
``pdcpBytesUl``/``pdcpBytesDl`` das ``CellReports``), igual para qualquer UE. O TS original escolhe a célula com a
maior previsão de descida (``ts_xapp.cpp``); com a previsão da célula, escolhe a célula mais carregada. Na campanha
``cl_s9s15``, 71 % dos handovers do TS foram para célula com RSRP pior que a de origem, e 13 % dos handovers do N12 e
do B3 perderam a conexão em até 3 s. Nenhuma página oficial lida registra essa limitação.

**Melhoria.** Uma regressão da vazão de descida do UE a partir do que o UE e a célula medem: RSRP e RSRQ do UE na
célula, carga (uso de PRB) e número de UEs da célula, e a taxa oferecida ao UE (a vazão não passa da demanda). O
treino usa as amostras de cada UE na célula servidora; a previsão aplica o mesmo modelo às células vizinhas, com o
RSRP e o RSRQ que o UE mede nelas. A saída tem o formato do QP original (``{ue: {célula: [DL, UL]}}``, em kb/s), já
na ordem que o TS lê; o UL fica 0 (os cenários só têm descida). O TS e o AD continuam os originais, sem alteração.

Modelo: ``HistGradientBoostingRegressor`` do scikit-learn com restrições monotônicas (a vazão sobe com RSRP, RSRQ e
oferta e cai com a carga e o número de UEs da célula) e ``random_state`` fixo. Treino com duas fontes:
(a) o UE na célula servidora, vazão da janela; (b) cada handover aplicado no aquecimento, com as características da
célula de **destino** no instante da decisão e a vazão média do UE no segundo seguinte (0 se perdeu a conexão). A
primeira versão (só a, sem restrições) extrapolava: com RSRP muito abaixo do visto na servidora, previa pela carga e
pela oferta, e os handovers que ela pediria no ``cl_s9s15`` perdiam a conexão em 37 % dos casos (docs/20 §6). Roda no
venv dos originais (Python 3.11).

Uso (treino): ``python qp_ue.py treinar --runs <aquecimento...> --valid-seed 16805 --out experiments/training/qp_ue``
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

FEATURES = ("rsrp_dbm", "rsrq_db", "carga", "ues_celula", "oferta_mbps")
SEED = 16800


def _cells(kpm: Dict[str, Any]) -> Dict[int, Dict[str, Any]]:
    return {int(c["cell_id"]): c for c in kpm.get("cells", [])}


def features(ue: Dict[str, Any], cell: Dict[str, Any], offered: float) -> Optional[List[float]]:
    """Características do UE numa célula (servidora ou vizinha), do KPM da janela."""
    cid = str(int(cell["cell_id"]))
    rsrp = (ue.get("rsrp_dbm") or {}).get(cid)
    rsrq = (ue.get("rsrq_db") or {}).get(cid)
    if rsrp is None or rsrq is None:
        return None
    return [float(rsrp), float(rsrq), float(cell.get("prb_util") or 0.0), float(cell.get("n_ues") or 0), float(offered)]


def samples(hello: Dict[str, Any], windows: Sequence[Dict[str, Any]], min_t: float = 1.0) -> Tuple[List[List[float]], List[float]]:
    """Amostras de treino: o UE na célula servidora e a vazão de descida medida na janela (Mb/s)."""
    offered = {str(k): float(v) for k, v in (hello.get("ue_offered_mbps") or {}).items()}
    X, y = [], []
    for w in windows:
        kpm = w["kpm"]
        if float(kpm["t"]) < min_t:
            continue
        cells = _cells(kpm)
        for u in kpm.get("ues", []):
            if not u.get("connected") or u.get("cell_id") is None or str(u["ue"]) not in offered:
                continue
            cell = cells.get(int(u["cell_id"]))
            f = features(u, cell, offered[str(u["ue"])]) if cell else None
            if f is not None and u.get("thp_mbps") is not None:
                X.append(f)
                y.append(float(u["thp_mbps"]))
    return X, y


def handover_samples(hello: Dict[str, Any], windows: Sequence[Dict[str, Any]]) -> Tuple[List[List[float]], List[float]]:
    """Amostras de handover: características da célula de destino no instante da decisão e vazão média do UE no
    segundo seguinte (0 se o UE perde a conexão nesse segundo)."""
    offered = {str(k): float(v) for k, v in (hello.get("ue_offered_mbps") or {}).items()}
    cell_of_gnb = {int(g["gnb"]): int(g["cell_id"]) for g in hello.get("gnbs", [])}
    by_t = {round(float(w["t"]), 1): w for w in windows}
    X, y = [], []
    for w in windows:
        t = round(float(w["t"]), 1)
        for a in w.get("actions") or []:
            if a.get("parameter") != "HANDOVER" or int(a.get("ue", -1)) < 0 or str(a["ue"]) not in offered:
                continue
            uid = str(a["ue"])
            kpm = w["kpm"]
            ue = next((u for u in kpm.get("ues", []) if str(u.get("ue")) == uid and u.get("connected")), None)
            dst = _cells(kpm).get(cell_of_gnb.get(int(round(float(a["value"])))))
            f = features(ue, dst, offered[uid]) if ue and dst else None
            if f is None:
                continue
            after = []
            for k in range(1, 6):
                nxt = by_t.get(round(t + 0.2 * k, 1))
                u2 = next((u for u in (nxt or {}).get("kpm", {}).get("ues", []) if str(u.get("ue")) == uid), None)
                if u2 is not None:
                    after.append(float(u2.get("thp_mbps") or 0.0) if u2.get("connected") else 0.0)
            if after:
                X.append(f)
                y.append(sum(after) / len(after))
    return X, y


def read_run(run: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    header, windows = {}, []
    for line in open(run / "raw" / "closed_loop_log.jsonl", encoding="utf-8"):
        j = json.loads(line)
        if j.get("type") == "header":
            header = j
        elif j.get("type") == "window":
            windows.append(j)
    return header.get("hello") or {}, windows


class QpUe:
    """Modelo treinado e a previsão no formato do QP original."""

    def __init__(self, model, offered: Optional[Dict[str, float]] = None):
        self.model = model
        self.offered = {str(k): float(v) for k, v in (offered or {}).items()}

    @classmethod
    def load(cls, path: Path) -> "QpUe":
        import joblib
        return cls(joblib.load(path))

    def predict(self, kpm: Dict[str, Any], ue_id: str) -> Dict[str, List[int]]:
        """``{célula: [DL, UL]}`` em kb/s, servidora primeiro (o TS assume que a primeira é a servidora)."""
        ue = next((u for u in kpm.get("ues", []) if str(u.get("ue")) == str(ue_id) and u.get("connected")), None)
        if ue is None or str(ue_id) not in self.offered:
            return {}
        cells = _cells(kpm)
        serv = int(ue["cell_id"])
        order = [serv] + sorted(c for c in cells if c != serv)
        out: Dict[str, List[int]] = {}
        for cid in order:
            f = features(ue, cells[cid], self.offered[str(ue_id)]) if cid in cells else None
            if f is None:
                continue
            thp = min(max(float(self.model.predict([f])[0]), 0.0), self.offered[str(ue_id)])
            out[str(cid)] = [int(round(thp * 1000.0)), 0]
        return out


def train(runs: Sequence[Path], valid_seed: str, out: Path) -> Dict[str, Any]:
    import joblib
    import numpy as np
    import sklearn
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.metrics import mean_absolute_error, r2_score
    Xtr, ytr, Xva, yva = [], [], [], []
    hXtr, hytr, hXva, hyva = [], [], [], []
    for run in runs:
        hello, windows = read_run(run)
        X, y = samples(hello, windows)
        hX, hy = handover_samples(hello, windows)
        valid = run.name.endswith(f"seed{valid_seed}")
        (Xva if valid else Xtr).extend(X); (yva if valid else ytr).extend(y)
        (hXva if valid else hXtr).extend(hX); (hyva if valid else hytr).extend(hy)
    if len(Xtr) < 1000 or len(Xva) < 300:
        raise SystemExit(f"dados insuficientes: treino {len(Xtr)}, validação {len(Xva)}")
    # monotonicidade na ordem de FEATURES: RSRP +, RSRQ +, carga −, UEs −, oferta +
    model = HistGradientBoostingRegressor(monotonic_cst=[1, 1, -1, -1, 1], random_state=SEED)
    # as amostras de handover são poucas perto das da servidora: peso para pesarem tanto quanto elas no total
    w_ho = max(1.0, len(Xtr) / max(1, len(hXtr)))
    model.fit(np.asarray(Xtr + hXtr), np.asarray(ytr + hytr),
              sample_weight=np.asarray([1.0] * len(Xtr) + [w_ho] * len(hXtr)))
    pred = model.predict(np.asarray(Xva))
    hpred = model.predict(np.asarray(hXva)) if hXva else []
    out.mkdir(parents=True, exist_ok=True)
    path = out / "qp_ue.joblib"
    joblib.dump(model, path)
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
    man = {"schema": "xapp-rdl/qp-ue/v1", "melhoria": "sugerida pelo autor (2026-11-24); não é o QP original",
           "features": list(FEATURES), "model": "HistGradientBoostingRegressor", "monotonic_cst": [1, 1, -1, -1, 1],
           "random_state": SEED,
           "handover_samples": {"train": len(hXtr), "valid": len(hXva), "weight": round(w_ho, 3)},
           "valid_handover_mae_mbps": round(float(mean_absolute_error(hyva, hpred)), 4) if hXva else None,
           "sklearn": sklearn.__version__, "runs": [r.name for r in runs],
           "run_manifest_sha256": {r.name: sha(r / "execution_manifest.json") for r in runs},
           "valid_seed": valid_seed, "train_samples": len(Xtr), "valid_samples": len(Xva),
           "valid_mae_mbps": round(float(mean_absolute_error(yva, pred)), 4),
           "valid_r2": round(float(r2_score(yva, pred)), 4),
           "model_sha256": sha(path)}
    (out / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False), encoding="utf-8")
    return man


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("treinar")
    t.add_argument("--runs", nargs="+", required=True)
    t.add_argument("--valid-seed", required=True)
    t.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    man = train([Path(r) for r in a.runs], a.valid_seed, a.out)
    print(json.dumps({k: man[k] for k in ("train_samples", "valid_samples", "valid_mae_mbps", "valid_r2",
                                          "handover_samples", "valid_handover_mae_mbps")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
