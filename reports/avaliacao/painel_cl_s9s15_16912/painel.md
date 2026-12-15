# Painel da campanha cl_s9s15_ (semente 16912)

- **Execuções:** 21 (21 com SUCCESS); cenários ['S10', 'S11', 'S12', 'S13', 'S14', 'S15', 'S9']; baselines ['B0', 'B3', 'N12']; sementes [16912]
- **Commits:** ['23920ee', '696e554']; tempo total de execução: 283 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 780; gNBs: 42
- Handovers observados no KPM: 254; ping-pong (volta à célula em ≤ 5 s): 100
- Janelas com célula dormindo: 393; mudanças de potência: 71

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 6108
- Propostas das xApps (RMR 30000): 1532; recusas devolvidas às xApps: 1160
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 63, 21000 → RANSlicer-GreenRAN (intenção de fatia): 63, 21001 → EnergySaver-GreenRAN (limiares de energia): 63

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 42 | 99 | 6108 | 2979 | 372 | 323 | 51 | 2 | 323 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 21}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 2
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 45
- Pares e recursos: energysaver_greenran × fault_injector [estado da célula]: 2
- Resoluções da RDL por estratégia: EEVS: 330
- Tipos de conflito: INDIRECT: 324, INTER_CELL: 6
- Resoluções entre xApps legítimas: 82; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 248

## Controle da RAN

- Ações por status: APPLIED: 325, REJECTED_BY_RAN: 47
- Ações por parâmetro: CELL_STATE:APPLIED: 10, HANDOVER:APPLIED: 229, HANDOVER:REJECTED_BY_RAN: 47, PRB_QUOTA:APPLIED: 18, TX_POWER:APPLIED: 68

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: apply-all-at-window-close: 81, hrdl-pipeline: 136
- Consultas ao grafo de conhecimento: 24821; escritas: 797

## Traffic Steering original (ric-app-ts)

- a1_20008: 12, anomalias_AD_30003: 891, handoff_REST: 1408, mantidos_na_servidora: 87353, predicoes_QP_30002: 88761

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S10 | B0 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 6.091 |
| S10 | B3 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 6.091 |
| S10 | N12 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 6.091 |
| S11 | B0 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.446 |
| S11 | B3 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.446 |
| S11 | N12 | 16912 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.446 |
| S12 | B0 | 16912 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B3 | 16912 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | N12 | 16912 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S13 | B0 | 16912 | SUCCESS | 108 | 0/0 | 43 | 61 | 18 | 30.679 | 6.007 |
| S13 | B3 | 16912 | SUCCESS | 638 | 0/1 | 1 | 69 | 73 | 30.012 | 5.856 |
| S13 | N12 | 16912 | SUCCESS | 638 | 0/1 | 1 | 69 | 73 | 30.012 | 5.856 |
| S14 | B0 | 16912 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | B3 | 16912 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | N12 | 16912 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S15 | B0 | 16912 | SUCCESS | 32 | 0/0 | 0 | 28 | 20 | 0.621 | 8.284 |
| S15 | B3 | 16912 | SUCCESS | 34 | 0/0 | 0 | 25 | 20 | 0.62 | 8.282 |
| S15 | N12 | 16912 | SUCCESS | 34 | 0/0 | 0 | 25 | 20 | 0.62 | 8.282 |
| S9 | B0 | 16912 | SUCCESS | 9 | 0/0 | 0 | 9 | 10 | 0.601 | 12.141 |
| S9 | B3 | 16912 | SUCCESS | 9 | 0/0 | 0 | 9 | 10 | 0.601 | 12.141 |
| S9 | N12 | 16912 | SUCCESS | 9 | 0/0 | 0 | 9 | 10 | 0.601 | 12.141 |
