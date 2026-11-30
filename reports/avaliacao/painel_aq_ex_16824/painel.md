# Painel da campanha aq_ex_ (semente 16824)

- **Execuções:** 7 (6 com SUCCESS); cenários ['S11', 'S13', 'S15', 'S2', 'S4', 'S5', 'S9']; baselines ['N12X']; sementes [16824]
- **Commits:** ['1c30374']; tempo total de execução: 343 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 254; gNBs: 16
- Handovers observados no KPM: 160; ping-pong (volta à célula em ≤ 5 s): 34
- Janelas com célula dormindo: 99; mudanças de potência: 7

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 2374
- Propostas das xApps (RMR 30000): 371; recusas devolvidas às xApps: 226
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 22, 21000 → RANSlicer-GreenRAN (intenção de fatia): 22, 21001 → EnergySaver-GreenRAN (limiares de energia): 22

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 16 | 41 | 2374 | 1073 | 145 | 137 | 0 | 8 | 137 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 7}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 4
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 5
- Pares e recursos: load_balancer × traffic_steering [associação de UE]: 4
- Resoluções da RDL por estratégia: EEVS: 150, MARL_AGENT: 25, PINGPONG_GUARD: 1
- Tipos de conflito: INDIRECT: 115, INTER_CELL: 61
- Resoluções entre xApps legítimas: 124; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 52

## Controle da RAN

- Ações por status: APPLIED: 145
- Ações por parâmetro: A3_OFFSET:APPLIED: 4, CELL_STATE:APPLIED: 2, HANDOVER:APPLIED: 122, PRB_QUOTA:APPLIED: 9, TX_POWER:APPLIED: 8

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 125
- Consultas ao grafo de conhecimento: 17557; escritas: 494

## Traffic Steering original (ric-app-ts)

- a1_20008: 7, anomalias_AD_30003: 717, handoff_REST: 286, mantidos_na_servidora: 24582, predicoes_QP_30002: 24868

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S11 | N12X | 16824 | SUCCESS | 16 | 0/3 | 0 | 16 | 26 | 18.402 | 48.315 |
| S13 | N12X | 16824 | FAILED | 56 | 0/0 | 0 | 31 | 18 | 36.682 | 37.14 |
| S15 | N12X | 16824 | SUCCESS | 56 | 0/0 | 0 | 26 | 20 | 0.438 | 84.204 |
| S2 | N12X | 16824 | SUCCESS | 21 | 0/0 | 5 | 16 | 8 | 135.883 | 10.714 |
| S4 | N12X | 16824 | SUCCESS | 192 | 0/0 | 0 | 41 | 49 | 137.4 | 10.027 |
| S5 | N12X | 16824 | SUCCESS | 23 | 0/1 | 0 | 14 | 30 | 88.151 | 14.571 |
| S9 | N12X | 16824 | SUCCESS | 7 | 0/0 | 0 | 1 | 9 | 0.516 | 30.498 |
