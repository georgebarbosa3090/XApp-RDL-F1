#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
AD derivado: detecção de anomalias com contexto temporal e rótulo real (melhoria sugerida pelo autor; docs/08 §A.7;
relatório "TS, AD e QP"). **Não é o AD original** (``ric-app-ad``), que continua disponível como ``ad_original``.

**Por que.** O AD original (Isolation Forest) olha cada linha isolada; a degradação de um UE é uma queda em relação ao
próprio histórico, que no original só a análise de causa (CAUSE) vê, depois do modelo. Com o aquecimento de
2026-11-25 (docs/08 §10.24) há rótulo real (degradação controlada do ns-3 e célula desligada pelo ``fault_injector``),
o que permite um classificador supervisionado.

**Variáveis** (por UE e janela, das mesmas linhas que o AD original recebe, ``adqp_dados.Rows``): RSRP, RSRQ e SINR da
servidora, satisfação (vazão / oferta), uso de PRB da célula e, para cada uma das quatro primeiras, a variação contra
a média do próprio UE no último segundo (``JANELA_S``).

**Modelo.** ``HistGradientBoostingClassifier`` (``class_weight="balanced"``, ``random_state`` fixo), treinado só nas
linhas com rótulo real; o limiar de decisão é o de maior F1 nas sementes de validação. A saída para o TS tem o formato
da mensagem 30003 do original (``ue-id``, ``time``, ``Degradation``), com a degradação dada pelas variações que caíram
(vazão, RSRP, RSRQ).

