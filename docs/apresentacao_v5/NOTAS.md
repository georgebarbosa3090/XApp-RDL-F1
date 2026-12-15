# Notas para a apresentação v5 e o relatório da campanha S0–S8 com SDL

Pedidos do autor (2026-12-02), na ordem em que vieram. Tudo aqui entra na v5 e no relatório.

## Escopo

- Só os cenários **S0–S8**. Nada de G1, G2, S9–S15 (sai, por exemplo, o slide 26 da v4).
- Remover dados desnecessários (receitas de instalação dos slides 34–38 da v4 e o que não for resultado de S0–S8).
- Prioridade à **malha fechada** para validar a cadeia E2.
- Exceção (pedido de 2026-12-04): um slide com as topologias de S9–S15, G1 e G2, em tema claro, marcado como
  generalização para a Fase 2 (CA-RDL), fora dos resultados. As topologias de S0–S8 entram na seção de cenários.

## Didática

- Fórmulas (TVS, EEVS) com: a ideia em uma frase; a fórmula com legenda de cada símbolo; de onde vem cada nota;
  um exemplo resolvido com uma decisão real da campanha, com os pesos padrão e com os da política A1; o que cada
  termo favorece ou pune, em linguagem de operador.
- Pesos confirmados no código (`src/core/reasoning.py`): TVS 0,40 SLA + 0,25 vazão + 0,15 energia + 0,10 estabilidade
  + 0,10 prioridade; EEVS 0,45 Q + 0,20 E + 0,15 J − 0,35 V. A política A1 20001 troca SLA/QoS e energia
  (`src/rdl_xapp.py`: `sla_weight` → `w_sla` e `w_qos_ind`; `energy_weight` → `w_energy` e `w_energy_ind`).

## Gráficos (melhorar e acrescentar, com insights da campanha)

Cadeia E2 por cenário; funil propostas → conflitos → Controls → ACKs; vazão por fatia antes/depois do Control;
latência do ACK; notas do TVS por perfil de política; chaves da RDL no DBaaS ao longo da campanha; atraso da
simulação em relação ao tempo real. Paleta validada do guia de visualização, um eixo por gráfico, rótulos diretos.

## Políticas A1 (slide sucinto + seção no relatório)

Ativas no A1 Mediator às 14:10 (`experiments/campanha_sdl_20261202/estado_antes/a1_politicas.json`):

| Tipo | Instância (publicada por) | Valores | O que faz |
| :-- | :-- | :-- | :-- |
| 20000 Governança da RDL | `rdl-governance` (rApp de governança) | `xapp_modes: []`, `xapp_priority_caps: []` | modo restrito por xApp e teto de prioridade; vazia, sem efeito |
| 20001 Pesos da RDL | `greenran-rdl` (rApp GreenRAN) | SLA 0,6; energia 0,1; `allow_neighbor_sleep` false; `low_power_threshold_dbm` 10 | perfil diurno; à noite (22–6 h) SLA 0,35 e energia 0,45 |
| 20002 Modelo da RDL-N2 | nenhuma | — | sem instância |
| 21000 Intenção do RANSlicer | `greenran-ranslicer` (rApp GreenRAN) | eMBB ≥ 30 Mb/s e ≤ 100 ms; margem 15 %; piso mMTC 10 %; política aprendida desligada | teto de PRB da eMBB; o piso mMTC limita o teto a 90 % (o 90 % da S8 9402) |
| 21001 EnergySaver | `greenran-energysaver` (rApp GreenRAN) | dorme < 15 % de carga entre 22 e 6 h; acorda > 60 %; mínimo 1 célula; potência reduzida 30 dBm | quando e quanto a EnergySaver propõe |
| 20008 Limiar do TS | `ts-limiar` (TS original) | 5 % | handover só se a vazão prevista na vizinha superar a atual em mais de 5 % |

TVS do S8 (xSlice 25 %, prioridade 90 × eMBB 80 %, prioridade 60), calculado com o código da bancada:

| Pesos | xSlice | eMBB | Vencedor |
| :-- | :-- | :-- | :-- |
| Padrão, sem A1 | 0,7075 | 0,7200 | eMBB (URLLC cortada) |
| A1 diurna (ativa) | 0,8358 | 0,8467 | eMBB (URLLC cortada) |
| A1 diurna + `urllc_priority_boost` 50 | 0,8458 | 0,8467 | eMBB |
| A1 "SLA em risco" (0,75 / 0,10) | 0,9633 | 0,9592 | xSlice (URLLC protegida) |
| A1 noturna (0,35 / 0,45) | 0,9150 | 0,8225 | xSlice (URLLC protegida) |

- A política diurna não protege a URLLC (a eMBB vence por 0,011).
- `urllc_priority_boost` é inócuo aqui: a nota de prioridade tem teto 1,0, então prioridade 90 ganha no máximo +0,01.
- Protegem a URLLC: o modo "SLA em risco" do rApp e, por efeito colateral, o perfil noturno (peso de energia
  favorece o teto menor).
