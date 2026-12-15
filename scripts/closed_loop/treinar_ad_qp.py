#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Treino do AD e do QP originais do O-RAN SC com as execuções de aquecimento do ns-3 (docs/12 §10.18).

O treino é o do próprio código de cada repositório, sem alteração: ``ad_train.ModelTraining`` (Isolation Forest com
busca aleatória escolhida pelo F1) e ``qptrain.train`` (VAR por célula). O que este script faz é só o papel do
InfluxDB: entrega ao código original os dados de aquecimento (``adqp_dados``), com os nomes de coluna da Viavi.

- AD: treino com as sementes de treino, validação (rótulo da regra D3) com a semente de validação;
- QP: um modelo por célula com as linhas de célula de todas as sementes de aquecimento. Com ``pdcpBytesUl`` constante
  (cenários só de descida), o código original pode falhar ao ajustar o VAR; a falha fica registrada e, sem modelo,
  a predição original usa o último valor (``prediction.forecast``).

Roda no venv ``~/.venvs/oransc-aiml`` (Python 3.11, pandas 1.5.3, as versões da época dos Dockerfiles), com o diretório
de saída como diretório de trabalho, porque os originais gravam em ``src/model``, ``src/num_params``, ``src/scale`` e
``src/<célula>``. Grava ``manifest.json`` com os sha256 dos modelos, dos dados e dos arquivos originais usados.

Uso: python treinar_ad_qp.py --runs <execuções de aquecimento...> --valid-seed 16805 --out experiments/training/ad_qp
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adqp_dados as dados  # noqa: E402

ORIG = Path(os.environ.get("XAPPS_ORIGINAIS", os.path.expanduser("~/xapps-originais")))
SEARCH_SEED = 16800


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class AdDatabase:
    """Papel do InfluxDB para o ``ad_train.ModelTraining`` original: ``read_data(train=True)`` e ``read_data(valid=True)``
    entregam as linhas de UE de aquecimento; os nomes das colunas vêm do ``ad_config.ini`` original."""

    def __init__(self, train_df, valid_df):
        import configparser
        cfg = configparser.ConfigParser()
        cfg.read("src/ad_config.ini")
        f = cfg["features"]
        self.thpt, self.rsrp, self.rsrq, self.rssinr = f["thpt"], f["rsrp"], f["rsrq"], f["rssinr"]
        self.prb, self.ue, self.anomaly = f["prb_usage"], f["ue"], f["anomaly"]
        self.meas = cfg["influxdb"]["measurement"]
        self._train, self._valid = train_df, valid_df
        self.data = None

    def read_data(self, train=False, valid=False, limit=False):
        if train:
            self.data = self._train.drop(columns=[self.anomaly]).copy()
        elif valid:
            self.data = self._valid.copy()
        else:
            self.data = self._valid.copy()


class QpDatabase:
    """Papel do InfluxDB para o ``qptrain.train`` original: ``read_data(cellid=..., limit=...)``."""

    def __init__(self, cells_df):
        import configparser
        cfg = configparser.ConfigParser()
        cfg.read("src/qp_config.ini")
        f = cfg["features"]
        self.thptparam = [f["thptUL"], f["thptDL"]]
        self.nbcells, self.servcell, self.ue, self.cid = f["nbcells"], f["servcell"], f["ue"], f["cid"]
        self._cells = cells_df
        self.data = None

    def read_data(self, cellid=False, ueid=False, limit=False):
        df = self._cells[self._cells[self.cid] == cellid] if cellid else self._cells
        self.data = df.tail(int(limit)).copy() if limit else df.copy()


def frame(rows, columns, index_col="measTimeStampRf"):
    """Linhas no formato que o InfluxDB entregaria: índice de tempo, colunas da Viavi. Colunas sem nenhum valor (a
    segunda vizinha num cenário de duas células) saem, e linhas incompletas também: o conjunto da Viavi não tem
    lacunas, e o ``dropna()`` do código original zeraria as linhas por causa de uma coluna vazia."""
    import pandas as pd
    df = pd.DataFrame(rows, columns=columns)
    df.index = pd.to_datetime(df[index_col])
    return df.drop(columns=[index_col]).dropna(axis=1, how="all").dropna(axis=0)


