# Painel da campanha cl_s9s15_ (semente 16914)

- **Execuções:** 21 (21 com SUCCESS); cenários ['S10', 'S11', 'S12', 'S13', 'S14', 'S15', 'S9']; baselines ['B0', 'B3', 'N12']; sementes [16914]
- **Commits:** ['23920ee', '696e554']; tempo total de execução: 1384 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 780; gNBs: 42
- Handovers observados no KPM: 153; ping-pong (volta à célula em ≤ 5 s): 0
- Janelas com célula dormindo: 381; mudanças de potência: 28

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 6108
- Propostas das xApps (RMR 30000): 351; recusas devolvidas às xApps: 74
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 63, 21000 → RANSlicer-GreenRAN (intenção de fatia): 63, 21001 → EnergySaver-GreenRAN (limiares de energia): 63

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 42 | 99 | 6108 | 2979 | 277 | 251 | 18 | 12 | 251 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 21}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 0
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 3
- Pares e recursos: nenhum
- Resoluções da RDL por estratégia: EEVS: 192
- Tipos de conflito: INDIRECT: 186, INTER_CELL: 6
- Resoluções entre xApps legítimas: 54; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 138

## Controle da RAN

- Ações por status: APPLIED: 263, REJECTED_BY_RAN: 14
- Ações por parâmetro: CELL_STATE:APPLIED: 10, HANDOVER:APPLIED: 217, HANDOVER:REJECTED_BY_RAN: 14, PRB_QUOTA:APPLIED: 18, TX_POWER:APPLIED: 18

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: apply-all-at-window-close: 32, hrdl-pipeline: 76
- Consultas ao grafo de conhecimento: 6181; escritas: 376

## Traffic Steering original (ric-app-ts)

- a1_20008: 12, anomalias_AD_30003: 888, handoff_REST: 271, mantidos_na_servidora: 51824, predicoes_QP_30002: 52095

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S10 | B0 | 16914 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.323 |
| S10 | B3 | 16914 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.323 |
| S10 | N12 | 16914 | SUCCESS | 0 | 0/0 | 0 | 0 | 0 | 34.812 | 5.323 |
| S11 | B0 | 16914 | SUCCESS | 4 | 0/0 | 0 | 4 | 0 | 20.475 | 5.463 |
| S11 | B3 | 16914 | SUCCESS | 4 | 0/0 | 0 | 4 | 0 | 20.475 | 5.463 |
| S11 | N12 | 16914 | SUCCESS | 4 | 0/0 | 0 | 4 | 0 | 20.475 | 5.463 |
| S12 | B0 | 16914 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | B3 | 16914 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S12 | N12 | 16914 | SUCCESS | 2 | 0/0 | 0 | 2 | 0 | 7.017 | 286.263 |
| S13 | B0 | 16914 | SUCCESS | 56 | 0/0 | 1 | 42 | 25 | 30.512 | 6.183 |
| S13 | B3 | 16914 | SUCCESS | 60 | 0/0 | 1 | 42 | 25 | 30.512 | 6.118 |
| S13 | N12 | 16914 | SUCCESS | 60 | 0/0 | 1 | 42 | 25 | 30.512 | 6.118 |
| S14 | B0 | 16914 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | B3 | 16914 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S14 | N12 | 16914 | SUCCESS | 5 | 0/0 | 0 | 5 | 0 | 49.142 | 7.883 |
| S15 | B0 | 16914 | SUCCESS | 36 | 0/0 | 0 | 32 | 20 | 0.622 | 7.335 |
| S15 | B3 | 16914 | SUCCESS | 44 | 0/0 | 0 | 27 | 20 | 0.618 | 7.328 |
| S15 | N12 | 16914 | SUCCESS | 44 | 0/0 | 0 | 27 | 20 | 0.618 | 7.328 |
| S9 | B0 | 16914 | SUCCESS | 6 | 0/0 | 0 | 6 | 6 | 0.639 | 11.456 |
| S9 | B3 | 16914 | SUCCESS | 6 | 0/0 | 0 | 6 | 6 | 0.639 | 11.456 |
| S9 | N12 | 16914 | SUCCESS | 6 | 0/0 | 0 | 6 | 6 | 0.639 | 11.456 |
