# Autor: George Barbosa
# Software próprio do projeto xApp RDL. Licença: Apache-2.0 (ver LICENSE e AUTHORS.md).
"""
xApps próprias para os papéis do catálogo sem original público (docs/08, decisão D2), guiadas por KPM:

- ``LoadBalancer``: se a carga de uma célula passa da vizinha menos carregada em ``lb_imbalance_pct``
  pontos, propõe o handover de **parte** dos UEs dela para essa vizinha: os de menor diferença de RSRP
  entre a servidora e a vizinha (a vizinha no máximo ``lb_max_rsrp_gap_db`` = 3 dB pior que a servidora,
  docs/08 §10.13), em quantidade proporcional à metade
  da diferença de carga e no máximo ``lb_max_ues``, com um pedido por UE (docs/08 §10.11). Sem RSRP por UE
  no KPM, propõe o handover da célula, como antes. Cada UE só é transferido depois de cumprir a condição
  por ``lb_ttt_s`` (tempo de disparo, como no evento A3). O ramo que abre a cota de PRB com desequilíbrio
  moderado fica desligado por padrão (``lb_open_cap_enabled``; docs/08 §10.16).
- ``Beamformer``: se o SINR médio dos UEs da célula cai abaixo de ``bf_min_sinr_db``, propõe estreitar o feixe,
  dobrando as colunas ligadas da antena (``BEAM_COLUMNS``); com SINR folgado, propõe voltar à largura inicial. Se a
  célula tem grade de feixes, propõe o feixe de cada UE (``BEAM_INDEX``).
  Até 2026-12-31 ajustava a potência (docs/07, achado 124).
- ``IsacRadar``: reserva recursos de sensoriamento: em intervalos de ``isac_period_s``, propõe a cota de
  PRB ``isac_sensing_cap_pct`` na célula de sensoriamento, exceto quando a carga passa de
  ``isac_max_load_pct`` (cede ao tráfego).
- ``EmbbThroughput``: se a vazão da fatia eMBB fica abaixo de ``embb_target_mbps``, propõe abrir a cota de
  PRB da célula para ``embb_cap_pct``.
- ``CoverageCapacityOptimizer`` (CCO): sobe a potência quando a fração de UEs na borda (SINR ou RSRP baixos) passa
  do limite e volta em direção à nominal com cobertura folgada; contraparte da EnergySaver em ``TX_POWER``.
- ``UeFairnessScheduler``: ajusta ``SCHEDULER_WEIGHT`` (índice de justiça do PF) pelo índice de Jain da vazão eMBB.
- ``MobilityRobustnessOptimizer`` (MRO): ajusta ``A3_OFFSET`` por ping-pong, handover prematuro e tardio.
- ``A3Probe``: xApp de teste; baixa a margem do A3 em instantes sorteados, para medir o efeito dela (pré-registro 24).
- ``QSlice`` (qSlice; até 2026-11-22, ``UrllcSliceGuard``, ``xapp_id`` ``urllc_slice_guard``): protege a fatia URLLC limitando a fatia eMBB da célula quando o
  atraso da URLLC passa do limite; faz o papel do xSlice no catálogo (até 2026-11-21, ``XSliceDerivada``).
"""

import math
import random
from typing import Any, Dict, List, Optional, Tuple

from src.xapps.derivadas import _Kpm, _index