Uso: ``python ad_derivado.py treinar --runs <aquecimento...> --valid-seeds 16825 --out experiments/training/ad_derivado``
"""
import argparse
import hashlib
import json
import sys
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adqp_dados as dados  # noqa: E402

BASE = ("RF.serving.RSRP", "RF.serving.RSRQ", "RF.serving.RSSINR", "satisfacao", "RRU.PrbUsedDl")
FEATURES = BASE + ("d_rsrp", "d_rsrq", "d_sinr", "d_satisfacao")
JANELA_S = 1.0
SEED = 16800


class Temporal:
    """Histórico curto por UE e as variáveis de variação contra a média do próprio UE."""

    def __init__(self, window_s: float = 0.2):
        self.n = max(1, int(round(JANELA_S / window_s)))
        self.hist: Dict[str, Deque[Tuple[float, float, float, float]]] = {}

    def row(self, r: Dict[str, Any]) -> Optional[List[float]]:
        if r.get("targetTput") in (None, 0):
            return None
        sat = min(1.0, float(r["DRB.UEThpDl"]) / float(r["targetTput"]))
        cur = (float(r["RF.serving.RSRP"]), float(r["RF.serving.RSRQ"]), float(r["RF.serving.RSSINR"]), sat)
        h = self.hist.setdefault(str(r["ue-id"]), deque(maxlen=self.n))
        mean = tuple(sum(v[i] for v in h) / len(h) for i in range(4)) if h else cur
        h.append(cur)
        return [cur[0], cur[1], cur[2], sat, float(r.get("RRU.PrbUsedDl") or 0.0)] + [cur[i] - mean[i] for i in range(4)]


def degradation(f: Sequence[float]) -> str:
    """Tipo de degradação, no vocabulário do CAUSE original: quedas de vazão, RSRP e RSRQ contra a média do UE."""
    deg = []
    if f[8] < -0.3:
        deg.append("Throughput")
    if f[5] < -15.0 / 2:
        deg.append("RSRP")
    if f[6] < -10.0 / 2:
        deg.append("RSRQ")
    return " ".join(deg) or "Throughput"


def dataset(runs: Sequence[Path]) -> Tuple[List[List[float]], List[int], List[str], List[str]]:
    """Linhas com rótulo real (``label_src == "real"``) das execuções; o histórico usa todas as linhas."""
    X, y, run_of, src = [], [], [], []
    for run in runs:
        header, windows = dados.read_log(run)
        rows = dados.Rows(dict(header.get("hello") or {}, scenario=header.get("scenario")))
        tmp = Temporal(float(windows[0]["kpm"].get("window") or 0.2) if windows else 0.2)
        for w in windows:
            rows.actions(w.get("actions"))
            ue_rows, _ = rows.window(w["kpm"])
            for r in ue_rows:
                f = tmp.row(r)
                if f is None or float(w["t"]) < 1.0:
                    continue
                if r.get("label_src") == "real":
                    X.append(f); y.append(int(r["Viavi.UE.anomalies"])); run_of.append(run.name); src.append("real")
    return X, y, run_of, src


class AdDerivado:
    def __init__(self, bundle: Dict[str, Any]):
        self.model, self.threshold = bundle["model"], float(bundle["threshold"])
        self.temporal = Temporal()

    @classmethod
    def load(cls, path: Path) -> "AdDerivado":
        import joblib
        return cls(joblib.load(path))

    def window(self, ue_rows: Sequence[Dict[str, Any]], t: float) -> List[Dict[str, Any]]:
        """Anomalias da janela no formato da mensagem 30003 do AD original."""
        out = []
        for r in ue_rows:
            f = self.temporal.row(r)
            if f is None:
                continue
            if float(self.model.predict_proba([f])[0][1]) >= self.threshold:
                out.append({"ue-id": str(r["ue-id"]), "time": int(t * 1000), "Degradation": degradation(f)})
        return out


def train(runs: Sequence[Path], valid_seeds: Sequence[str], out: Path) -> Dict[str, Any]:
    import joblib
    import numpy as np
    import sklearn
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import f1_score, precision_score, recall_score
    X, y, run_of, _ = dataset(runs)
    valid = np.asarray([any(r.endswith(f"seed{s}") for s in valid_seeds) for r in run_of])
    X, y = np.asarray(X), np.asarray(y)
    if (~valid).sum() < 1000 or valid.sum() < 300 or y[~valid].sum() < 30 or y[valid].sum() < 10:
        raise SystemExit(f"rótulo real insuficiente: treino {(~valid).sum()} linhas ({y[~valid].sum()} positivas), "
                         f"validação {valid.sum()} ({y[valid].sum()} positivas)")
    model = HistGradientBoostingClassifier(class_weight="balanced", random_state=SEED)
    model.fit(X[~valid], y[~valid])
    pv = model.predict_proba(X[valid])[:, 1]
    grid = np.linspace(0.05, 0.95, 91)
    f1s = [f1_score(y[valid], pv >= g, zero_division=0) for g in grid]
    thr = float(grid[int(np.argmax(f1s))])
    pred = pv >= thr
    out.mkdir(parents=True, exist_ok=True)
    path = out / "ad_derivado.joblib"
    joblib.dump({"model": model, "threshold": thr, "features": list(FEATURES)}, path)
    sha = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()  # noqa: E731
    man = {"schema": "xapp-rdl/ad-derivado/v1", "melhoria": "sugerida pelo autor; não é o AD original",
           "features": list(FEATURES), "model": "HistGradientBoostingClassifier (class_weight=balanced)",
           "random_state": SEED, "sklearn": sklearn.__version__, "threshold": round(thr, 3),
           "runs": [r.name for r in runs], "run_manifest_sha256": {r.name: sha(r / "execution_manifest.json") for r in runs},
           "valid_seeds": list(valid_seeds), "train_rows": int((~valid).sum()), "train_positive": int(y[~valid].sum()),
           "valid_rows": int(valid.sum()), "valid_positive": int(y[valid].sum()),
           "valid_f1": round(float(f1_score(y[valid], pred)), 4),
           "valid_precision": round(float(precision_score(y[valid], pred, zero_division=0)), 4),
           "valid_recall": round(float(recall_score(y[valid], pred)), 4), "model_sha256": sha(path)}
    (out / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False), encoding="utf-8")
    return man


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("treinar")
    t.add_argument("--runs", nargs="+", required=True)
    t.add_argument("--valid-seeds", nargs="+", required=True)
    t.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    man = train([Path(r) for r in a.runs], a.valid_seeds, a.out)
    print(json.dumps({k: v for k, v in man.items() if k.startswith(("valid_", "train_", "threshold"))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
