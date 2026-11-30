# Painel da campanha cal1500_ (semente 16999)

- **Execuções:** 1 (1 com SUCCESS); cenários ['S11']; baselines ['N12']; sementes [16999]
- **Commits:** ['8763d71']; tempo total de execução: 23 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 30; gNBs: 3
- Handovers observados no KPM: 18; ping-pong (volta à célula em ≤ 5 s): 0
- Janelas com célula dormindo: 0; mudanças de potência: 0

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 447
- Propostas das xApps (RMR 30000): 10; recusas devolvidas às xApps: 0
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 3, 21000 → RANSlicer-GreenRAN (intenção de fatia): 3, 21001 → EnergySaver-GreenRAN (limiares de energia): 3

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 3 | 6 | 447 | 149 | 10 | 10 | 0 | 0 | 10 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 1}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 0
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 0
- Pares e recursos: nenhum
- Resoluções da RDL por estratégia: nenhuma
- Tipos de conflito: nenhum
- Resoluções entre xApps legítimas: 0; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 0

## Controle da RAN

- Ações por status: APPLIED: 10
- Ações por parâmetro: HANDOVER:APPLIED: 10

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 4
- Consultas ao grafo de conhecimento: 0; escritas: 4

## Traffic Steering original (ric-app-ts)

- a1_20008: 1, anomalias_AD_30003: 131, handoff_REST: 0, mantidos_na_servidora: 6244, predicoes_QP_30002: 6244

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S11 | N12 | 16999 | SUCCESS | 10 | 0/0 | 0 | 10 | 18 | 19.271 | 67.91 |
