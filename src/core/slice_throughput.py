# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""Termos do TVS medidos no KPM, para a cota de PRB por fatia: vazão (docs/preregistros/18; docs/02 §C.3) e SLA
(docs/preregistros/22).

Com fatiamento, ``PRB_QUOTA = v`` é o teto da eMBB, e a URLLC fica com ``100 − v``. O termo original, ``v / 100``, supõe
que um valor maior é mais vazão para todos: no S8 ele ordena as opções ao contrário da vazão total medida. Aqui o termo é

    s_vazão(v) = T̂(v) / maior T̂ entre as candidatas,   T̂(v) = T̂_eMBB(v) + T̂_URLLC(100 − v)

e T̂ sai só do que o KPM já mostrou. Nenhuma oferta de tráfego nem curva calibrada entra, porque um RIC real não as tem:

- teto já em vigor nos últimos ``MAX_AGE_S`` segundos: a vazão da última janela medida com ele;
- entre dois tetos medidos: interpolação linear;
- fora da faixa medida: não há previsão, e o termo original vale para todas as candidatas do conflito. Supor um valor ali
  (por exemplo, que a fatia ganha nada e perde na proporção) prenderia a RDL no primeiro teto que ela medisse.

Sem fatiamento, o termo original também vale.

O termo de SLA usa as mesmas medidas. O original dá 0,98 a pedido de prioridade 90 ou mais com teto a partir de 70 %, sem
olhar a fatia que fica com o resto. O medido é o atendimento da fatia pior atendida:

    s_SLA(v) = min( T̂_eMBB(v) / maior T_eMBB medida,  T̂_URLLC(100 − v) / maior T_URLLC medida )

O sentido e a carga entram pela própria medida: onde sobra capacidade, os tetos empatam; onde falta, perde o teto que tira
mais de uma das fatias. As fatias pesam igual, e a oferta de tráfego não entra.
"""

from typing import Any, Dict, List, Optional, Sequence, Tuple

SST_EMBB, SST_URLLC = 1, 2
MAX_AGE_S = 30.0                    # validade de uma medida, a mesma do pré-registro 16


class SliceThroughput:
    def __init__(self, max_age_s: float = MAX_AGE_S) -> None:
        self.max_age_s = float(max_age_s)
        self.now = 0.0
        self.by_node: Dict[str, Dict[float, Tuple[float, float, float]]] = {}   # nó -> teto -> (t, eMBB, URLLC)

    def observe(self, kpm: Dict[str, Any]) -> None:
        """KPM da janela no formato de ``ric_xapps.NativeKpm``. Só entra célula fatiada, com teto confirmado pela RAN e
        com UEs das duas fatias."""
        t = float(kpm["t"])
        if t < self.now:                                     # o relógio voltou: outra simulação
            self.by_node.clear()
        self.now = t
        if not kpm.get("prb_by_slice"):
            return
        for cell in kpm.get("cells") or []:
            cap = cell.get("prb_quota")
            ues = [u for u in kpm.get("ues") or [] if u.get("connected") and u.get("gnb") == cell["gnb"]]
            if cap is None or not 0.0 < float(cap) < 100.0 or not {SST_EMBB, SST_URLLC} <= {u.get("sst") for u in ues}:
                continue
            embb, urllc = (sum(float(u.get("thp_mbps") or 0.0) for u in ues if u.get("sst") == s)
                           for s in (SST_EMBB, SST_URLLC))
            self.by_node.setdefault(f"gnb_{cell['gnb']}", {})[float(cap)] = (t, embb, urllc)

    def measured(self, node_id: str) -> List[Tuple[float, float, float]]:
        """(teto, eMBB, URLLC) das medidas ainda válidas, por teto crescente."""
        return sorted((cap, embb, urllc) for cap, (t, embb, urllc) in self.by_node.get(node_id, {}).items()
                      if self.now - t <= self.max_age_s + 1e-9)

    def predict_slices(self, node_id: str, cap: float) -> Optional[Tuple[float, float]]:
        """(eMBB, URLLC) em Mb/s esperados com o teto ``cap``, ou None fora da faixa de tetos já medidos."""
        points, cap = self.measured(node_id), float(cap)
        low = [p for p in points if p[0] <= cap]
        high = [p for p in points if p[0] >= cap]
        if not low or not high:
            return None
        (c0, e0, u0), (c1, e1, u1) = low[-1], high[0]
        w = 0.0 if c1 == c0 else (cap - c0) / (c1 - c0)
        return e0 + w * (e1 - e0), u0 + w * (u1 - u0)

    def predict(self, node_id: str, cap: float) -> Optional[float]:
        """Vazão total (Mb/s) esperada com o teto ``cap``, ou None fora da faixa de tetos já medidos."""
        slices = self.predict_slices(node_id, cap)
        return None if slices is None else sum(slices)

    def scores(self, actions: Sequence[Any]) -> Optional[Dict[str, float]]:
        """action_id -> s_vazão das candidatas de um conflito direto de ``PRB_QUOTA``; None: vale o termo original."""
        if not actions or any(a.parameter != "PRB_QUOTA" for a in actions):
            return None
        predicted = {a.action_id: self.predict(a.node_id, a.value) for a in actions}
        best = max((v for v in predicted.values() if v is not None), default=0.0)
        if best <= 0.0 or any(v is None for v in predicted.values()):
            return None
        return {k: v / best for k, v in predicted.items() if v is not None}

    def service_scores(self, actions: Sequence[Any]) -> Optional[Dict[str, float]]:
        """action_id -> s_SLA das candidatas de um conflito direto de ``PRB_QUOTA``; None: vale o termo original."""
        if not actions or any(a.parameter != "PRB_QUOTA" for a in actions):
            return None
        out: Dict[str, float] = {}
        for a in actions:
            expected, points = self.predict_slices(a.node_id, a.value), self.measured(a.node_id)
            if expected is None:
                return None
            best = [max(p[i] for p in points) for i in (1, 2)]
            if min(best) <= 0.0:                             # uma fatia sem vazão em teto nenhum: não há referência
                return None
            out[a.action_id] = min(1.0, *(x / m for x, m in zip(expected, best)))
        return out
