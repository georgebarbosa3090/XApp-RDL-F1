# Painel da campanha aq_ex_ (semente 16821)

- **Execuções:** 7 (7 com SUCCESS); cenários ['S11', 'S13', 'S15', 'S2', 'S4', 'S5', 'S9']; baselines ['N12X']; sementes [16821]
- **Commits:** ['1c30374']; tempo total de execução: 650 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 254; gNBs: 16
- Handovers observados no KPM: 224; ping-pong (volta à célula em ≤ 5 s): 67
- Janelas com célula dormindo: 169; mudanças de potência: 11

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 2584
- Propostas das xApps (RMR 30000): 613; recusas devolvidas às xApps: 428
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 23, 21000 → RANSlicer-GreenRAN (intenção de fatia): 23, 21001 → EnergySaver-GreenRAN (limiares de energia): 23

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 16 | 41 | 2584 | 1143 | 185 | 176 | 9 | 0 | 176 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 7}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 1
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 1
- Pares e recursos: load_balancer × traffic_steering [associação de UE]: 1
- Resoluções da RDL por estratégia: EEVS: 289, MARL_AGENT: 34
- Tipos de conflito: INDIRECT: 212, INTER_CELL: 111
- Resoluções entre xApps legítimas: 209; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 114

## Controle da RAN

- Ações por status: APPLIED: 176, REJECTED_BY_RAN: 9
- Ações por parâmetro: A3_OFFSET:APPLIED: 3, CELL_STATE:APPLIED: 2, HANDOVER:APPLIED: 157, HANDOVER:REJECTED_BY_RAN: 9, PRB_QUOTA:APPLIED: 1, TX_POWER:APPLIED: 13

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 188
- Consultas ao grafo de conhecimento: 47800; escritas: 853

## Traffic Steering original (ric-app-ts)

- a1_20008: 7, anomalias_AD_30003: 854, handoff_REST: 533, mantidos_na_servidora: 24561, predicoes_QP_30002: 25094

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S11 | N12X | 16821 | SUCCESS | 17 | 0/0 | 0 | 17 | 20 | 20.838 | 72.684 |
| S13 | N12X | 16821 | SUCCESS | 163 | 0/0 | 1 | 38 | 48 | 29.927 | 29.819 |
| S15 | N12X | 16821 | SUCCESS | 54 | 0/0 | 0 | 25 | 20 | 0.455 | 38.374 |
| S2 | N12X | 16821 | SUCCESS | 96 | 0/0 | 0 | 16 | 19 | 79.862 | 16.388 |
| S4 | N12X | 16821 | SUCCESS | 177 | 0/0 | 0 | 27 | 50 | 174.138 | 13.127 |
| S5 | N12X | 16821 | SUCCESS | 15 | 0/1 | 0 | 10 | 30 | 92.01 | 7.82 |
| S9 | N12X | 16821 | SUCCESS | 91 | 0/0 | 0 | 43 | 37 | 0.537 | 27.535 |
