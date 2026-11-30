# Painel da campanha cl_s9s15_ (semente 16913)

- **Execuções:** 21 (21 com SUCCESS); cenários ['S10', 'S11', 'S12', 'S13', 'S14', 'S15', 'S9']; baselines ['B0', 'B3', 'N12']; sementes [16913]
- **Commits:** ['23920ee', '696e554']; tempo total de execução: 399 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 780; gNBs: 42
- Handovers observados no KPM: 283; ping-pong (volta à célula em ≤ 5 s): 83
- Janelas com célula dormindo: 393; mudanças de potência: 28

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 6108
- Propostas das xApps (RMR 30000): 1150; recusas devolvidas às xApps: 596
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 63, 21000 → RANSlicer-GreenRAN (intenção de fatia): 63, 21001 → EnergySaver-GreenRAN (limiares de energia): 63

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 42 | 99 | 6108 | 2979 | 554 | 336 | 212 | 10 | 336 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 21}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 0
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 3
- Pares e recursos: nenhum
- Resoluções da RDL por estratégia: EEVS: 264, PINGPONG_GUARD: 6
- Tipos de conflito: INDIRECT: 196, INTER_CELL: 74
- Resoluções entre xApps legítimas: 68; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 202

## Controle da RAN

- Ações por status: APPLIED: 341, REJECTED_BY_RAN: 213
- Ações por parâmetro: CELL_STATE:APPLIED: 10, HANDOVER:APPLIED: 289, HANDOVER:REJECTED_BY_RAN: 213, PRB_QUOTA:APPLIED: 18, TX_POWER:APPLIED: 24

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: apply-all-at-window-close: 49, hrdl-pipeline: 114
- Consultas ao grafo de conhecimento: 8462; escritas: 558

## Traffic Steering original (ric-app-ts)

- a1_20008: 12, anomalias_AD_30003: 924, handoff_REST: 1058, mantidos_na_servidora: 65021, predicoes_QP_30002: 66079

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S10 | B0 | 16913 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.924 |
| S10 | B3 | 16913 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.924 |
| S10 | N12 | 16913 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.924 |
| S11 | B0 | 16913 | SUCCESS | 30 | 0/0 | 0 | 8 | 8 | 20.474 | 5.51 |
| S11 | B3 | 16913 | SUCCESS | 67 | 0/0 | 0 | 4 | 4 | 20.466 | 5.57 |
| S11 | N12 | 16913 | SUCCESS | 67 | 0/0 | 0 | 4 | 4 | 20.466 | 5.57 |
| S12 | B0 | 16913 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B3 | 16913 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | N12 | 16913 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S13 | B0 | 16913 | SUCCESS | 250 | 0/0 | 1 | 59 | 52 | 30.477 | 6.256 |
| S13 | B3 | 16913 | SUCCESS | 288 | 0/0 | 1 | 72 | 70 | 30.396 | 6.346 |
| S13 | N12 | 16913 | SUCCESS | 288 | 0/0 | 1 | 72 | 70 | 30.396 | 6.346 |
| S14 | B0 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.884 |
| S14 | B3 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.884 |
| S14 | N12 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.884 |
| S15 | B0 | 16913 | SUCCESS | 36 | 0/0 | 0 | 32 | 20 | 0.619 | 8.571 |
| S15 | B3 | 16913 | SUCCESS | 44 | 0/0 | 0 | 27 | 20 | 0.616 | 8.565 |
| S15 | N12 | 16913 | SUCCESS | 44 | 0/0 | 0 | 27 | 20 | 0.616 | 8.565 |
| S9 | B0 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 5 | 0.606 | 21.974 |
| S9 | B3 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 5 | 0.606 | 21.974 |
| S9 | N12 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 5 | 0.606 | 21.974 |
