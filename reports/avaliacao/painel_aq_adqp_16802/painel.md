# Painel da campanha aq_adqp_ (semente 16802)

- **Execuções:** 3 (3 com SUCCESS); cenários ['S2', 'S4', 'S5']; baselines ['N12']; sementes [16802]
- **Commits:** ['23c728e']; tempo total de execução: 183 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 94; gNBs: 6
- Handovers observados no KPM: 30; ping-pong (volta à célula em ≤ 5 s): 1
- Janelas com célula dormindo: 0; mudanças de potência: 3

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 1094
- Propostas das xApps (RMR 30000): 55; recusas devolvidas às xApps: 31
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 11, 21000 → RANSlicer-GreenRAN (intenção de fatia): 11, 21001 → EnergySaver-GreenRAN (limiares de energia): 11

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 6 | 16 | 1094 | 547 | 24 | 24 | 0 | 0 | 24 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 3}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 1; em sequência (≤ 5 s): 2
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 0
- Pares e recursos: load_balancer × traffic_steering [associação de UE]: 2
- Resoluções da RDL por estratégia: EEVS: 41
- Tipos de conflito: INDIRECT: 11, INTER_CELL: 30
- Resoluções entre xApps legítimas: 41; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 0

## Controle da RAN

- Ações por status: APPLIED: 24
- Ações por parâmetro: A3_OFFSET:APPLIED: 1, HANDOVER:APPLIED: 17, PRB_QUOTA:APPLIED: 3, TX_POWER:APPLIED: 3

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 47
- Consultas ao grafo de conhecimento: 1185; escritas: 129

## Traffic Steering original (ric-app-ts)

- a1_20008: 3, anomalias_AD_30003: 460, handoff_REST: 16, mantidos_na_servidora: 4076, predicoes_QP_30002: 4092

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S2 | N12 | 16802 | SUCCESS | 9 | 0/0 | 0 | 8 | 10 | 74.431 | 11.895 |
| S4 | N12 | 16802 | SUCCESS | 34 | 0/0 | 0 | 5 | 2 | 131.882 | 12.372 |
| S5 | N12 | 16802 | SUCCESS | 12 | 1/2 | 0 | 11 | 18 | 93.896 | 8.627 |