class LoadBalancer(_Kpm):
    XAPP_ID = "load_balancer"
    A1_TYPE = ""
    """Balanceamento de carga por handover, no estilo do MLB do 3GPP (docs/08 §10.16).

    A condição de transferência de um UE é a do evento A3 com deslocamento de célula (CIO):
    ``RSRP_vizinha + lb_max_rsrp_gap_db >= RSRP_servidora``, mantida por ``lb_ttt_s`` (tempo de disparo, um dos
    valores de ``TimeToTrigger`` do 3GPP TS 38.331: 640 ms), enquanto o desequilíbrio de carga persistir. Os
    parâmetros ficam fixos antes da rodada valendo. O ramo que abre o teto de PRB com desequilíbrio moderado não
    tem relação com balanceamento por handover e gerava conflitos espúrios com o TS (13 resoluções no N12 do P3;
    comparativo das xApps, seção 4.1). Por isso fica desligado por padrão (``lb_open_cap_enabled``)."""

    XAPP_ID = "load_balancer"
    A1_TYPE = ""
    DEFAULTS: Dict[str, Any] = {"lb_imbalance_pct": 30.0, "lb_moderate_pct": 15.0, "lb_open_cap_pct": 90.0,
                                "lb_open_cap_enabled": False, "lb_cooldown_s": 5.0, "lb_priority": 70,
                                "lb_max_ues": 4, "lb_max_rsrp_gap_db": 3.0, "lb_ttt_s": 0.64}

    def __init__(self, *a, neighbors: Optional[Dict[str, List[str]]] = None, **k):
        super().__init__(*a, **k)
        self.neighbors = neighbors or {}
        self.last: Dict[str, float] = {}
        self.a3_since: Dict[str, Dict[str, float]] = {}   # célula -> UE -> início da condição A3 (TTT)

    def decide(self, now: float) -> List[Dict[str, Any]]:
        pol, out = self.policy(), []
        loads = {c: s.load_pct for c, s in self.samples.items() if s.load_pct is not None}
        for cell, load in sorted(loads.items()):
            if now - self.last.get(cell, float("-inf")) < float(pol["lb_cooldown_s"]):
                continue
            neigh = [n for n in (self.neighbors.get(cell) or [c for c in loads if c != cell]) if n in loads]
            if not neigh:
                continue
            light = min(neigh, key=lambda n: loads[n])
            gap = load - loads[light]
            if gap >= float(pol["lb_imbalance_pct"]) and _index(light) is not None:
                moves = self._ues_to_move(cell, light, load, gap, pol, now)
                if moves is None:          # sem RSRP por UE: handover da célula (comportamento anterior)
                    self.last[cell] = now
                    out.append(self._proposal(cell, "HANDOVER", _index(light), pol["lb_priority"]))
                elif moves:
                    self.last[cell] = now
                    self.a3_since.pop(cell, None)
                    out += [self._proposal(cell, "HANDOVER", _index(light), pol["lb_priority"], ue=ue)
                            for ue in moves]
                continue
            self.a3_since.pop(cell, None)                  # sem desequilíbrio: o TTT recomeça
            if pol.get("lb_open_cap_enabled") and gap >= float(pol["lb_moderate_pct"]):
                self.last[cell] = now
                out.append(self._proposal(cell, "PRB_QUOTA", pol["lb_open_cap_pct"], pol["lb_priority"]))
        return out

    def _ues_to_move(self, cell: str, light: str, load: float, gap: float,
                     pol: Dict[str, Any], now: float = 0.0) -> Optional[List[int]]:
        """UEs a transferir da célula carregada para a vizinha: os que cumprem a condição A3 com CIO (a vizinha no
        máximo ``lb_max_rsrp_gap_db`` pior que a servidora; docs/08 §10.12 e §10.13) há pelo menos ``lb_ttt_s``, em
        ordem de menor diferença de RSRP; quantos: a fração ``gap / (2 load)`` dos UEs da célula, ao menos um e no
        máximo ``lb_max_ues``. ``None`` quando o KPM não traz RSRP por UE; lista vazia quando nenhum UE ouve a
        vizinha o bastante pelo tempo de disparo."""
        ues = [u for u in self.samples[cell].ues if light in u.rsrp_dbm and cell in u.rsrp_dbm]
        if not ues:
            return None
        deficit = lambda u: u.rsrp_dbm[cell] - u.rsrp_dbm[light]  # noqa: E731
        cond = [u for u in ues if deficit(u) <= float(pol["lb_max_rsrp_gap_db"])]
        since = self.a3_since.setdefault(cell, {})
        for ue_id in list(since):
            if ue_id not in {u.ue_id for u in cond}:
                del since[ue_id]                           # a condição caiu: o TTT recomeça
        for u in cond:
            since.setdefault(u.ue_id, now)
        ttt = float(pol["lb_ttt_s"])
        ok = sorted((u for u in cond if now - since[u.ue_id] >= ttt - 1e-9),
                    key=lambda u: (deficit(u), u.ue_id))
        share = gap / (2.0 * load) if load > 0 else 0.0
        k = min(int(pol["lb_max_ues"]), max(1, math.ceil(share * len(self.samples[cell].ues))))
        out = []
        for u in ok[:k]:
            try:
                out.append(int(u.ue_id))
            except (TypeError, ValueError):
                continue
        return out


