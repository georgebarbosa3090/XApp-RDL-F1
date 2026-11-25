#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
QP por UE: melhoria sugerida pelo autor para a previsão que o Traffic Steering original consome (docs/20 §6 e §7;
docs/16 §10.22; relatório "TS, AD e QP").

**Problema.** A documentação oficial do QP (``ric-app-qp``) e do TS promete, para cada UE pedido, a previsão da vazão
de descida e de subida em cada célula, nessa ordem. O código prevê a série de bytes PDCP da **célula inteira**, igual
para qualquer UE, e responde ``[UL, DL]``. O TS escolhe a célula de maior previsão de descida; com a previsão da
célula, escolhe a célula mais carregada (na ``cl_s9s15``, 71 % dos handovers do TS foram para célula com RSRP pior).

**Versão 2 (2026-11-25).** Estima, para o UE e cada célula candidata, a vazão que ele teria nela e o risco de perder a
conexão no handover:

1. **SINR estimado por célula** a partir dos RSRP que o UE já mede: S_c / (soma dos outros S + N), com o ruído N
   calibrado pelo SINR medido na servidora (N = S_serv / SINR_serv − interferência). Sem ele, o modelo não via a
   interferência na vizinha, que é o ponto cego que fez a primeira versão pedir os piores handovers.
2. **Fatia esperada da célula:** max(1 − carga, 1 / (UEs + 1)) (na servidora, 1 / UEs).
3. **Base física + resíduo:** base = min(oferta, a · fatia · log2(1 + SINR)), com a escala ``a`` ajustada nas
   amostras não saturadas da servidora; o ``HistGradientBoostingRegressor`` (restrições monotônicas) corrige o resíduo.
   As árvores prevêem resíduos dentro da faixa vista; fora dela, vale a física.
4. **Quantil de 25 %** (``loss="quantile"``): estimativa conservadora entregue ao TS.
5. **Perda de conexão** no handover: regressão logística no SINR estimado do destino e na diferença de RSRP destino −
   origem, com os handovers do aquecimento (inclusive os da exploração ``N12X``). Valor entregue = vazão p25 ×
   (1 − probabilidade de perda); na servidora, sem handover, a perda é 0.

A saída tem o formato do QP original (``{ue: {célula: [DL, UL]}}``, em kb/s), na ordem que o TS lê; o UL fica 0. O
TS e o AD continuam os originais. Roda no venv dos originais (Python 3.11, scikit-learn 1.3.2).

Uso: ``python qp_ue.py treinar --runs <aquecimento...> --valid-seeds 16805 16825 --out experiments/training/qp_ue``
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

FEATURES = ("rsrp_dbm", "rsrq_db", "sinr_est_db", "carga", "ues_celula", "oferta_mbps", "proxy_shannon")
MONOTONIC = [1, 1, 1, -1, -1, 1, 1]
LOSS_FEATURES = ("sinr_est_destino_db", "gap_rsrp_db")
QUANTILE = 0.25
SEED = 16800
NOISE_DBM_DEFAULT = -120.0


def _cells(kpm: Dict[str, Any]) -> Dict[int, Dict[str, Any]]:
    return {int(c["cell_id"]): c for c in kpm.get("cells", [])}


def _lin(dbm: float) -> float:
    return 10.0 ** (float(dbm) / 10.0)


def sinr_estimates(ue: Dict[str, Any]) -> Dict[str, float]:
    """SINR estimado (dB) do UE em cada célula que ele mede, a partir dos RSRP e do SINR medido na servidora."""
    rsrp = {str(c): float(v) for c, v in (ue.get("rsrp_dbm") or {}).items() if v is not None}
    if not rsrp:
        return {}
    s = {c: _lin(v) for c, v in rsrp.items()}
    total = sum(s.values())
    serv = str(ue.get("cell_id"))
    noise = _lin(NOISE_DBM_DEFAULT)
    if serv in s and ue.get("sinr_db") is not None and not math.isnan(float(ue["sinr_db"])):
        noise = max(_lin(NOISE_DBM_DEFAULT - 30.0), s[serv] / _lin(float(ue["sinr_db"])) - (total - s[serv]))
    return {c: max(-20.0, min(50.0, 10.0 * math.log10(s[c] / (total - s[c] + noise)))) for c in s}


