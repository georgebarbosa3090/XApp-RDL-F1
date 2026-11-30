# Painel da campanha cal400c_ (semente 16999)

- **Execuções:** 1 (1 com SUCCESS); cenários ['S5']; baselines ['N12']; sementes [16999]
- **Commits:** ['8763d71']; tempo total de execução: 36 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 24; gNBs: 2
- Handovers observados no KPM: 25; ping-pong (volta à célula em ≤ 5 s): 6
- Janelas com célula dormindo: 0; mudanças de potência: 0

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 298
- Propostas das xApps (RMR 30000): 49; recusas devolvidas às xApps: 34
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 3, 21000 → RANSlicer-GreenRAN (intenção de fatia): 3, 21001 → EnergySaver-GreenRAN (limiares de energia): 3

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 2 | 6 | 298 | 149 | 15 | 15 | 0 | 0 | 15 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 1}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 2
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 0
- Pares e recursos: load_balancer × traffic_steering [associação de UE]: 2
- Resoluções da RDL por estratégia: EEVS: 8
- Tipos de conflito: INDIRECT: 8
- Resoluções entre xApps legítimas: 8; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 0

## Controle da RAN

- Ações por status: APPLIED: 15
- Ações por parâmetro: A3_OFFSET:APPLIED: 3, HANDOVER:APPLIED: 12

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 20
- Consultas ao grafo de conhecimento: 66; escritas: 36

## Traffic Steering original (ric-app-ts)

- a1_20008: 1, anomalias_AD_30003: 86, handoff_REST: 43, mantidos_na_servidora: 379, predicoes_QP_30002: 422

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S5 | N12 | 16999 | SUCCESS | 49 | 0/2 | 0 | 15 | 25 | 82.704 | 15.75 |