class Beamformer(_Kpm):
    """Feixes de cada célula (docs/08 §4.4; docs/07, achado 124). O cenário decide o que ela ajusta:

    - largura (``radio.colunasAtivas``): a gNB aponta um feixe para cada UE, e a xApp escolhe quantas colunas da antena
      transmitem. A potência total não muda: dobrar as colunas estreita o feixe na horizontal e dá 3 dB de ganho. A
      largura inicial é a primeira medida;
    - feixe por UE (``radio.gradeFeixes``): a gNB tem uma grade de feixes fixos, e cada UE é atendido por um deles. A xApp
      propõe a troca quando outro feixe chega ao UE com ``bf_beam_margin_db`` a mais por ``bf_beam_ttt_s``.

    Sem nenhum dos dois, a xApp não propõe. Ela não mexe na potência, que fica com a CCO e com a EnergySaver; o conflito
    com as duas é indireto, porque todas mudam a SINR."""

    XAPP_ID = "beamformer"
    A1_TYPE = ""
    # bf_period_s: a gNB refaz os feixes a cada 100 ms; o intervalo deixa o KPM mostrar o efeito do pedido anterior
    DEFAULTS: Dict[str, Any] = {"bf_min_sinr_db": 10.0, "bf_ok_sinr_db": 20.0, "bf_period_s": 1.0, "bf_priority": 70,
                                # 3 dB, como a margem do A3 e a dos UEs do LoadBalancer; duas janelas de 200 ms
                                "bf_beam_margin_db": 3.0, "bf_beam_ttt_s": 0.4}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.nominal: Dict[str, int] = {}
        self.last_t: Dict[str, float] = {}
        self.better_since: Dict[Tuple[str, str], Tuple[int, float]] = {}   # (célula, UE) -> feixe em uso e desde quando

    def _beam_per_ue(self, cell: str, s: Any, pol: Dict[str, Any], now: float) -> List[Dict[str, Any]]:
        out = []
        for ue in s.ues:
            key, current = (cell, ue.ue_id), ue.beam_rsrp_dbm.get(ue.beam_index)
            if current is None:
                continue
            best = max(sorted(ue.beam_rsrp_dbm), key=ue.beam_rsrp_dbm.get)
            if ue.beam_rsrp_dbm[best] - current < float(pol["bf_beam_margin_db"]):
                self.better_since.pop(key, None)
                continue
            beam, since = self.better_since.get(key, (ue.beam_index, now))
            if beam != ue.beam_index:             # o feixe em uso mudou: a contagem recomeça
                since = now
            self.better_since[key] = (ue.beam_index, since)
            if now - since < float(pol["bf_beam_ttt_s"]) - 1e-9 \
                    or now - self.last_t.get(f"{cell}/{ue.ue_id}", float("-inf")) < float(pol["bf_period_s"]):
                continue
            self.last_t[f"{cell}/{ue.ue_id}"] = now
            out.append(self._proposal(cell, "BEAM_INDEX", best, pol["bf_priority"], ue=int(ue.ue_id)))
        return out

    def decide(self, now: float) -> List[Dict[str, Any]]:
        pol, out = self.policy(), []
        for cell, s in sorted(self.samples.items()):
            out += self._beam_per_ue(cell, s, pol, now)
            if s.beam_columns is None or s.beam_columns_max is None:      # sem feixe ajustável, ou célula desligada
                continue
            cur, top = int(s.beam_columns), int(s.beam_columns_max)
            nominal = self.nominal.setdefault(cell, cur)
            # o NORI informa SINR 0 até a primeira medida do UE (cerca de 1 s): não é cobertura ruim (docs/07, achado 126)
            sinrs = [u.sinr_db for u in s.ues if u.sinr_db not in (None, 0.0)]
            if not sinrs or now - self.last_t.get(cell, float("-inf")) < float(pol["bf_period_s"]):
                continue
            mean = sum(sinrs) / len(sinrs)
            if mean < float(pol["bf_min_sinr_db"]) and cur < top:
                new = min(2 * cur, top)
            elif mean > float(pol["bf_ok_sinr_db"]) and cur > nominal:
                new = nominal
            else:
                continue
            self.last_t[cell] = now
            out.append(self._proposal(cell, "BEAM_COLUMNS", new, pol["bf_priority"]))
        return out


