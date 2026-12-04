# Painel da campanha aq_ex_ (semente 16823)

- **Execuções:** 7 (6 com SUCCESS); cenários ['S11', 'S13', 'S15', 'S2', 'S4', 'S5', 'S9']; baselines ['N12X']; sementes [16823]
- **Commits:** ['1c30374']; tempo total de execução: 240 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 254; gNBs: 16
- Handovers observados no KPM: 251; ping-pong (volta à célula em ≤ 5 s): 111
- Janelas com célula dormindo: 18; mudanças de potência: 9

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 2419
- Propostas das xApps (RMR 30000): 799; recusas devolvidas às xApps: 587
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 22, 21000 → RANSlicer-GreenRAN (intenção de fatia): 22, 21001 → EnergySaver-GreenRAN (limiares de energia): 22

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 16 | 41 | 2419 | 1088 | 212 | 206 | 5 | 1 | 206 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 7}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 9
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 3
- Pares e recursos: load_balancer × traffic_steering [associação de UE]: 9
- Resoluções da RDL por estratégia: EEVS: 220, MARL_AGENT: 31
- Tipos de conflito: INDIRECT: 173, INTER_CELL: 78
- Resoluções entre xApps legítimas: 167; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 84

## Controle da RAN

- Ações por status: APPLIED: 207, REJECTED_BY_RAN: 5
- Ações por parâmetro: A3_OFFSET:APPLIED: 3, CELL_STATE:APPLIED: 1, HANDOVER:APPLIED: 185, HANDOVER:REJECTED_BY_RAN: 5, PRB_QUOTA:APPLIED: 7, TX_POWER:APPLIED: 11

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 151
- Consultas ao grafo de conhecimento: 21791; escritas: 671

## Traffic Steering original (ric-app-ts)

- a1_20008: 7, anomalias_AD_30003: 802, handoff_REST: 715, mantidos_na_servidora: 28415, predicoes_QP_30002: 29130

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S11 | N12X | 16823 | SUCCESS | 11 | 0/0 | 0 | 11 | 22 | 21.019 | 50.942 |
| S13 | N12X | 16823 | FAILED | 134 | 0/0 | 0 | 42 | 40 | 36.04 | 23.48 |
| S15 | N12X | 16823 | SUCCESS | 54 | 0/0 | 0 | 26 | 22 | 0.462 | 33.723 |
| S2 | N12X | 16823 | SUCCESS | 26 | 0/0 | 3 | 13 | 12 | 135.319 | 11.06 |
| S4 | N12X | 16823 | SUCCESS | 346 | 0/0 | 0 | 51 | 97 | 157.401 | 11.865 |
| S5 | N12X | 16823 | SUCCESS | 18 | 0/9 | 0 | 12 | 23 | 90.016 | 10.704 |
| S9 | N12X | 16823 | SUCCESS | 210 | 0/0 | 0 | 52 | 35 | 0.522 | 29.054 |