def features(ue: Dict[str, Any], cell: Dict[str, Any], offered: float,
             sinr: Optional[Dict[str, float]] = None) -> Optional[List[float]]:
    """Características do UE numa célula (servidora ou vizinha), do KPM da janela."""
    cid = str(int(cell["cell_id"]))
    rsrp = (ue.get("rsrp_dbm") or {}).get(cid)
    rsrq = (ue.get("rsrq_db") or {}).get(cid)
    sinr = sinr if sinr is not None else sinr_estimates(ue)
    if rsrp is None or rsrq is None or cid not in sinr:
        return None
    load = float(cell.get("prb_util") or 0.0)
    n = float(cell.get("n_ues") or 0)
    serving = str(ue.get("cell_id")) == cid
    share = max(1.0 - load, 1.0 / max(1.0, n if serving else n + 1.0))
    proxy = share * math.log2(1.0 + _lin(sinr[cid]))
    return [float(rsrp), float(rsrq), float(sinr[cid]), load, n, float(offered), proxy]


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


def handover_samples(hello: Dict[str, Any], windows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Cada handover aplicado com UE: características da célula de destino no instante da decisão, vazão média do UE
    no segundo seguinte (0 se desconectado) e perda de conexão em até 3 s."""
    offered = {str(k): float(v) for k, v in (hello.get("ue_offered_mbps") or {}).items()}
    cell_of_gnb = {int(g["gnb"]): int(g["cell_id"]) for g in hello.get("gnbs", [])}
    by_t = {round(float(w["t"]), 1): w for w in windows}
    out = []
    for w in windows:
        t = round(float(w["t"]), 1)
        for a in w.get("actions") or []:
            if a.get("parameter") != "HANDOVER" or int(a.get("ue", -1)) < 0 or str(a["ue"]) not in offered:
                continue
            uid = str(a["ue"])
            kpm = w["kpm"]
            ue = next((u for u in kpm.get("ues", []) if str(u.get("ue")) == uid and u.get("connected")), None)
            cells = _cells(kpm)
            dst = cells.get(cell_of_gnb.get(int(round(float(a["value"])))))
            src = cells.get(cell_of_gnb.get(int(a["gnb"])))
            if ue is None or dst is None or src is None:
                continue
            sinr = sinr_estimates(ue)
            f = features(ue, dst, offered[uid], sinr)
            fs = features(ue, src, offered[uid], sinr)
            if f is None or fs is None:
                continue
            before = []
            for k in range(0, 5):
                prv = by_t.get(round(t - 0.2 * k, 1))
                u0 = next((u for u in (prv or {}).get("kpm", {}).get("ues", []) if str(u.get("ue")) == uid), None)
                if u0 is not None and u0.get("connected"):
                    before.append(float(u0.get("thp_mbps") or 0.0))
            after, lost = [], False
            for k in range(1, 16):
                nxt = by_t.get(round(t + 0.2 * k, 1))
                u2 = next((u for u in (nxt or {}).get("kpm", {}).get("ues", []) if str(u.get("ue")) == uid), None)
                if u2 is None:
                    continue
                if not u2.get("connected"):
                    lost = True
                if k <= 5:
                    after.append(float(u2.get("thp_mbps") or 0.0) if u2.get("connected") else 0.0)
            if after:
                out.append({"x": f, "x_src": fs, "y": sum(after) / len(after), "lost": lost,
                            "y_before": sum(before) / len(before) if before else None,
                            "loss_x": [f[2], f[0] - fs[0]], "xapp_id": a.get("xapp_id"), "t": t, "ue": uid})
    return out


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
    """Modelos treinados (escala física, resíduo em quantil e perda) e a previsão no formato do QP original."""

    def __init__(self, bundle: Dict[str, Any], offered: Optional[Dict[str, float]] = None):
        if not isinstance(bundle, dict):          # modelo da versão 1 (só um regressor)
            bundle = {"version": 1, "model": bundle}
        self.bundle = bundle
        self.offered = {str(k): float(v) for k, v in (offered or {}).items()}

    @classmethod
    def load(cls, path: Path) -> "QpUe":
        import joblib
        return cls(joblib.load(path))

    def throughput(self, f: List[float], offered: float) -> float:
        b = self.bundle
        if b.get("version", 1) in (1, 3):
            idx = b.get("idx", [0, 1, 3, 4, 5])
            return min(max(float(b["model"].predict([[f[i] for i in idx]])[0]), 0.0), offered)
        base = min(offered, b["scale"] * f[6])
        return min(max(base + float(b["residual_q"].predict([f])[0]), 0.0), offered)

    def p_loss(self, f: List[float], f_src: List[float]) -> float:
        m = self.bundle.get("loss")
        if m is None:
            return 0.0
        if isinstance(m, float):
            return m
        return float(m.predict_proba([[f[2], f[0] - f_src[0]]])[0][1])

    def predict(self, kpm: Dict[str, Any], ue_id: str) -> Dict[str, List[int]]:
        """``{célula: [DL, UL]}`` em kb/s, servidora primeiro (o TS assume que a primeira é a servidora)."""
        ue = next((u for u in kpm.get("ues", []) if str(u.get("ue")) == str(ue_id) and u.get("connected")), None)
        if ue is None or str(ue_id) not in self.offered:
            return {}
        cells = _cells(kpm)
        serv = int(ue["cell_id"])
        offered = self.offered[str(ue_id)]
        sinr = sinr_estimates(ue)
        fs = features(ue, cells[serv], offered, sinr) if serv in cells else None
        out: Dict[str, List[int]] = {}
        for cid in [serv] + sorted(c for c in cells if c != serv):
            f = features(ue, cells[cid], offered, sinr)
            if f is None:
                continue
            thp = self.throughput(f, offered)
            if cid != serv and fs is not None:
                thp *= 1.0 - self.p_loss(f, fs)
            out[str(cid)] = [int(round(thp * 1000.0)), 0]
        return out


def train(runs: Sequence[Path], valid_seeds: Sequence[str], out: Path, version: int = 2) -> Dict[str, Any]:
    import joblib
    import numpy as np
    import sklearn
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import mean_absolute_error, mean_pinball_loss, roc_auc_score

    def is_valid(run: Path) -> bool:
        return any(run.name.endswith(f"seed{s}") for s in valid_seeds)

    Xtr, ytr, Xva, yva, Htr, Hva = [], [], [], [], [], []
    for run in runs:
        hello, windows = read_run(run)
        X, y = samples(hello, windows)
        H = handover_samples(hello, windows)
        (Xva if is_valid(run) else Xtr).extend(X); (yva if is_valid(run) else ytr).extend(y)
        (Hva if is_valid(run) else Htr).extend(H)
    if len(Xtr) < 1000 or len(Xva) < 300:
        raise SystemExit(f"dados insuficientes: treino {len(Xtr)}, validação {len(Xva)}")
    Xtr_a, ytr_a = np.asarray(Xtr), np.asarray(ytr)
    if version in (1, 3):
        # versão 1 (linha de base, docs/20 §7): RSRP, RSRQ, carga, UEs e oferta, monotônica;
        # versão 3: a mesma com o SINR estimado por célula (a variável nova da v2, sem a base física e o quantil)
        idx = [0, 1, 3, 4, 5] if version == 1 else [0, 1, 2, 3, 4, 5]
        mono = [1, 1, -1, -1, 1] if version == 1 else [1, 1, 1, -1, -1, 1]
        m1 = HistGradientBoostingRegressor(monotonic_cst=mono, random_state=SEED)
        hX1 = [[h["x"][i] for i in idx] for h in Htr]
        w1 = max(1.0, len(Xtr) / max(1, len(Htr)))
        m1.fit(np.asarray([[x[i] for i in idx] for x in Xtr] + hX1), np.asarray(list(ytr) + [h["y"] for h in Htr]),
               sample_weight=np.asarray([1.0] * len(Xtr) + [w1] * len(Htr)))
        out.mkdir(parents=True, exist_ok=True)
        path = out / "qp_ue.joblib"
        joblib.dump({"version": version, "model": m1, "idx": idx}, path)
        pred1 = np.clip(m1.predict(np.asarray([[x[i] for i in idx] for x in Xva])), 0, np.asarray(Xva)[:, 5])
        man = {"schema": f"xapp-rdl/qp-ue/v{version}", "features": [FEATURES[i] for i in idx],
               "monotonic_cst": mono, "runs": [r.name for r in runs], "valid_seeds": list(valid_seeds),
               "train_samples": len(Xtr), "valid_samples": len(Xva),
               "handover_samples": {"train": len(Htr), "valid": len(Hva)},
               "valid_mae_mbps": round(float(mean_absolute_error(yva, pred1)), 4),
               "model_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        (out / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False), encoding="utf-8")
        return man
    # escala física: amostras não saturadas (vazão abaixo de 95 % da oferta) da servidora
    uns = ytr_a < 0.95 * Xtr_a[:, 5]
    p = Xtr_a[uns, 6]
    scale = float(np.dot(ytr_a[uns], p) / max(1e-9, np.dot(p, p))) if uns.any() else 1.0

    def base(Xa):
        return np.minimum(Xa[:, 5], scale * Xa[:, 6])

    hX = np.asarray([h["x"] for h in Htr]) if Htr else np.zeros((0, len(FEATURES)))
    hy = np.asarray([h["y"] for h in Htr]) if Htr else np.zeros(0)
    Xall = np.vstack([Xtr_a, hX]) if len(hX) else Xtr_a
    yall = np.concatenate([ytr_a, hy]) if len(hy) else ytr_a
    w_ho = max(1.0, len(Xtr) / max(1, len(Htr)))
    weights = np.concatenate([np.ones(len(Xtr)), np.full(len(Htr), w_ho)])
    resid = yall - base(Xall)
    model_q = HistGradientBoostingRegressor(loss="quantile", quantile=QUANTILE, monotonic_cst=MONOTONIC,
                                            random_state=SEED)
    model_q.fit(Xall, resid, sample_weight=weights)
    model_m = HistGradientBoostingRegressor(monotonic_cst=MONOTONIC, random_state=SEED)   # mediana/média, só métrica
    model_m.fit(Xall, resid, sample_weight=weights)
    # perda de conexão no handover
    lost_tr = [h["lost"] for h in Htr]
    loss_model: Any = None
    if Htr and 5 <= sum(lost_tr) <= len(lost_tr) - 5:
        loss_model = LogisticRegression(C=1.0, random_state=SEED).fit(np.asarray([h["loss_x"] for h in Htr]),
                                                                      np.asarray(lost_tr, dtype=int))
    elif Htr:
        loss_model = float(np.mean(lost_tr))
    # o modelo de perda só entra se prever na validação (AUC ≥ 0,6); em 2026-11-25 deu 0,17 (pior que o acaso) com
    # aq_adqp + cl_s9s15: nesses dados a perda no handover não é explicada pelo rádio do destino
    loss_auc = None
    lost_va = [int(h["lost"]) for h in Hva]
    if loss_model is not None and not isinstance(loss_model, float) and Hva and 0 < sum(lost_va) < len(lost_va):
        loss_auc = float(roc_auc_score(lost_va, loss_model.predict_proba(np.asarray([h["loss_x"] for h in Hva]))[:, 1]))
        if loss_auc < 0.6:
            loss_model = None
    bundle = {"version": 2, "scale": scale, "residual_q": model_q, "residual_mean": model_m, "loss": loss_model,
              "features": list(FEATURES), "quantile": QUANTILE}
    out.mkdir(parents=True, exist_ok=True)
    path = out / "qp_ue.joblib"
    joblib.dump(bundle, path)
    q = QpUe(bundle)
    Xva_a, yva_a = np.asarray(Xva), np.asarray(yva)
    pred_mean = np.clip(base(Xva_a) + model_m.predict(Xva_a), 0, Xva_a[:, 5])
    pred_q = np.clip(base(Xva_a) + model_q.predict(Xva_a), 0, Xva_a[:, 5])
    met = {"valid_mae_mbps": round(float(mean_absolute_error(yva_a, pred_mean)), 4),
           "valid_pinball_q25": round(float(mean_pinball_loss(yva_a, pred_q, alpha=QUANTILE)), 4),
           "valid_coverage_q25": round(float(np.mean(yva_a >= pred_q)), 4)}
    if Hva:
        hpred = [q.throughput(h["x"], h["x"][5]) for h in Hva]
        met["valid_handover_mae_mbps_q25"] = round(float(mean_absolute_error([h["y"] for h in Hva], hpred)), 4)
    met["valid_loss_auc"] = None if loss_auc is None else round(loss_auc, 4)
    met["loss_model_used"] = loss_model is not None
    sha = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()  # noqa: E731
    man = {"schema": "xapp-rdl/qp-ue/v2", "melhoria": "sugerida pelo autor; não é o QP original",
           "features": list(FEATURES), "monotonic_cst": MONOTONIC, "quantile": QUANTILE, "scale": round(scale, 5),
           "model": "base física + HistGradientBoostingRegressor (quantil) no resíduo; perda: LogisticRegression",
           "loss_features": list(LOSS_FEATURES), "loss_model": type(loss_model).__name__,
           "random_state": SEED, "sklearn": sklearn.__version__,
           "runs": [r.name for r in runs], "run_manifest_sha256": {r.name: sha(r / "execution_manifest.json") for r in runs},
           "valid_seeds": list(valid_seeds), "train_samples": len(Xtr), "valid_samples": len(Xva),
           "handover_samples": {"train": len(Htr), "valid": len(Hva), "weight": round(w_ho, 3),
                                "lost_train": int(sum(lost_tr))},
           **met, "model_sha256": sha(path)}
    (out / "manifest.json").write_text(json.dumps(man, indent=2, ensure_ascii=False), encoding="utf-8")
    return man


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("treinar")
    t.add_argument("--runs", nargs="+", required=True)
    t.add_argument("--valid-seeds", nargs="+", required=True)
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--versao", type=int, default=2, choices=[1, 2, 3], help="1: linha de base; 3: v1 + SINR estimado")
    a = ap.parse_args(argv)
    man = train([Path(r) for r in a.runs], a.valid_seeds, a.out, a.versao)
    print(json.dumps({k: v for k, v in man.items() if k.startswith(("valid_", "train_", "handover", "scale"))},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