class IsacRadar(_Kpm):
    XAPP_ID = "isac_radar"
    A1_TYPE = ""
    DEFAULTS: Dict[str, Any] = {"isac_period_s": 5.0, "isac_sensing_cap_pct": 40.0, "isac_max_load_pct": 80.0,
                                "isac_cells": None, "isac_priority": 85}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.next_t: Dict[str, float] = {}

    def decide(self, now: float) -> List[Dict[str, Any]]:
        pol, out = self.policy(), []
        cells = pol.get("isac_cells") or sorted(self.samples)
        for cell in cells:
            s = self.samples.get(cell)
            if s is None or now < self.next_t.get(cell, float("-inf")):
                continue
            self.next_t[cell] = now + float(pol["isac_period_s"])
            if (s.load_pct or 0.0) <= float(pol["isac_max_load_pct"]):
                out.append(self._proposal(cell, "PRB_QUOTA", pol["isac_sensing_cap_pct"], pol["isac_priority"]))
        return out


class EmbbThroughput(_Kpm):
    XAPP_ID = "embb_throughput"
    A1_TYPE = ""
    DEFAULTS: Dict[str, Any] = {"embb_sst": 1, "embb_target_mbps": 20.0, "embb_cap_pct": 80.0, "embb_priority": 60}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.open: Dict[str, bool] = {}

    def decide(self, now: float) -> List[Dict[str, Any]]:
        pol, out = self.policy(), []
        for cell, s in sorted(self.samples.items()):
            embb = s.slices.get(int(pol["embb_sst"]))
            if embb is None or embb.ues == 0:
                continue
            short = embb.thp_mbps < float(pol["embb_target_mbps"])
            if short and not self.open.get(cell):
                self.open[cell] = True
                out.append(self._proposal(cell, "PRB_QUOTA", pol["embb_cap_pct"], pol["embb_priority"]))
            elif not short:
                self.open[cell] = False
        return out


