# Painel da campanha aq_adqp_ (semente 16801)

- **Execuções:** 3 (3 com SUCCESS); cenários ['S2', 'S4', 'S5']; baselines ['N12']; sementes [16801]
- **Commits:** ['23c728e']; tempo total de execução: 177 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 94; gNBs: 6
- Handovers observados no KPM: 39; ping-pong (volta à célula em ≤ 5 s): 15
- Janelas com célula dormindo: 0; mudanças de potência: 3

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 1094
- Propostas das xApps (RMR 30000): 55; recusas devolvidas às xApps: 20
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 11, 21000 → RANSlicer-GreenRAN (intenção de fatia): 11, 21001 → EnergySaver-GreenRAN (limiares de energia): 11

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 6 | 16 | 1094 | 547 | 35 | 35 | 0 | 0 | 35 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 3}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 2
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 5
- Pares e recursos: load_balancer × traffic_steering [associação de UE]: 2
- Resoluções da RDL por estratégia: EEVS: 34, PINGPONG_GUARD: 4
- Tipos de conflito: INDIRECT: 27, INTER_CELL: 11
- Resoluções entre xApps legítimas: 38; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 0

## Controle da RAN

- Ações por status: APPLIED: 35
- Ações por parâmetro: A3_OFFSET:APPLIED: 1, HANDOVER:APPLIED: 22, PRB_QUOTA:APPLIED: 9, TX_POWER:APPLIED: 3

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 47
- Consultas ao grafo de conhecimento: 670; escritas: 120

## Traffic Steering original (ric-app-ts)

- a1_20008: 3, anomalias_AD_30003: 523, handoff_REST: 31, mantidos_na_servidora: 3200, predicoes_QP_30002: 3231

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S2 | N12 | 16801 | SUCCESS | 26 | 0/0 | 5 | 17 | 17 | 108.947 | 10.984 |
| S4 | N12 | 16801 | SUCCESS | 14 | 0/0 | 0 | 7 | 5 | 170.86 | 7.745 |
| S5 | N12 | 16801 | SUCCESS | 15 | 0/2 | 0 | 11 | 17 | 86.238 | 10.397 |
