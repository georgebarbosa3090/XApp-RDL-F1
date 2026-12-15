# Painel da campanha aq_adqp_ (semente 16804)

- **Execuções:** 3 (3 com SUCCESS); cenários ['S2', 'S4', 'S5']; baselines ['N12']; sementes [16804]
- **Commits:** ['23c728e']; tempo total de execução: 176 min

## Rede (gNBs, UEs e interações)

- UEs registrados (máximo conectado por execução, somado): 94; gNBs: 6
- Handovers observados no KPM: 40; ping-pong (volta à célula em ≤ 5 s): 9
- Janelas com célula dormindo: 0; mudanças de potência: 3

## Mensagens (RAN, Near-RT RIC e Non-RT RIC)

- Indications KPM (janela × gNB): 1094
- Propostas das xApps (RMR 30000): 82; recusas devolvidas às xApps: 49
- Políticas A1 (Non-RT RIC → A1 → destino): 20001 → RDL (pesos e limites): 11, 21000 → RANSlicer-GreenRAN (intenção de fatia): 11, 21001 → EnergySaver-GreenRAN (limiares de energia): 11

## Cadeia E2 (ciclo NORI S8: setup → subscrição → KPM_t0 → Control → ACK → KPM_t1)

| e2_setup | subscription | kpm_t0 | decision | control_request | control_ack | control_failure | control_timeout | kpm_t1 |
|---|---|---|---|---|---|---|---|---|
| 6 | 16 | 1094 | 547 | 33 | 33 | 0 | 0 | 33 |

- Veredito da cadeia: {'CADEIA_COMPLETA': 3}

## Conflitos e oscilações

- Janelas com conflito (mesmo gNB e recurso): 0; em sequência (≤ 5 s): 0
- Oscilações (inversões de sentido em TX_POWER e PRB_QUOTA aplicados): 0
- Pares e recursos: nenhum
- Resoluções da RDL por estratégia: EEVS: 84
- Tipos de conflito: INDIRECT: 39, INTER_CELL: 45
- Resoluções entre xApps legítimas: 84; com xApp de teste ou evento (Rogue, fault_injector; fora das contagens de conflito entre xApps): 0

## Controle da RAN

- Ações por status: APPLIED: 33
- Ações por parâmetro: A3_OFFSET:APPLIED: 5, HANDOVER:APPLIED: 23, PRB_QUOTA:APPLIED: 2, TX_POWER:APPLIED: 3

## Regras, políticas e grafo de conhecimento

- Janelas decididas por regra: hrdl-pipeline: 69
- Consultas ao grafo de conhecimento: 4648; escritas: 237

## Traffic Steering original (ric-app-ts)

- a1_20008: 3, anomalias_AD_30003: 501, handoff_REST: 41, mantidos_na_servidora: 3592, predicoes_QP_30002: 3633

## Por execução

| cenário | baseline | semente | status | propostas | conflitos (janela/seq.) | oscilações | ações aplicadas | HO | vazão Mb/s | atraso ms |
|---|---|---|---|---|---|---|---|---|---|---|
| S2 | N12 | 16804 | SUCCESS | 4 | 0/0 | 0 | 3 | 3 | 113.707 | 9.27 |
| S4 | N12 | 16804 | SUCCESS | 54 | 0/0 | 0 | 8 | 8 | 134.988 | 9.555 |
| S5 | N12 | 16804 | SUCCESS | 24 | 0/0 | 0 | 22 | 29 | 89.999 | 11.089 |