- O modo "SLA em risco" exige o rApp vivo. No modo `catalog` os rApps caem (o `/governance` e o `/kg` da kpm-probe
  respondem 503 porque o decisor persistente só existe no modo `xapps`), e as políticas ficam congeladas no perfil diurno.
- 21000: só age no modo `xapps` (S8 9402: 90/10; 9403: 55/45 sem mudança de vazão). 21001: campanha de dia, sem
  proposta de energia. 20008: NORI com um gNB, sem handover. 20000: vazia.
- Pendente: refazer todas as decisões da campanha com pesos padrão e com os da A1; onde o vencedor mudar, medir
  a diferença na RAN e nos UEs.

## Modos de execução no NORI (explicar na v5 e no relatório)

No NORI, o "cenário" (S0 a S8) não muda a rede simulada. O programa do NORI é sempre o mesmo: 1 gNB, 2 UEs e cota
de PRB como único controle. O que muda entre cenários é de onde vêm as propostas:

| Modo | De onde vêm as propostas | O que valida |
| :-- | :-- | :-- |
| `xapps` (malha fechada) | as xApps reais leem o KPM e propõem | a malha fechada completa. Nesse modo S0 a S7 seriam 8 cópias do mesmo experimento, porque o cenário é só um rótulo. Por isso só o S8 roda aqui |
| `catalog` | as propostas conflitantes do catálogo de cada cenário (S0 sem conflito, S1 conflito direto, S7 xApp rogue…), decididas pela RDL sobre o KPM real | a cadeia E2 real de cada conflito S0–S8: KPM → decisão → Control → ACK → KPM (o "E2 real no NORI" da v4). As propostas não vêm de xApps vivas, e S3–S5 não têm controle atuável (potência e handover) |

Malha fechada para S0–S7 exige portar as topologias desses cenários para o NORI multicélula (patch 0003, que hoje
só tem G1–G3 e S9–S15).

## Achados operacionais da campanha

- rApps e export do grafo em erro no modo `catalog` (503 no `/governance` e no `/kg`; os rApps não tratam o 503).
- Checagem de ordem do RtMgr intermitente (tabela `12001 -> E2Mgr` não encontrada); a campanha repete a execução.
- A espera "NORI livre" do script da campanha travava porque o `pgrep -f "ns3 run"` encontrava o próprio `sh -c`;
  corrigido com `pgrep -f "[n]s3 run"`.

## Patches e melhorias desde a v4 (18/11)