class QSlice(_Kpm):
    """qSlice: protege a fatia URLLC (SST ``qs_urllc_sst``) limitando a fatia eMBB da célula.

    Entradas, todas medidas no KPM da célula: o atraso por UE (``DRB.RlcSduDelayDl``) agregado por fatia pelo SST
    que o próprio KPM informa (``DRB.NetworkSlicing.SST``; na malha fechada, o campo ``sst`` do ns-3). Não há
    componente emulado: a xApp não depende de modelo treinado, de predição nem de outra xApp.

    Regra:
    - **proteger:** atraso máximo da URLLC acima de ``qs_max_delay_ms`` -> teto eMBB ``qs_protect_cap_pct``
      (convenção da RDL: ``PRB_QUOTA`` = parcela da eMBB), prioridade ``qs_priority``;
    - **relaxar (histerese):** depois de ``qs_relax_windows`` janelas seguidas com o atraso abaixo de
      ``qs_relax_delay_frac`` do limite -> teto ``qs_relax_cap_pct``, prioridade ``qs_relax_priority``. Se a
      proteção volta em até ``qs_relax_windows`` janelas depois de relaxar, o número de janelas exigido dobra,
      até ``qs_relax_windows_max``. No S2 (semente 16908), o atraso protegido ficava em ~9 ms com limite de
      10 ms: sem histerese, o teto oscilava 25 -> 80 -> 25 % a cada ~1,4 s (comparativo das xApps, seção 3.2);
    - **recusa** (``on_result``): a proposta não aplicada devolve a célula ao estado anterior, e a xApp volta a
      propor enquanto a condição durar.

    Origem: até 2026-11-21 era ``XSliceDerivada`` (``xapp_id`` ``xslice``), uma reimplementação inspirada no xSlice
    (``peihaoY/xslice-oran``). Ela não reproduzia o xSlice, cuja decisão é de um agente PPO com GCN; por isso
    passou a ser declarada como xApp própria, com nome próprio. Faz o papel ``xslice`` do catálogo de cenários.
    """

    XAPP_ID = "qslice"
    A1_TYPE = ""  # sem tipo A1 próprio: usa os padrões
    DEFAULTS: Dict[str, Any] = {"qs_urllc_sst": 2, "qs_max_delay_ms": 10.0, "qs_protect_cap_pct": 25.0,
                                "qs_relax_cap_pct": 80.0, "qs_relax_windows": 5, "qs_relax_delay_frac": 0.7,
                                "qs_relax_windows_max": 40, "qs_priority": 90, "qs_relax_priority": 60}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.protecting: Dict[str, bool] = {}
        self.ok_windows: Dict[str, int] = {}
        self.need_windows: Dict[str, int] = {}
        self.since_relax: Dict[str, int] = {}      # janelas desde o último relaxamento
        self.pending: Dict[str, bool] = {}         # estado anterior à última proposta, até o resultado
        self.last_delay_ms: Dict[str, float] = {}  # atraso URLLC medido (para as métricas da xApp)
        self.cap_pct: Dict[str, float] = {}        # último teto proposto por célula

    def decide(self, now: float) -> List[Dict[str, Any]]:
        pol, out = self.policy(), []
        base = int(pol["qs_relax_windows"])
        limit = float(pol["qs_max_delay_ms"])
        for cell, s in sorted(self.samples.items()):
            urllc = s.slices.get(int(pol["qs_urllc_sst"]))
            if urllc is None or urllc.ues == 0 or urllc.delay_ms is None:
                continue
            self.last_delay_ms[cell] = urllc.delay_ms
            need = self.need_windows.setdefault(cell, base)
            if cell in self.since_relax:
                self.since_relax[cell] += 1
            if urllc.delay_ms > limit:
                self.ok_windows[cell] = 0
                if not self.protecting.get(cell):
                    if self.since_relax.get(cell, base + 1) <= base:      # relaxar recriou o risco
                        self.need_windows[cell] = min(2 * need, int(pol["qs_relax_windows_max"]))
                    self.pending[cell] = False
                    self.protecting[cell] = True
                    self.cap_pct[cell] = float(pol["qs_protect_cap_pct"])
                    out.append(self._proposal(cell, "PRB_QUOTA", pol["qs_protect_cap_pct"], pol["qs_priority"]))
            elif self.protecting.get(cell):
                calm = urllc.delay_ms <= float(pol["qs_relax_delay_frac"]) * limit
                self.ok_windows[cell] = self.ok_windows.get(cell, 0) + 1 if calm else 0
                if self.ok_windows[cell] >= need:
                    self.pending[cell] = True
                    self.protecting[cell] = False
                    self.ok_windows[cell] = 0
                    self.since_relax[cell] = 0
                    self.cap_pct[cell] = float(pol["qs_relax_cap_pct"])
                    out.append(self._proposal(cell, "PRB_QUOTA", pol["qs_relax_cap_pct"],
                                              pol["qs_relax_priority"]))
        return out

    def on_result(self, result: Dict[str, Any]) -> None:
        super().on_result(result)
        cell = result.get("node_id")
        if result.get("parameter") == "PRB_QUOTA" and cell in self.pending:
            self.protecting[cell] = self.pending.pop(cell)           # recusada: o teto em vigor é o anterior
            self.since_relax.pop(cell, None)
            self.ok_windows[cell] = 0
            self.cap_pct.pop(cell, None)


