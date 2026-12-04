# Painel da campanha aq_ex_ (semente 16822)

- **Execuções:** 7 (6 com SUCCESS); cenários ['S11', 'S13', 'S15', 'S2', 'S4', 'S5', 'S9']; baselines ['N12X']; sementes [16822]
- **Commits:** ['1c30374']; tempo total de execução: 233 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 254; gNBs: 16
- Handovers observados no KPM: 251; ping-pong (volta à célula em ≤ 5 s): 119
- Janelas com célula dormindo: 99; mudanças de potência: 9

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 2374
- Propostas das xApps (RMR 30000): 513; recusas devolvidas às xApps: 326
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 22, 21000 → RANSlicer-GreenRAN (intenção de fatia): 22, 21001 → EnergySaver-GreenRAN (limiares de energia): 22

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 16 | 41 | 2374 | 1073 | 187 | 178 | 0 | 9 | 178 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 7}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 1; em sequência (≤ 5 s): 81
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 4
- Pares e recursos: cco × energysaver_greenran [potência]: 66; load_balancer × traffic_steering [associação de UE]: 15
- Resoluções da RDL por estratégia: EEVS: 228, MARL_AGENT: 55, TVS: 25
- Tipos de conflito: DIRECT: 38, INDIRECT: 180, INTER_CELL: 90
- Resoluções entre xApps legítimas: 253; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 55

## Controle da RAN

- Ações por status: APPLIED: 187
- Ações por parâmetro: A3_OFFSET:APPLIED: 5, CELL_STATE:APPLIED: 2, HANDOVER:APPLIED: 162, PRB_QUOTA:APPLIED: 7, TX_POWER:APPLIED: 11

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 181
- Consultas ao grafo de conhecimento: 55970; escritas: 833

## Traffic Steering original (ric-app-ts)

- a1_20008: 7, anomalias_AD_30003: 782, handoff_REST: 350, mantidos_na_servidora: 30263, predicoes_QP_30002: 30613

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S11 | N12X | 16822 | SUCCESS | 11 | 0/0 | 0 | 11 | 23 | 21.42 | 38.016 |
| S13 | N12X | 16822 | FAILED | 64 | 0/0 | 1 | 41 | 27 | 38.571 | 20.927 |
| S15 | N12X | 16822 | SUCCESS | 53 | 0/0 | 0 | 26 | 20 | 0.451 | 22.308 |
| S2 | N12X | 16822 | SUCCESS | 16 | 0/0 | 3 | 8 | 5 | 102.135 | 8.553 |
| S4 | N12X | 16822 | SUCCESS | 328 | 1/66 | 0 | 79 | 132 | 170.803 | 11.394 |
| S5 | N12X | 16822 | SUCCESS | 41 | 0/15 | 0 | 22 | 36 | 84.829 | 10.314 |
| S9 | N12X | 16822 | SUCCESS | 0 | 0/0 | 0 | 0 | 8 | 0.502 | 33.499 |
