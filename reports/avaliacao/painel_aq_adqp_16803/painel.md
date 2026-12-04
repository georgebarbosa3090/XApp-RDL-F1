# Painel da campanha aq_adqp_ (semente 16803)

- **Execuções:** 3 (3 com SUCCESS); cenários ['S2', 'S4', 'S5']; baselines ['N12']; sementes [16803]
- **Commits:** ['23c728e']; tempo total de execução: 175 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 94; gNBs: 6
- Handovers observados no KPM: 38; ping-pong (volta à célula em ≤ 5 s): 6
- Janelas com célula dormindo: 0; mudanças de potência: 2

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 1094
- Propostas das xApps (RMR 30000): 373; recusas devolvidas às xApps: 338
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 11, 21000 → RANSlicer-GreenRAN (intenção de fatia): 11, 21001 → EnergySaver-GreenRAN (limiares de energia): 11

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 6 | 16 | 1094 | 547 | 35 | 35 | 0 | 0 | 35 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 3}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 28; em sequência (≤ 5 s): 302
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 2
- Pares e recursos: cco × energysaver_greenran [potência]: 302
- Resoluções da RDL por estratégia: EEVS: 52, TVS: 274
- Tipos de conflito: DIRECT: 274, INDIRECT: 22, INTER_CELL: 30
- Resoluções entre xApps legítimas: 326; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 0

## Controle da RAN

- Ações por status: APPLIED: 35
- Ações por parâmetro: A3_OFFSET:APPLIED: 4, HANDOVER:APPLIED: 23, PRB_QUOTA:APPLIED: 6, TX_POWER:APPLIED: 2

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 305
- Consultas ao grafo de conhecimento: 97172; escritas: 1203

## Traffic Steering original (ric-app-ts)

- a1_20008: 3, anomalias_AD_30003: 523, handoff_REST: 23, mantidos_na_servidora: 3858, predicoes_QP_30002: 3881

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S2 | N12 | 16803 | SUCCESS | 16 | 0/0 | 2 | 10 | 6 | 121.067 | 10.976 |
| S4 | N12 | 16803 | SUCCESS | 338 | 28/302 | 0 | 6 | 4 | 150.826 | 8.336 |
| S5 | N12 | 16803 | SUCCESS | 19 | 0/0 | 0 | 19 | 28 | 89.337 | 10.033 |