class CoverageCapacityOptimizer(_Kpm):
    """CCO (otimização de cobertura e capacidade, função SON do 3GPP TS 28.313): ajusta a potência da célula pela
    cobertura medida na borda.

    Entradas medidas no KPM: SINR e RSRP da servidora por UE e a potência em vigor (``tx_power_dbm``).
    - **Buraco de cobertura:** se a fração de UEs na borda (SINR abaixo de ``cco_edge_sinr_db`` ou RSRP abaixo de
      ``cco_edge_rsrp_dbm``) passa de ``cco_edge_frac``, propõe subir a potência ``cco_step_db``, até a potência
      nominal (a primeira medida) mais ``cco_max_boost_db`` e no máximo ``cco_max_tx_dbm``.
    - **Cobertura folgada:** sem UE na borda e com o 5º percentil do SINR acima de ``cco_ok_sinr_db``, propõe voltar
      um passo em direção à nominal (reduz interferência nas vizinhas).
    - Entre duas propostas da mesma célula passam ao menos ``cco_period_s``; uma recusa não muda nada, porque a
      potência atual vem sempre do KPM.

    Entra nos cenários com energia (S4, S6) como contraparte da EnergySaver em ``TX_POWER``: o conflito direto CCO
    × ES em potência é o par da triagem de Wadud et al. (arXiv 2611.13516). xApp própria: as buscas não acharam
    código público de CCO (docs/08 §10.17)."""

    XAPP_ID = "cco"
    A1_TYPE = ""
    DEFAULTS: Dict[str, Any] = {"cco_edge_sinr_db": 0.0, "cco_edge_rsrp_dbm": -115.0, "cco_edge_frac": 0.2,
                                "cco_ok_sinr_db": 10.0, "cco_step_db": 3.0, "cco_max_boost_db": 6.0,
                                "cco_max_tx_dbm": 43.0, "cco_period_s": 2.0, "cco_priority": 75}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.nominal: Dict[str, float] = {}
        self.last_t: Dict[str, float] = {}

    def decide(self, now: float) -> List[Dict[str, Any]]:
        pol, out = self.policy(), []
        for cell, s in sorted(self.samples.items()):
            if s.tx_power_dbm is None or now - self.last_t.get(cell, float("-inf")) < float(pol["cco_period_s"]):
                continue
            sinrs = sorted(u.sinr_db for u in s.ues if u.sinr_db is not None)
            if not sinrs:
                continue
            nominal = self.nominal.setdefault(cell, float(s.tx_power_dbm))
            top = min(nominal + float(pol["cco_max_boost_db"]), float(pol["cco_max_tx_dbm"]))
            edge = [u for u in s.ues if (u.sinr_db is not None and u.sinr_db < float(pol["cco_edge_sinr_db"]))
                    or u.rsrp_dbm.get(cell, 0.0) < float(pol["cco_edge_rsrp_dbm"])]
            p5 = sinrs[max(0, int(0.05 * len(sinrs)) - 1)] if len(sinrs) >= 20 else sinrs[0]
            cur = float(s.tx_power_dbm)
            if len(edge) / len(s.ues) > float(pol["cco_edge_frac"]) and cur < top:
                new = min(cur + float(pol["cco_step_db"]), top)
            elif not edge and p5 > float(pol["cco_ok_sinr_db"]) and cur > nominal:
                new = max(cur - float(pol["cco_step_db"]), nominal)
            else:
                continue
            self.last_t[cell] = now
            out.append(self._proposal(cell, "TX_POWER", round(new, 1), pol["cco_priority"]))
        return out


class UeFairnessScheduler(_Kpm):
    """Escalonador por UE (justiça × eficiência): ajusta ``SCHEDULER_WEIGHT`` da célula, que no ns-3 vira o índice de
    justiça do PF (peso / 100; 1 = PF clássico, perto de 0 = vazão igual entre os UEs; docs/08 §10.17).

    Entrada medida no KPM: a vazão por UE da fatia ``usch_sst`` (eMBB) e a carga da célula.
    - **Injusto:** índice de Jain da vazão desses UEs abaixo de ``usch_unfair`` -> peso ``usch_fair_weight`` (mais
      justiça, os UEs de borda recebem mais).
    - **Justo e carregado:** índice acima de ``usch_fair`` e carga acima de ``usch_busy_pct`` -> peso
      ``usch_pf_weight`` (PF clássico, mais eficiência).
    - Uma proposta por mudança de modo, com ``usch_period_s`` entre propostas da célula; a recusa devolve o modo
      anterior, e a xApp volta a propor.

    Faz o par fatiamento × escalonamento por UE (Sinha et al., arXiv 2610.32254) com as xApps de teto de PRB, e é a
    única xApp que propõe ``SCHEDULER_WEIGHT``, parâmetro que a RDL já controlava sem proponente. xApp própria."""

    XAPP_ID = "ue_scheduler"
    A1_TYPE = ""
    DEFAULTS: Dict[str, Any] = {"usch_sst": 1, "usch_unfair": 0.6, "usch_fair": 0.9, "usch_busy_pct": 80.0,
                                "usch_fair_weight": 20, "usch_pf_weight": 100, "usch_min_ues": 2,
                                "usch_period_s": 2.0, "usch_priority": 65}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.mode: Dict[str, str] = {}
        self.pending: Dict[str, Optional[str]] = {}
        self.last_t: Dict[str, float] = {}
        self.jain: Dict[str, float] = {}

    @staticmethod
    def jain_index(values: List[float]) -> float:
        s, q = sum(values), sum(v * v for v in values)
        return (s * s) / (len(values) * q) if q > 0 else 1.0

    def decide(self, now: float) -> List[Dict[str, Any]]:
        pol, out = self.policy(), []
        for cell, s in sorted(self.samples.items()):
            if now - self.last_t.get(cell, float("-inf")) < float(pol["usch_period_s"]):
                continue
            thp = [u.thp_mbps for u in s.ues if u.sst == int(pol["usch_sst"])]
            if len(thp) < int(pol["usch_min_ues"]):
                continue
            j = self.jain_index(thp)
            self.jain[cell] = j
            want = None
            if j < float(pol["usch_unfair"]):
                want = "justica"
            elif j > float(pol["usch_fair"]) and (s.load_pct or 0.0) > float(pol["usch_busy_pct"]):
                want = "eficiencia"
            if want is None or want == self.mode.get(cell):
                continue
            self.pending[cell] = self.mode.get(cell)
            self.mode[cell] = want
            self.last_t[cell] = now
            weight = pol["usch_fair_weight"] if want == "justica" else pol["usch_pf_weight"]
            out.append(self._proposal(cell, "SCHEDULER_WEIGHT", float(weight), pol["usch_priority"]))
        return out

    def on_result(self, result: Dict[str, Any]) -> None:
        super().on_result(result)
        cell = result.get("node_id")
        if result.get("parameter") == "SCHEDULER_WEIGHT" and cell in self.pending:
            prev = self.pending.pop(cell)
            if prev is None:
                self.mode.pop(cell, None)
            else:
                self.mode[cell] = prev


