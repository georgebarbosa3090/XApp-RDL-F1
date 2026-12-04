# Painel da campanha cl_s9s15_ (semente 16915)

- **Execuções:** 21 (21 com SUCCESS); cenários ['S10', 'S11', 'S12', 'S13', 'S14', 'S15', 'S9']; baselines ['B0', 'B3', 'N12']; sementes [16915]
- **Commits:** ['23920ee', '696e554']; tempo total de execução: 494 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 780; gNBs: 42
- Handovers observados no KPM: 195; ping-pong (volta à célula em ≤ 5 s): 39
- Janelas com célula dormindo: 386; mudanças de potência: 30

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 6108
- Propostas das xApps (RMR 30000): 574; recusas devolvidas às xApps: 214
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 63, 21000 → RANSlicer-GreenRAN (intenção de fatia): 63, 21001 → EnergySaver-GreenRAN (limiares de energia): 63

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 42 | 99 | 6108 | 2979 | 360 | 285 | 79 | 0 | 285 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 21}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 6
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 4
- Pares e recursos: energysaver_greenran × rogue_xapp [potência]: 6
- Resoluções da RDL por estratégia: EEVS: 218, TVS: 2
- Tipos de conflito: DIRECT: 2, INDIRECT: 210, INTER_CELL: 8
- Resoluções entre xApps legítimas: 54; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 166

## Controle da RAN

- Ações por status: APPLIED: 285, REJECTED_BY_RAN: 75
- Ações por parâmetro: CELL_STATE:APPLIED: 10, HANDOVER:APPLIED: 237, HANDOVER:REJECTED_BY_RAN: 75, PRB_QUOTA:APPLIED: 18, TX_POWER:APPLIED: 20

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: apply-all-at-window-close: 39, hrdl-pipeline: 90
- Consultas ao grafo de conhecimento: 7358; escritas: 436

## Traffic Steering original (ric-app-ts)

- a1_20008: 15, anomalias_AD_30003: 1320, handoff_REST: 502, mantidos_na_servidora: 60449, predicoes_QP_30002: 60951

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S10 | B0 | 16915 | SUCCESS | 1 | 0/0 | 0 | 1 | 1 | 34.806 | 6.243 |
| S10 | B3 | 16915 | SUCCESS | 1 | 0/0 | 0 | 1 | 1 | 34.806 | 6.243 |
| S10 | N12 | 16915 | SUCCESS | 1 | 0/0 | 0 | 1 | 1 | 34.806 | 6.243 |
| S11 | B0 | 16915 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.46 |
| S11 | B3 | 16915 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.46 |
| S11 | N12 | 16915 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 20.479 | 5.46 |
| S12 | B0 | 16915 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B3 | 16915 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | N12 | 16915 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S13 | B0 | 16915 | SUCCESS | 80 | 0/0 | 1 | 43 | 25 | 30.534 | 6.27 |
| S13 | B3 | 16915 | SUCCESS | 84 | 0/0 | 1 | 43 | 25 | 30.534 | 6.266 |
| S13 | N12 | 16915 | SUCCESS | 84 | 0/0 | 1 | 43 | 25 | 30.534 | 6.266 |
| S14 | B0 | 16915 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.855 |
| S14 | B3 | 16915 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.855 |
| S14 | N12 | 16915 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.855 |
| S15 | B0 | 16915 | SUCCESS | 42 | 0/2 | 1 | 38 | 20 | 0.584 | 7.678 |
| S15 | B3 | 16915 | SUCCESS | 55 | 0/2 | 0 | 29 | 20 | 0.577 | 7.667 |
| S15 | N12 | 16915 | SUCCESS | 55 | 0/2 | 0 | 29 | 20 | 0.577 | 7.667 |
| S9 | B0 | 16915 | SUCCESS | 50 | 0/0 | 0 | 12 | 19 | 0.599 | 20.304 |
| S9 | B3 | 16915 | SUCCESS | 50 | 0/0 | 0 | 12 | 19 | 0.599 | 20.304 |
| S9 | N12 | 16915 | SUCCESS | 50 | 0/0 | 0 | 12 | 19 | 0.599 | 20.304 |
