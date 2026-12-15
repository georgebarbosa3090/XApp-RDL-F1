#!/usr/bin/env python3
# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
Avaliação do QP por UE nos handovers reais do Traffic Steering (relatório "TS, AD e QP"; docs/08 §A.7).

Para cada handover do TS aplicado nas execuções dadas, calcula a previsão de cada modelo para a servidora e para o
destino no instante da decisão, e compara com o desfecho medido (vazão no segundo seguinte, perda de conexão em até
3 s). Métricas por modelo:

- **pediria / seguraria:** o modelo pediria o handover se a previsão do destino passar a da servidora em 5 % (o limiar
  da A1 20008); para cada grupo, perda de conexão e variação da vazão;
- **acerto do ranking:** fração dos handovers em que o modelo ordena servidora e destino como o desfecho (vazão depois
  maior que antes);
- **erro no destino:** erro absoluto médio da vazão prevista no destino contra a medida depois do handover;
- **correlação do ganho:** correlação de postos (Spearman) entre o ganho previsto (destino − servidora) e o ganho
  medido (vazão depois − antes); mais informativa que o acerto do ranking, que fica dominado pela fração de handovers
  que melhoraram;
- **AUC da perda:** área sob a curva ROC da probabilidade de perda prevista contra a perda medida.

O QP original pediu todos esses handovers (foi a previsão dele que os gerou). Uso:
``python avaliar_qp_ue.py --modelos v1=<joblib> v2=<joblib> --runs <execuções...> [--json saída.json]``
"""
import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qp_ue import QpUe, handover_samples, read_run  # noqa: E402

THRESHOLD = 1.05


def evaluate(models, runs):
    events = []
    for run in runs:
        hello, windows = read_run(run)
        for h in handover_samples(hello, windows):
            if h["xapp_id"] == "traffic_steering":
                events.append(h)
    out = {"handovers": len(events)}
    for name, q in models.items():
        groups = {"pediria": [], "seguraria": []}
        rank_ok = rank_n = 0
        errs, gain_pred, gain_real, p_loss, lost = [], [], [], [], []
        for h in events:
            off = h["x"][5]
            pd = q.throughput(h["x"], off) * (1.0 - q.p_loss(h["x"], h["x_src"]))
            ps = q.throughput(h["x_src"], off)
            groups["pediria" if pd > ps * THRESHOLD else "seguraria"].append(h)
            errs.append(abs(q.throughput(h["x"], off) - h["y"]))
            p_loss.append(q.p_loss(h["x"], h["x_src"])); lost.append(int(h["lost"]))
            if h["y_before"] is not None:
                rank_n += 1
                rank_ok += (pd > ps) == (h["y"] > h["y_before"])
                gain_pred.append(pd - ps); gain_real.append(h["y"] - h["y_before"])
        from scipy.stats import spearmanr
        from sklearn.metrics import roc_auc_score
        res = {"erro_destino_mbps": round(st.mean(errs), 4) if errs else None,
               "acerto_ranking": round(rank_ok / rank_n, 4) if rank_n else None,
               "spearman_ganho": round(float(spearmanr(gain_pred, gain_real).correlation), 4) if len(gain_pred) > 2 else None,
               "auc_perda": round(float(roc_auc_score(lost, p_loss)), 4) if 0 < sum(lost) < len(lost) and len(set(p_loss)) > 1 else None}
        for g, hs in groups.items():
            sat = [min(1.0, h["y"] / h["x"][5]) for h in hs if h["x"][5] > 0]
            dsat = [(h["y"] - h["y_before"]) / h["x"][5] for h in hs if h["y_before"] is not None and h["x"][5] > 0]
            res[g] = {"n": len(hs), "perda": round(sum(h["lost"] for h in hs) / len(hs), 4) if hs else None,
                      "satisfacao_depois_mediana": round(st.median(sat), 4) if sat else None,
                      "ganho_satisfacao_medio": round(st.mean(dsat), 4) if dsat else None,
                      "vazao_depois_mediana": round(st.median([h["y"] for h in hs]), 4) if hs else None,
                      "ganho_mediano": round(st.median([h["y"] - h["y_before"] for h in hs if h["y_before"] is not None]), 4)
                      if any(h["y_before"] is not None for h in hs) else None}
        out[name] = res
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--modelos", nargs="+", required=True, help="nome=caminho do joblib")
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    models = {m.split("=", 1)[0]: QpUe.load(Path(m.split("=", 1)[1])) for m in a.modelos}
    res = evaluate(models, [Path(r) for r in a.runs])
    print(json.dumps(res, indent=2, ensure_ascii=False))
    if a.json:
        a.json.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