class MobilityRobustnessOptimizer(_Kpm):
    """MRO (otimização de robustez de mobilidade, função SON do 3GPP TS 28.313): ajusta a margem do evento A3 de cada
    célula (``A3_OFFSET``) pelos defeitos de handover que observa no KPM (docs/08 §10.17).

    Por célula de origem, numa janela de ``mro_window_s``:
    - **ping-pong:** o UE volta à célula de origem em até ``mro_pingpong_s`` depois de sair dela;
    - **handover prematuro:** o UE perde a conexão em até ``mro_rlf_s`` depois de sair da célula;
    - **handover tardio:** o UE perde a conexão ainda servido pela célula, sem handover nos ``mro_rlf_s`` anteriores, e
      volta por outra célula.

    A cada ``mro_period_s``, se ping-pong + prematuros superam os tardios em ``mro_min_events``, a margem sobe
    ``mro_step_db`` (até ``mro_max_db``); no caso inverso, desce (até ``mro_min_db``). A margem atual vem do KPM
    (``a3_offset_db``); sem handover automático ajustável no cenário, a xApp não propõe. Entra no S5 com
    ``--handoverAlgo=mro``, onde disputa com o Load Balancer e o TS: o par MRO × MLB do ACCoRD
    (arXiv 2605.22306). xApp própria; as buscas não acharam código público de MRO."""

    XAPP_ID = "mro"
    A1_TYPE = ""
    DEFAULTS: Dict[str, Any] = {"mro_window_s": 10.0, "mro_pingpong_s": 5.0, "mro_rlf_s": 3.0, "mro_period_s": 5.0,
                                "mro_min_events": 2, "mro_step_db": 1.0, "mro_min_db": 0.0, "mro_max_db": 10.0,
                                "mro_priority": 70}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.cell_of: Dict[str, str] = {}               # UE -> célula servidora na última janela
        self.left: Dict[str, Tuple[float, str, str]] = {}  # UE -> (t, origem, destino) do último handover
        self.lost: Dict[str, Tuple[float, str]] = {}     # UE -> (t, célula) da perda de conexão em aberto
        self.events: List[Tuple[float, str, str]] = []   # (t, célula de origem, tipo)
        self.last_t: Dict[str, float] = {}

    def _track(self, now: float, pol: Dict[str, Any]) -> None:
        current = {u.ue_id: cell for cell, s in self.samples.items() for u in s.ues}
        for ue, cell in current.items():
            prev = self.cell_of.get(ue)
            if ue in self.lost:                           # voltou depois de perder a conexão
                t_lost, src = self.lost.pop(ue)
                ho = self.left.get(ue)
                if not (ho and t_lost - ho[0] <= float(pol["mro_rlf_s"])) and cell != src:
                    self.events.append((now, src, "tardio"))
            elif prev is not None and prev != cell:
                ho = self.left.get(ue)
                if ho and ho[1] == cell and ho[2] == prev and now - ho[0] <= float(pol["mro_pingpong_s"]):
                    self.events.append((now, cell, "pingpong"))
                self.left[ue] = (now, prev, cell)
        for ue, prev in self.cell_of.items():
            if ue not in current and ue not in self.lost:  # perdeu a conexão nesta janela
                self.lost[ue] = (now, prev)
                ho = self.left.get(ue)
                if ho and ho[2] == prev and now - ho[0] <= float(pol["mro_rlf_s"]):
                    self.events.append((now, ho[1], "prematuro"))
        self.cell_of.update(current)
        for ue in list(self.cell_of):
            if ue not in current and ue in self.lost:
                del self.cell_of[ue]
        horizon = now - float(pol["mro_window_s"])
        self.events = [e for e in self.events if e[0] > horizon]

    def decide(self, now: float) -> List[Dict[str, Any]]:
        pol, out = self.policy(), []
        self._track(now, pol)
        for cell, s in sorted(self.samples.items()):
            if s.a3_offset_db is None or now - self.last_t.get(cell, float("-inf")) < float(pol["mro_period_s"]):
                continue
            kinds = [k for (_, c, k) in self.events if c == cell]
            early = kinds.count("pingpong") + kinds.count("prematuro")
            late = kinds.count("tardio")
            cur = float(s.a3_offset_db)
            if early - late >= int(pol["mro_min_events"]) and cur < float(pol["mro_max_db"]):
                new = min(cur + float(pol["mro_step_db"]), float(pol["mro_max_db"]))
            elif late - early >= int(pol["mro_min_events"]) and cur > float(pol["mro_min_db"]):
                new = max(cur - float(pol["mro_step_db"]), float(pol["mro_min_db"]))
            else:
                continue
            self.last_t[cell] = now
            self.events = [e for e in self.events if e[1] != cell]    # recomeça a contagem depois de agir
            out.append(self._proposal(cell, "A3_OFFSET", round(new, 1), pol["mro_priority"]))
        return out


