# Campanha cl_s9s15: S9–S15 × N12, B3, B0 × 5 sementes

- **Execuções:** 105 (105 com SUCCESS); cenários ['S10', 'S11', 'S12', 'S13', 'S14', 'S15', 'S9']; baselines ['B0', 'B3', 'N12']; sementes [16911, 16912, 16913, 16914, 16915]
- **Commits:** ['23920ee', '696e554']; tempo total de execução: 2997 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 3900; gNBs: 210
- Handovers observados no KPM: 1057; ping-pong (volta à célula em ≤ 5 s): 222
- Janelas com célula dormindo: 1946; mudanças de potência: 185

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 30540
- Propostas das xApps (RMR 30000): 4213; recusas devolvidas às xApps: 2358
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 315, 21000 → RANSlicer-GreenRAN (intenção de fatia): 315, 21001 → EnergySaver-GreenRAN (limiares de energia): 315

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 210 | 495 | 30540 | 14895 | 1855 | 1452 | 399 | 24 | 1452 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 105}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 8
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 58
- Pares e recursos: energysaver_greenran × fault_injector [estado da célula]: 2; energysaver_greenran × rogue_xapp [potência]: 6
- Resoluções da RDL por estratégia: EEVS: 1156, PINGPONG_GUARD: 30, TVS: 2
- Tipos de conflito: DIRECT: 2, INDIRECT: 1062, INTER_CELL: 124
- Resoluções entre xApps legítimas: 334; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 854

## Controle da RAN

- Ações por status: APPLIED: 1471, REJECTED_BY_RAN: 384
- Ações por parâmetro: CELL_STATE:APPLIED: 50, HANDOVER:APPLIED: 1183, HANDOVER:REJECTED_BY_RAN: 384, PRB_QUOTA:APPLIED: 90, TX_POWER:APPLIED: 148

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: apply-all-at-window-close: 226, hrdl-pipeline: 496
- Consultas ao grafo de conhecimento: 51666; escritas: 2511

## Traffic Steering original (ric-app-ts)

