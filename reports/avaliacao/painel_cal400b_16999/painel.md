# Painel da campanha cal400b_ (semente 16999)

- **Execuções:** 1 (0 com SUCCESS); cenários ['S5']; baselines ['N12']; sementes [16999]
- **Commits:** ['8763d71']; tempo total de execução: 8 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 24; gNBs: 2
- Handovers observados no KPM: 5; ping-pong (volta à célula em ≤ 5 s): 0
- Janelas com célula dormindo: 0; mudanças de potência: 0

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 72
- Propostas das xApps (RMR 30000): 2; recusas devolvidas às xApps: 0
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 1, 21000 → RANSlicer-GreenRAN (intenção de fatia): 1, 21001 → EnergySaver-GreenRAN (limiares de energia): 1

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 2 | 6 | 72 | 36 | 2 | 2 | 0 | 0 | 2 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 1}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 0
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 0
- Pares e recursos: nenhum
- Resoluções da RDL por estratégia: nenhuma
- Tipos de conflito: nenhum
- Resoluções entre xApps legítimas: 0; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 0

## Controle da RAN

- Ações por status: APPLIED: 2
- Ações por parâmetro: HANDOVER:APPLIED: 2

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 1
- Consultas ao grafo de conhecimento: 0; escritas: 1

## Traffic Steering original (ric-app-ts)

- a1_20008: 0, anomalias_AD_30003: 0, handoff_REST: 0, mantidos_na_servidora: 0, predicoes_QP_30002: 0

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S5 | N12 | 16999 | FAILED | 2 | 0/0 | 0 | 2 | 5 | 87.287 | 19.408 |