class A3Probe(_Kpm):
    """xApp de teste da margem do A3 (docs/preregistros/24). Não otimiza nada e não entra em nenhum cenário de disputa.

    Mantém a margem alta em todas as células, para que se acumulem UEs com a vizinha melhor que a servidora, e a baixa
    em instantes sorteados, por ``a3p_low_s``. Só o relógio decide: nenhum KPI influi, e por isso a mudança depois de cada
    queda não se confunde com o motivo dela. O tempo de espera é sorteado em passos de uma janela; cada proposta fica no
    registro da xApp e no da RDL."""

    XAPP_ID = "a3_probe"
    A1_TYPE = ""
    DEFAULTS: Dict[str, Any] = {"a3p_start_s": 1.0, "a3p_high_db": 6.0, "a3p_low_db": 1.0, "a3p_low_s": 1.6,
                                "a3p_hold_min_s": 3.0, "a3p_hold_max_s": 5.0, "a3p_step_s": 0.2, "a3p_priority": 50}

    def __init__(self, *a, rng: Optional[random.Random] = None, **k):
        super().__init__(*a, **k)
        self.rng = rng or random.Random()
        self.next_t: Optional[float] = None
        self.high = False

    def decide(self, now: float) -> List[Dict[str, Any]]:
        pol = self.policy()
        due = float(pol["a3p_start_s"]) if self.next_t is None else self.next_t
        if not self.samples or now < due - 1e-6:
            return []
        self.high = not self.high
        step = float(pol["a3p_step_s"])
        wait = float(pol["a3p_low_s"])
        if self.high:
            low, high = (round(float(pol[k]) / step) for k in ("a3p_hold_min_s", "a3p_hold_max_s"))
            wait = self.rng.randint(low, high) * step
        self.next_t = round(now + wait, 3)
        value = pol["a3p_high_db"] if self.high else pol["a3p_low_db"]
        return [self._proposal(cell, "A3_OFFSET", value, pol["a3p_priority"]) for cell in sorted(self.samples)]