def train_ad(ue_rows, valid_seed, out: Path) -> dict:
    import pandas as pd  # noqa: F401
    work = out / "ad"
    (work / "src").mkdir(parents=True, exist_ok=True)
    shutil.copy(ORIG / "ric-app-ad" / "src" / "ad_config.ini", work / "src" / "ad_config.ini")
    sys.path.insert(0, str(ORIG / "ric-app-ad" / "src"))
    cols = [c for c in dados.UE_COLUMNS]
    tr = [r for r in ue_rows if not r["run"].endswith(f"seed{valid_seed}")]
    va = [r for r in ue_rows if r["run"].endswith(f"seed{valid_seed}")]
    # rótulo de validação (docs/12 §10.24): o real (degradação controlada do ns-3 ou célula desligada pelo
    # fault_injector) quando houver linhas suficientes; senão, a regra D3
    va_real = [r for r in va if r.get("label_src") == "real"]
    valid_label = "real" if len(va_real) >= 300 else "D3"
    if valid_label == "real":
        va = va_real
    train_df, valid_df = frame(tr, cols), frame(va, cols)
    common = [c for c in train_df.columns if c in valid_df.columns]
    train_df, valid_df = train_df[common], valid_df[common]
    if len(train_df) < 1000 or len(valid_df) < 300:
        # o ModelTraining original esperaria para sempre (sleep de 120 s e 60 s) por mais dados
        raise SystemExit(f"dados insuficientes para o AD: treino {len(train_df)} (mínimo 1000), "
                         f"validação {len(valid_df)} (mínimo 300)")
    cwd = os.getcwd()
    os.chdir(work)
    try:
        import numpy as np
        # o RandomizedSearchCV original não fixa random_state e sorteia com o gerador global do numpy; a semente
        # fixada aqui torna o treino reprodutível sem mudar o código original
        np.random.seed(SEARCH_SEED)
        from ad_train import ModelTraining
        db = AdDatabase(train_df, valid_df)
        mt = ModelTraining(db)
        mt.train()
        import joblib
        model = joblib.load("src/model")
        f1 = mt.validate(model, mt.test_data)        # a mesma métrica que o original usa para escolher o modelo
        pred = model.predict(mt.test_data.values)
    finally:
        os.chdir(cwd)
    num = list(joblib.load(work / "src" / "num_params"))
    params = model.get_params()
    return {"train_rows": len(train_df), "valid_rows": len(valid_df), "valid_label": valid_label,
            "valid_anomaly_rate": round(float(mt.actual.mean()), 4),
            "valid_predicted_anomaly_rate": round(float((pred == -1).mean()), 4),
            "valid_f1_macro": round(float(f1), 4), "search_seed": SEARCH_SEED,
            "model_params": {k: (float(params[k]) if k == "contamination" else params[k])
                             for k in ("contamination", "n_estimators", "max_samples")},
            "features": num, "files": {f: sha256(work / "src" / f) for f in ("model", "num_params", "scale")}}


def train_qp(cell_rows, out: Path) -> dict:
    work = out / "qp"
    (work / "src").mkdir(parents=True, exist_ok=True)
    shutil.copy(ORIG / "ric-app-qp" / "src" / "qp_config.ini", work / "src" / "qp_config.ini")
    sys.path.insert(0, str(ORIG / "ric-app-qp" / "src"))
    df = frame(cell_rows, dados.CELL_COLUMNS)
    cwd = os.getcwd()
    os.chdir(work)
    result = {}
    try:
        import qptrain
        db = QpDatabase(df)
        for cid in sorted(df[db.cid].unique()):
            try:
                qptrain.train(db, cid)
                f = work / "src" / cid.replace("/", "")
                result[cid] = {"model": f.exists(), "sha256": sha256(f) if f.exists() else None}
            except Exception as exc:     # falha do código original com os dados: registrada, sem modelo
                result[cid] = {"model": False, "error": f"{type(exc).__name__}: {exc}",
                               "trace": traceback.format_exc(limit=3)}
    finally:
        os.chdir(cwd)
    return {"cells": result, "rows": len(cell_rows)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--valid-seed", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    runs = [Path(r) for r in a.runs]
    ue_rows, cell_rows = dados.extract(runs)
    dados.write_csv(ue_rows, dados.UE_COLUMNS, a.out / "dados" / "ue_reports.csv")
    dados.write_csv(cell_rows, dados.CELL_COLUMNS, a.out / "dados" / "cell_reports.csv")
    import pandas, sklearn, statsmodels  # noqa: E401
    man = {"runs": [r.name for r in runs], "run_manifest_sha256": {r.name: sha256(r / "execution_manifest.json") for r in runs},
           "valid_seed": a.valid_seed, "python": sys.version.split()[0],
           "versions": {"pandas": pandas.__version__, "scikit-learn": sklearn.__version__, "statsmodels": statsmodels.__version__},
           "originals": {name: {"commit": os.popen(f"git -C {ORIG / name} rev-parse HEAD").read().strip(),
                                "files": {f: sha256(ORIG / name / "src" / f) for f in files}}
                         for name, files in (("ric-app-ad", ("ad_train.py", "processing.py", "ad_model.py", "ad_config.ini")),
                                             ("ric-app-qp", ("qptrain.py", "prediction.py", "qp_config.ini")))},
           "data_sha256": {f: sha256(a.out / "dados" / f) for f in ("ue_reports.csv", "cell_reports.csv")}}
    man["ad"] = train_ad(ue_rows, a.valid_seed, a.out)
    man["qp"] = train_qp(cell_rows, a.out)
    (a.out / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"ad": {k: man["ad"][k] for k in ("train_rows", "valid_rows", "valid_anomaly_rate",
                                                         "valid_predicted_anomaly_rate", "valid_f1_macro", "model_params")},
                      "qp": {c: v.get("model") for c, v in man["qp"]["cells"].items()}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
