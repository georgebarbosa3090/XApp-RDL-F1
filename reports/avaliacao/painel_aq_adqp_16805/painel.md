# Painel da campanha aq_adqp_ (semente 16805)

- **Execuções:** 3 (3 com SUCCESS); cenários ['S2', 'S4', 'S5']; baselines ['N12']; sementes [16805]
- **Commits:** ['23c728e']; tempo total de execução: 172 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 94; gNBs: 6
- Handovers observados no KPM: 32; ping-pong (volta à célula em ≤ 5 s): 1
- Janelas com célula dormindo: 0; mudanças de potência: 2

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 1094
- Propostas das xApps (RMR 30000): 54; recusas devolvidas às xApps: 32
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 11, 21000 → RANSlicer-GreenRAN (intenção de fatia): 11, 21001 → EnergySaver-GreenRAN (limiares de energia): 11

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 6 | 16 | 1094 | 547 | 22 | 22 | 0 | 0 | 22 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 3}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 1
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 1
- Pares e recursos: load_balancer × traffic_steering [associação de UE]: 1
- Resoluções da RDL por estratégia: EEVS: 46
- Tipos de conflito: INDIRECT: 15, INTER_CELL: 31
- Resoluções entre xApps legítimas: 46; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 0

## Controle da RAN

- Ações por status: APPLIED: 22
- Ações por parâmetro: A3_OFFSET:APPLIED: 2, HANDOVER:APPLIED: 13, PRB_QUOTA:APPLIED: 5, TX_POWER:APPLIED: 2

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 50
- Consultas ao grafo de conhecimento: 1652; escritas: 142

## Traffic Steering original (ric-app-ts)

- a1_20008: 3, anomalias_AD_30003: 467, handoff_REST: 18, mantidos_na_servidora: 2046, predicoes_QP_30002: 2064

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S2 | N12 | 16805 | SUCCESS | 8 | 0/0 | 1 | 7 | 5 | 116.427 | 10.185 |
| S4 | N12 | 16805 | SUCCESS | 35 | 0/0 | 0 | 4 | 3 | 188.472 | 7.517 |
| S5 | N12 | 16805 | SUCCESS | 11 | 0/1 | 0 | 11 | 24 | 94.018 | 7.613 |
