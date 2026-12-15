# Painel da campanha cl_s9s15_ (semente 16911)

- **Execuções:** 21 (21 com SUCCESS); cenários ['S10', 'S11', 'S12', 'S13', 'S14', 'S15', 'S9']; baselines ['B0', 'B3', 'N12']; sementes [16911]
- **Commits:** ['23920ee', '696e554']; tempo total de execução: 438 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 780; gNBs: 42
- Handovers observados no KPM: 172; ping-pong (volta à célula em ≤ 5 s): 0
- Janelas com célula dormindo: 393; mudanças de potência: 28

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 6108
- Propostas das xApps (RMR 30000): 606; recusas devolvidas às xApps: 314
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 63, 21000 → RANSlicer-GreenRAN (intenção de fatia): 63, 21001 → EnergySaver-GreenRAN (limiares de energia): 63

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 42 | 99 | 6108 | 2979 | 292 | 257 | 39 | 0 | 257 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 21}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 0
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 3
- Pares e recursos: nenhum
- Resoluções da RDL por estratégia: EEVS: 152, PINGPONG_GUARD: 24
- Tipos de conflito: INDIRECT: 146, INTER_CELL: 30
- Resoluções entre xApps legítimas: 76; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 100

## Controle da RAN

- Ações por status: APPLIED: 257, REJECTED_BY_RAN: 35
- Ações por parâmetro: CELL_STATE:APPLIED: 10, HANDOVER:APPLIED: 211, HANDOVER:REJECTED_BY_RAN: 35, PRB_QUOTA:APPLIED: 18, TX_POWER:APPLIED: 18

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: apply-all-at-window-close: 25, hrdl-pipeline: 80
- Consultas ao grafo de conhecimento: 4844; escritas: 344

## Traffic Steering original (ric-app-ts)

- a1_20008: 12, anomalias_AD_30003: 873, handoff_REST: 526, mantidos_na_servidora: 52356, predicoes_QP_30002: 52882

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S10 | B0 | 16911 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.586 |
| S10 | B3 | 16911 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.586 |
| S10 | N12 | 16911 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.586 |
| S11 | B0 | 16911 | SUCCESS | 31 | 0/0 | 0 | 8 | 8 | 20.476 | 5.483 |
| S11 | B3 | 16911 | SUCCESS | 138 | 0/0 | 0 | 4 | 4 | 20.37 | 7.466 |
| S11 | N12 | 16911 | SUCCESS | 138 | 0/0 | 0 | 4 | 4 | 20.37 | 7.466 |
| S12 | B0 | 16911 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B3 | 16911 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | N12 | 16911 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S13 | B0 | 16911 | SUCCESS | 53 | 0/0 | 1 | 41 | 24 | 30.53 | 5.933 |
| S13 | B3 | 16911 | SUCCESS | 57 | 0/0 | 1 | 41 | 24 | 30.53 | 5.983 |
| S13 | N12 | 16911 | SUCCESS | 57 | 0/0 | 1 | 41 | 24 | 30.53 | 5.983 |
| S14 | B0 | 16911 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | B3 | 16911 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | N12 | 16911 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S15 | B0 | 16911 | SUCCESS | 29 | 0/0 | 0 | 25 | 20 | 0.625 | 7.82 |
| S15 | B3 | 16911 | SUCCESS | 29 | 0/0 | 0 | 24 | 20 | 0.625 | 7.82 |
| S15 | N12 | 16911 | SUCCESS | 29 | 0/0 | 0 | 24 | 20 | 0.625 | 7.82 |
| S9 | B0 | 16911 | SUCCESS | 8 | 0/0 | 0 | 8 | 8 | 0.638 | 12.685 |
| S9 | B3 | 16911 | SUCCESS | 8 | 0/0 | 0 | 8 | 8 | 0.638 | 12.685 |
| S9 | N12 | 16911 | SUCCESS | 8 | 0/0 | 0 | 8 | 8 | 0.638 | 12.685 |