NORI 0001–0004; RtMgr 0.9.6 (rotas de ACK/Failure só para quem declara); A1-PMS (JDK 17 no cgroup v2); Release I → J
com adaptador A1 oficial; kubeadm; xApps, TS com AD/QP e rApps em pods; grafo da RDL no Neo4j; SDL obrigatório
(PR #8); NORI em Ubuntu 22.04 (achado 80), detecção cumulativa de patches (PR #10, achado 82) e cache do apt (PR #9);
ordem de subida (PR #5); ES-GR/TS-GR (PR #6); CI do Helm (PR #4); limpeza de dados (PR #7); melhorias de RDL e
xApps de 19–26/11 (proteção do handover recente, Load Balancer parcial com filtro de RSRP, MRO, CCO, escalonador
por UE, qSlice, RANSlicer com medida ausente, EnergySaver sem aumento de potência, Beamformer ativo, AD/QP originais,
QP por UE com margem conformal).

## EEVS do S2 (reserva R de 80 % de PRB, prioridade 90 × handover H do TS, prioridade 80), pelo código da bancada

Agregação padrão da bancada: **aditiva** (`RDL_EEVS_AGGREGATION`, padrão `additive` em `src/core/reasoning.py`).

| Pesos | Agregação | U({R}) | U({H}) | U({R,H}) | Vence |
| :-- | :-- | :-- | :-- | :-- | :-- |
| padrão | média | 0,6843 | 0,5223 | 0,6626 | só a reserva |
| padrão | aditiva | 0,4301 | 0,2670 | 0,6626 | reserva + handover |
| A1 diurna | média | 0,7847 | 0,5853 | 0,7450 | só a reserva |
| A1 diurna | aditiva | 0,4846 | 0,2949 | 0,7450 | reserva + handover |
| A1 noturna | média | 0,7030 | 0,5903 | 0,7055 | reserva + handover |
| A1 noturna | aditiva | 0,4366 | 0,3034 | 0,7055 | reserva + handover |

Q, E, J, V por subconjunto: {R} 0,980/0,467/1,000/0 (média) ou 0,519/0,233 (aditiva); {H} 0,820/0,600/1,000/0,333
(média) ou 0,386/0,300 (aditiva); {R,H} 0,905/0,533/0,992/0. No NORI (1 gNB) o handover não é atuável.

## Malha fechada S8 (fase 1): sequência de Controls

Na 9601: Control 1 na 12.ª Indication (~6,6 s) com 90/10 (`ranslicer_greenran` vence `embb_throughput` 80 e
`isac_radar` 40, conflito DIRECT); Control 2 na 14.ª (~7,6 s) com 40/60 (`isac_radar` sozinha) e assim até 24
Controls, todos com ACK. A regra v6 mede o Control 1, mas a janela "depois" (8,6–12,6 s) já está sob o Control 2:
o INCONSISTENT é do método (efeito de uma sequência atribuído ao primeiro Control). Com 40/60 a vazão das duas
fatias fica em 151,5 Mb/s (tetos não restringem nessa carga).

## Fase 1 (malha fechada S8, 9601–9610): resultados já medidos

- 10/10 cadeias E2 completas; certificação (11 execuções: 10 da malha fechada + S0/9501): G0, G1, G3 CERTIFIED;
  G4 CERTIFIED (1 cadeia: S0/9501, catálogo, URLLC 151,5 → 76,4 Mb/s com teto de 20 %); "cadeia closed-loop
  validada: SIM" (`reports/certification/certificate_20261202T175137Z.md`); G5 não certificado.
- Regra v6 na malha fechada: INCONSISTENT ou NOT_TESTABLE em todas, porque o Control seguinte (a `isac_radar`
  propõe 40 % a cada ~2 Indications) cai dentro da janela "depois" do primeiro Control.
- Efeito por Control (vazão enquanto a cota vigorou, ≥ 1,5 s; leitura adicional, não regra do certificador):
  teto URLLC 10 % → 37,5 Mb/s (9603 e 9608; a v6 previa 37,46); teto 20 % → 76,4 Mb/s (S0/9501); 36 % → 137,1;
  eMBB 31 % → 118,3; ≥ ~40 % satura em 151,5 Mb/s (tráfego oferecido). Curva ~3,75 Mb/s por ponto de PRB.
- SDL: chaves da RDL no DBaaS 80 → 320 (action_proposals 59 → 262; decisions 7 → 18; conflict_* 7 → 18;
  rejection 7 → 22).
- Grafo (Neo4j): 111 → 487 nós `RdlNode`; GOVERNS/SELECTED 61 → 247; PROPOSED/TARGETS 27 → 206; INVOLVES 8 → 35;
  RESOLVED_BY 3 → 14; AFFECTS 22 → 22.
- rApps: em CrashLoopBackOff durante o modo `catalog` (7–8 reinícios); voltaram no modo `xapps` e republicaram
  20001, 21000 e 21001 (HTTP 200, 14:25). Políticas inalteradas (perfil diurno; o rApp não detectou SLA em risco).

## Fase 2: particularidade da S6/9501

`nori_S6_B3_seed9501` rodou às 14:14–14:16 (17:14:01Z–17:16:48Z) no primeiro laço, interrompido por mim; o
NORI concluiu a simulação. Na fase 2 o `run.sh` do NORI recusou repetir (código 73, pasta já existente) e o
`run_nori_scenario.sh` coletou a evidência dessa execução: modo catalog, cenário S6, commit `cd7dbbe`, SUCCESS,
cadeia completa, tshark de acordo. Teto URLLC 15 % → 56,25 Mb/s; v5 CONSISTENT (erro 1,2 %), v6 CONSISTENT (0,0 %).

## Recusas no SDL e decisões do catálogo (semente 9501)

- S7: as 2 propostas da `rogue_xapp` recusadas com `reason: SAFETY` ("PRB_QUOTA out of bounds (0.0-100.0)" e
  "TX Power out of bounds (-10.0-43.0 dBm)") gravadas no DBaaS; a xSlice (70 %) passa. Sem conflito: a barreira
  age antes da arbitragem.
- S8 catálogo: vence `embb_throughput` (80 %) → URLLC 20 %, como o TVS com a A1 diurna prevê.
- S2: reserva + handover selecionados (EEVS aditivo), handover não atuável no NORI.
- S3, S4, S5: conflito decidido (DIRECT, INTER_CELL, INTER_CELL), "nenhuma ação selecionada é atuável no NORI".
- S6: 8 propostas, 5 selecionadas, 3 não selecionadas, 4 não atuáveis; 3 conflitos diretos e 1 indireto.
- A decisão registra `a1_policy` (SLA 0,6; energia 0,1: a política foi aplicada) e `decision_wall_ms`.
- Chaves de recusa no DBaaS usam o `action_id`: a mesma proposta do catálogo recusada em execuções seguidas
  sobrescreve a chave (contagem de recusas distintas, não de ocorrências).

## Diagramas da RDL em dois níveis (pedido de 2026-12-15)

Três slides depois de "Arquitetura da simulação (2/2)": a arquitetura geral (Non-RT RIC, Near-RT RIC Release J,
RDL-N1 e RDL-N2, bancada NORI e pilha nativa), a sequência de uma decisão da RDL-N2 e a sequência do treino do
MAPPO. São desenhados em TikZ em `diagramas_rdl_n1_n2.tex`, tirados do código (`cardl/hierarchy.py`,
`cardl/engine.py`, `cardl/marl/train.py` e `cardl/marl/mappo.py` da Fase 2; `src/rdl_xapp.py` da Fase 1), com o
mesmo conteúdo dos diagramas mermaid do docs/01 da Fase 2 (§1.1, §5.1 e §5.2).
