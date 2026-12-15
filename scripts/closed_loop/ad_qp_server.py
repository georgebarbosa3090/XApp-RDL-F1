#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
AD e QP originais do O-RAN SC na malha fechada (docs/08 §10.18): processo auxiliar do driver do Traffic Steering.

A decisão é a do código original: ``ad_model.modelling`` (modelo treinado no aquecimento) e ``ad_model.CAUSE`` para o
AD; ``prediction.forecast`` (VAR por célula, ou o último valor quando não há modelo) para o QP. Este processo faz
o que o RIC e o InfluxDB fariam: guarda os relatórios de UE e de célula de cada janela (``adqp_dados.Rows``) e
repete o fluxo dos ``main.py`` originais, que não podem ser importados aqui porque dependem do ricxappframe:
- AD (``main.predict``): relatórios dos últimos 1600 ms, ``dropna``, ``modelling.predict``; com anomalia, ``CAUSE.cause``
  com limiar de 70 % (o padrão de ``load_model``); vão ao TS só as linhas com ``Anomaly == 1``, com
  ``[ue-id, time, Degradation]``;
- QP (``main.predict``): para cada UE pedido, as células servidora e vizinhas do último relatório e, para cada célula,
  ``forecast`` sobre os últimos 101 relatórios de célula; a resposta é ``{ue: {célula: [UL, DL]}}``, como no original.