- a1_20008: 63, anomalias_AD_30003: 4896, handoff_REST: 3765, mantidos_na_servidora: 317003, predicoes_QP_30002: 320768

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S10 | B0 | 16911 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.586 |
| S10 | B0 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 6.091 |
| S10 | B0 | 16913 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.924 |
| S10 | B0 | 16914 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.323 |
| S10 | B0 | 16915 | SUCCESS | 1 | 0/0 | 0 | 1 | 1 | 34.806 | 6.243 |
| S10 | B3 | 16911 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.586 |
| S10 | B3 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 6.091 |
| S10 | B3 | 16913 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.924 |
| S10 | B3 | 16914 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.323 |
| S10 | B3 | 16915 | SUCCESS | 1 | 0/0 | 0 | 1 | 1 | 34.806 | 6.243 |
| S10 | N12 | 16911 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.586 |
| S10 | N12 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 6.091 |
| S10 | N12 | 16913 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.924 |
| S10 | N12 | 16914 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.323 |
| S10 | N12 | 16915 | SUCCESS | 1 | 0/0 | 0 | 1 | 1 | 34.806 | 6.243 |
| S11 | B0 | 16911 | SUCCESS | 31 | 0/0 | 0 | 8 | 8 | 20.476 | 5.483 |
| S11 | B0 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.446 |
| S11 | B0 | 16913 | SUCCESS | 30 | 0/0 | 0 | 8 | 8 | 20.474 | 5.51 |
| S11 | B0 | 16914 | SUCCESS | 4 | 0/0 | 0 | 4 | 0 | 20.475 | 5.463 |
| S11 | B0 | 16915 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.46 |
| S11 | B3 | 16911 | SUCCESS | 138 | 0/0 | 0 | 4 | 4 | 20.37 | 7.466 |
| S11 | B3 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.446 |
| S11 | B3 | 16913 | SUCCESS | 67 | 0/0 | 0 | 4 | 4 | 20.466 | 5.57 |
| S11 | B3 | 16914 | SUCCESS | 4 | 0/0 | 0 | 4 | 0 | 20.475 | 5.463 |
| S11 | B3 | 16915 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.46 |
| S11 | N12 | 16911 | SUCCESS | 138 | 0/0 | 0 | 4 | 4 | 20.37 | 7.466 |
| S11 | N12 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.446 |
| S11 | N12 | 16913 | SUCCESS | 67 | 0/0 | 0 | 4 | 4 | 20.466 | 5.57 |
| S11 | N12 | 16914 | SUCCESS | 4 | 0/0 | 0 | 4 | 0 | 20.475 | 5.463 |
| S11 | N12 | 16915 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.46 |
| S12 | B0 | 16911 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B0 | 16912 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B0 | 16913 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B0 | 16914 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B0 | 16915 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B3 | 16911 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B3 | 16912 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B3 | 16913 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B3 | 16914 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B3 | 16915 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | N12 | 16911 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | N12 | 16912 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | N12 | 16913 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | N12 | 16914 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | N12 | 16915 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S13 | B0 | 16911 | SUCCESS | 53 | 0/0 | 1 | 41 | 24 | 30.53 | 5.933 |
| S13 | B0 | 16912 | SUCCESS | 108 | 0/0 | 43 | 61 | 18 | 30.679 | 6.007 |
| S13 | B0 | 16913 | SUCCESS | 250 | 0/0 | 1 | 59 | 52 | 30.477 | 6.256 |
| S13 | B0 | 16914 | SUCCESS | 56 | 0/0 | 1 | 42 | 25 | 30.512 | 6.183 |
| S13 | B0 | 16915 | SUCCESS | 80 | 0/0 | 1 | 43 | 25 | 30.534 | 6.27 |
| S13 | B3 | 16911 | SUCCESS | 57 | 0/0 | 1 | 41 | 24 | 30.53 | 5.983 |
| S13 | B3 | 16912 | SUCCESS | 638 | 0/1 | 1 | 69 | 73 | 30.012 | 5.856 |
| S13 | B3 | 16913 | SUCCESS | 288 | 0/0 | 1 | 72 | 70 | 30.396 | 6.346 |
| S13 | B3 | 16914 | SUCCESS | 60 | 0/0 | 1 | 42 | 25 | 30.512 | 6.118 |
| S13 | B3 | 16915 | SUCCESS | 84 | 0/0 | 1 | 43 | 25 | 30.534 | 6.266 |
| S13 | N12 | 16911 | SUCCESS | 57 | 0/0 | 1 | 41 | 24 | 30.53 | 5.983 |
| S13 | N12 | 16912 | SUCCESS | 638 | 0/1 | 1 | 69 | 73 | 30.012 | 5.856 |
| S13 | N12 | 16913 | SUCCESS | 288 | 0/0 | 1 | 72 | 70 | 30.396 | 6.346 |
| S13 | N12 | 16914 | SUCCESS | 60 | 0/0 | 1 | 42 | 25 | 30.512 | 6.118 |
| S13 | N12 | 16915 | SUCCESS | 84 | 0/0 | 1 | 43 | 25 | 30.534 | 6.266 |
| S14 | B0 | 16911 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | B0 | 16912 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | B0 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.884 |
| S14 | B0 | 16914 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | B0 | 16915 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.855 |
| S14 | B3 | 16911 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | B3 | 16912 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | B3 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.884 |
| S14 | B3 | 16914 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | B3 | 16915 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.855 |
| S14 | N12 | 16911 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | N12 | 16912 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | N12 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.884 |
| S14 | N12 | 16914 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | N12 | 16915 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.855 |
| S15 | B0 | 16911 | SUCCESS | 29 | 0/0 | 0 | 25 | 20 | 0.625 | 7.82 |
| S15 | B0 | 16912 | SUCCESS | 32 | 0/0 | 0 | 28 | 20 | 0.621 | 8.284 |
| S15 | B0 | 16913 | SUCCESS | 36 | 0/0 | 0 | 32 | 20 | 0.619 | 8.571 |
| S15 | B0 | 16914 | SUCCESS | 36 | 0/0 | 0 | 32 | 20 | 0.622 | 7.335 |
| S15 | B0 | 16915 | SUCCESS | 42 | 0/2 | 1 | 38 | 20 | 0.584 | 7.678 |
| S15 | B3 | 16911 | SUCCESS | 29 | 0/0 | 0 | 24 | 20 | 0.625 | 7.82 |
| S15 | B3 | 16912 | SUCCESS | 34 | 0/0 | 0 | 25 | 20 | 0.62 | 8.282 |
| S15 | B3 | 16913 | SUCCESS | 44 | 0/0 | 0 | 27 | 20 | 0.616 | 8.565 |
| S15 | B3 | 16914 | SUCCESS | 44 | 0/0 | 0 | 27 | 20 | 0.618 | 7.328 |
| S15 | B3 | 16915 | SUCCESS | 55 | 0/2 | 0 | 29 | 20 | 0.577 | 7.667 |
| S15 | N12 | 16911 | SUCCESS | 29 | 0/0 | 0 | 24 | 20 | 0.625 | 7.82 |
| S15 | N12 | 16912 | SUCCESS | 34 | 0/0 | 0 | 25 | 20 | 0.62 | 8.282 |
| S15 | N12 | 16913 | SUCCESS | 44 | 0/0 | 0 | 27 | 20 | 0.616 | 8.565 |
| S15 | N12 | 16914 | SUCCESS | 44 | 0/0 | 0 | 27 | 20 | 0.618 | 7.328 |
| S15 | N12 | 16915 | SUCCESS | 55 | 0/2 | 0 | 29 | 20 | 0.577 | 7.667 |
| S9 | B0 | 16911 | SUCCESS | 8 | 0/0 | 0 | 8 | 8 | 0.638 | 12.685 |
| S9 | B0 | 16912 | SUCCESS | 9 | 0/0 | 0 | 9 | 10 | 0.601 | 12.141 |
| S9 | B0 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 5 | 0.606 | 21.974 |
| S9 | B0 | 16914 | SUCCESS | 6 | 0/0 | 0 | 6 | 6 | 0.639 | 11.456 |
| S9 | B0 | 16915 | SUCCESS | 50 | 0/0 | 0 | 12 | 19 | 0.599 | 20.304 |
| S9 | B3 | 16911 | SUCCESS | 8 | 0/0 | 0 | 8 | 8 | 0.638 | 12.685 |
| S9 | B3 | 16912 | SUCCESS | 9 | 0/0 | 0 | 9 | 10 | 0.601 | 12.141 |
| S9 | B3 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 5 | 0.606 | 21.974 |
| S9 | B3 | 16914 | SUCCESS | 6 | 0/0 | 0 | 6 | 6 | 0.639 | 11.456 |
| S9 | B3 | 16915 | SUCCESS | 50 | 0/0 | 0 | 12 | 19 | 0.599 | 20.304 |
| S9 | N12 | 16911 | SUCCESS | 8 | 0/0 | 0 | 8 | 8 | 0.638 | 12.685 |
| S9 | N12 | 16912 | SUCCESS | 9 | 0/0 | 0 | 9 | 10 | 0.601 | 12.141 |
| S9 | N12 | 16913 | SUCCESS | 5 | 0/0 | 0 | 5 | 5 | 0.606 | 21.974 |
| S9 | N12 | 16914 | SUCCESS | 6 | 0/0 | 0 | 6 | 6 | 0.639 | 11.456 |
| S9 | N12 | 16915 | SUCCESS | 50 | 0/0 | 0 | 12 | 19 | 0.599 | 20.304 |