Protocolo (uma linha JSON por mensagem, stdin/stdout): ``{"op": "hello", "hello": {...}}``,
``{"op": "window", "kpm": {...}}`` -> ``{"anomalies": [...]}`` e ``{"op": "predict", "ues": [...]}`` -> ``{"pred": {...}}``.
Roda no venv ``~/.venvs/oransc-aiml``. Uso: ``python ad_qp_server.py --models experiments/training/ad_qp``.
"""
import argparse
import json
import os
import re
import sys
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adqp_dados as dados  # noqa: E402

ORIG = Path(os.environ.get("XAPPS_ORIGINAIS", os.path.expanduser("~/xapps-originais")))
AD_RECENT_S, CAUSE_HISTORY_S, QP_ROWS, THRESHOLD = 1.6, 20.0, 101, 70


class Store:
    """Os relatórios de UE e de célula recentes, no papel do InfluxDB (consultas do AD e do QP originais)."""

    def __init__(self, ad_cfg, qp_cfg):
        self.ue_rows = deque()
        self.cell_rows = {}
        self.t = 0.0
        self.thpt, self.rsrp, self.rsrq = ad_cfg["thpt"], ad_cfg["rsrp"], ad_cfg["rsrq"]
        self.ue, self.meas = ad_cfg["ue"], ad_cfg["meas"]
        self.thptparam, self.cid = qp_cfg["thptparam"], qp_cfg["cid"]

    def add(self, t, ue_rows, cell_rows):
        self.t = t
        for r in ue_rows:
            self.ue_rows.append((t, r))
        while self.ue_rows and self.ue_rows[0][0] < t - CAUSE_HISTORY_S:
            self.ue_rows.popleft()
        for r in cell_rows:
            q = self.cell_rows.setdefault(r["nrCellIdentity"], deque(maxlen=QP_ROWS))
            q.append(r)

    def frame(self, rows):
        import pandas as pd
        df = pd.DataFrame([r for _, r in rows], columns=dados.UE_COLUMNS)
        if df.empty:
            return None
        df.index = pd.to_datetime(df["measTimeStampRf"])
        return df.drop(columns=["measTimeStampRf"]).dropna(axis=1, how="all")

    def recent(self):
        return self.frame([(t, r) for t, r in self.ue_rows if t > self.t - AD_RECENT_S])

    def query(self, query):
        """Só a consulta do ``CAUSE.cause`` original: relatórios de um UE nos últimos 20 s."""
        ue = re.search(r"= '([^']*)'", query).group(1)
        df = self.frame([(t, r) for t, r in self.ue_rows if r["ue-id"] == ue])
        return {self.meas: df} if df is not None else False

    def last_ue(self, ue):
        for t, r in reversed(self.ue_rows):
            if r["ue-id"] == ue:
                return r
        return None

    def cell_frame(self, cid):
        import pandas as pd
        rows = list(self.cell_rows.get(cid, []))
        if not rows:
            return None
        df = pd.DataFrame(rows, columns=dados.CELL_COLUMNS)
        df.index = pd.to_datetime(df["measTimeStampRf"])
        return df[self.thptparam]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", type=Path, required=True)
    ap.add_argument("--ad-derivado", type=Path, default=None,
                    help="modelo do AD derivado (melhoria sugerida pelo autor; ad_derivado.py, docs/08 §A.7)")
    ap.add_argument("--qp-ue", type=Path, default=None,
                    help="modelo do QP por UE (melhoria sugerida pelo autor; qp_ue.py, docs/08 §A.6)")
    a = ap.parse_args()
    models = a.models.resolve()
    import configparser
    cfg = configparser.ConfigParser()
    cfg.read(models / "ad" / "src" / "ad_config.ini")
    ad_cfg = {"thpt": cfg["features"]["thpt"], "rsrp": cfg["features"]["rsrp"], "rsrq": cfg["features"]["rsrq"],
              "ue": cfg["features"]["ue"], "meas": cfg["influxdb"]["measurement"]}
    qcfg = configparser.ConfigParser()
    qcfg.read(models / "qp" / "src" / "qp_config.ini")
    qp_cfg = {"thptparam": [qcfg["features"]["thptUL"], qcfg["features"]["thptDL"]], "cid": qcfg["features"]["cid"]}
    store = Store(ad_cfg, qp_cfg)

    sys.path.insert(0, str(ORIG / "ric-app-ad" / "src"))
    sys.path.insert(0, str(ORIG / "ric-app-qp" / "src"))
    os.chdir(models / "ad")                         # ad_model carrega src/model, src/num_params, src/scale
    from ad_model import modelling, CAUSE
    md, cp = modelling(), CAUSE()
    os.chdir(models / "qp")                         # prediction.forecast procura src/<célula>
    import qptrain
    # PROCESS.constant() usa o db global do qptrain, que o main.py original só define ao treinar; aqui os modelos
    # estão congelados (treino só no aquecimento), então o db recebe só os nomes das colunas
    qptrain.db = type("QpColumns", (), {"thptparam": qp_cfg["thptparam"]})()
    from prediction import forecast
    rows = None

    for line in sys.stdin:
        msg = json.loads(line)
        op = msg.get("op")
        if op == "hello":
            rows = dados.Rows(msg["hello"])
            qp_ue = None
            ad_der = None
            if a.ad_derivado is not None:
                from ad_derivado import AdDerivado
                ad_der = AdDerivado.load(a.ad_derivado.resolve())
            if a.qp_ue is not None:
                from qp_ue import QpUe
                qp_ue = QpUe.load(a.qp_ue.resolve())
                qp_ue.offered = {str(k): float(v) for k, v in (msg["hello"].get("ue_offered_mbps") or {}).items()}
            last_kpm = None
            out = {"ok": True}
        elif op == "window":
            last_kpm = msg["kpm"]
            ue_rows, cell_rows = rows.window(msg["kpm"])
            store.add(float(msg["kpm"]["t"]), ue_rows, cell_rows)
            out = {"anomalies": []}
            if ad_der is not None:   # AD derivado: as mesmas linhas, com contexto temporal (formato 30003)
                out["anomalies_derivado"] = ad_der.window(ue_rows, float(msg["kpm"]["t"]))
            df = store.recent()
            if df is not None and set(md.num).issubset(df.columns):
                df = df.dropna(axis=0)
                if len(df) > 0:
                    df["Anomaly"] = md.predict(df)
                    df.loc[:, "Degradation"] = ""
                    if 1 in df.Anomaly.unique():
                        df.loc[:, ["Anomaly", "Degradation"]] = cp.cause(df, store, THRESHOLD)
                        df_a = df.loc[df["Anomaly"] == 1].copy()
                        if len(df_a) > 0:
                            df_a["time"] = df_a.index
                            out["anomalies"] = json.loads(df_a.loc[:, [store.ue, "time", "Degradation"]].to_json(orient="records"))
        elif op == "predict_ue":
            # QP por UE (melhoria sugerida pelo autor): {ue: {célula: [DL, UL]}} em kb/s, na ordem que o TS lê
            if qp_ue is None or last_kpm is None:
                out = {"error": "QP por UE sem modelo (--qp-ue) ou sem KPM"}
            else:
                # "conservador" (alternativa 1): limite inferior conformal nas vizinhas; "detalhe" vai à proposta de
                # handover como contexto da RDL-N2 (alternativa 2)
                cons = bool(msg.get("conservador"))
                out = {"pred": {str(ue): qp_ue.predict(last_kpm, str(ue), conservative=cons) for ue in msg.get("ues", [])},
                       "detalhe": {str(ue): qp_ue.detail(last_kpm, str(ue)) for ue in msg.get("ues", [])}}
        elif op == "predict":
            pred = {}
            for ue in msg.get("ues", []):
                last = store.last_ue(str(ue))
                tp = {}
                if last is not None:
                    for cid in [last["nrCellIdentity"]] + dados.neighbors_of(last):
                        inp = store.cell_frame(cid)
                        df_f = forecast(inp, cid.replace("/", ""), 1) if inp is not None else None
                        tp[cid] = df_f.values.tolist()[0] if df_f is not None else [None, None]
                pred[str(ue)] = tp
            out = {"pred": pred}
        else:
            out = {"error": f"op desconhecida: {op}"}
        sys.stdout.write(json.dumps(out, default=str) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
