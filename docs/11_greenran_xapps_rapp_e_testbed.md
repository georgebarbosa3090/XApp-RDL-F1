# 11 — xApps do GreenRAN, rApp Resource_Optimizer_GR e backends do testbed UFPA

Implementado em 2026-11-11, conforme a proposta GreenRAN (atividades A1.5, A1.6 e A1.7) e o relatório de adequação ([`reports/avaliacao/adequacao_f1_f2_greenran_ufpa_20261110.md`](../reports/avaliacao/adequacao_f1_f2_greenran_ufpa_20261110.md)). Autor: George Barbosa ([`AUTHORS.md`](../AUTHORS.md)).

**Estado:** testado em unidade e integrado ao pipeline real de decisão da RDL; **sem execução em RAN real**. No GreenRAN, a RANSlicer-GreenRAN é entregável da UFRGS e o EnergySaver-GreenRAN da UFPA. As versões daqui servem para integrar e testar a coordenação até as definitivas chegarem; elas usam o mesmo contrato (RMR 30000/30001 e A1).

## 1. Arquitetura

```mermaid
flowchart TD
    I["Intenção do operador<br/>(JSON ou texto; Agent-AI = UNICAMP)"] --> R["rApp Resource_Optimizer_GR<br/>rapps/resource_optimizer_gr.py"]
    G["RDL: GET /governance"] --> R
    K["indicadores de SLA e carga"] --> R
    R -->|"A1 20001: pesos e sleep"| H["xApp RDL"]
    R -->|"A1 21000: alvos de SLA"| X1["RANSlicer-GreenRAN<br/>src/greenran/ranslicer_greenran.py"]
    R -->|"A1 21001: janela e limiares"| X2["EnergySaver-GreenRAN<br/>src/greenran/energysaver_greenran.py"]
    X1 -->|"PRB_QUOTA (RMR 30000)"| H
    X2 -->|"HANDOVER, CELL_STATE, TX_POWER (30000)"| H
    H -->|"recusas com motivo (30001)"| X1
    H -->|"30001"| X2
    H -->|"E2SM-RC"| N["CU/DU: srsRAN (GERCOM) ou OAI (LACIS)"]
    N -->|"E2SM-KPM"| X1
    N -->|"E2SM-KPM"| X2
    N -->|"E2SM-KPM"| H
```

As escalas de tempo se dividem assim:

- **xApps:** propõem a cada período.
- **RDL:** coordena as duas em cada janela de decisão. Arbitra os conflitos diretos, indiretos e entre células, e aplica Safety Guard, governança e política A1.
- **rApp:** coordena em escala Non-RT (> 1 s), ajustando objetivos e limites de cada uma.

## 2. RANSlicer-GreenRAN (A1.5)

| Item | Implementação |
| :-- | :-- |
| Entrada | KPM por UE e fatia (`normalize_kpm`); intenção A1 21000 (`embb_min_thp_mbps`, `embb_max_delay_ms`, `mmtc_min_prb_pct`, `slice_safety_margin`, `ranslicer_learned_policy`) |
| Decisão | eficiência medida da fatia eMBB (Mb/s por ponto de PRB, média móvel) → teto = alvo × (1 + margem) ÷ eficiência; se o atraso passou do limite, sobe pelo menos 10 pontos |
| *Safe RL* | uma política aprendida opcional (por exemplo, o ator MAPPO da RDL-N2) pode propor o teto, mas a saída é recortada ao intervalo seguro [necessidade, 100 − piso mMTC]. É um escudo de segurança, testado |
| Saída | `PRB_QUOTA` (eMBB recebe v, a outra fatia 100 − v), prioridade 90 com SLA em risco e 75 sem; `defer_ok`; mudanças < 2 pontos não são propostas |

## 3. EnergySaver-GreenRAN (A1.6)

| Item | Implementação |
| :-- | :-- |
| Entrada | carga por célula (KPM de nó), UEs por célula e, quando o backend fornece, SINR e RSRP por UE para a célula servidora e as vizinhas (`UeKpi`; na malha fechada, `samples_from_closed_loop`; no testbed, as chaves `ue_sinr_db` e `ue_rsrp_prefix` do perfil do backend); vizinhança (`RDL_TOPOLOGY_FILE`); política A1 21001 (tabela abaixo) |
| Padrões sazonais | carga esperada por hora do dia e por célula (`SeasonalProfile`, 24 faixas). A hora é UTC mais `es_utc_offset_h`, e não o fuso do computador; na malha fechada, vem do tempo simulado |
| Borda entre duas RUs | desligamento em dois passos, uma célula por período, com mínimo de células ativas e permanência mínima: (1) `HANDOVER` dos UEs para a vizinha que cobre **todos** os UEs com RSRP ≥ `es_min_target_rsrp_dbm`, a de maior RSRP mínima; sem essa medida, vale a vizinha menos carregada, e o motivo fica registrado; se nenhuma cobre todos, não evacua; (2) `CELL_STATE = 0` **só com a célula vazia no KPM**. Se ainda houver UEs depois de `es_evacuation_timeout_s`, a evacuação é abortada, com espera antes de nova tentativa |
| Religamento | `CELL_STATE = 1` (prioridade 85). Quando a janela acaba ou a carga esperada sobe, respeita `es_min_dwell_s`. Quando uma vizinha passa do limiar, religa na hora (proteção de capacidade) |
| Potência | `TX_POWER` reduzida **uma vez** ao entrar na faixa moderada. Restaurada para `es_nominal_tx_power_dbm` quando a carga passa do dobro do limiar mais `es_tx_power_hysteresis_pct`, se esse valor estiver definido |
| Recusa da RDL | volta a célula a ativa e reinicia a permanência (por exemplo, quando a regra `HANDOVER_INTO_REDUCED_CELL` barra o desligamento). O relógio é o mesmo da decisão |
| Auditoria | `decisions` registra, por célula e instante, a decisão e o motivo (destino pela cobertura ou pela carga, aborto, recusa) |

Campos da política A1 21001 (valores padrão):

| Campo | Padrão | Função |
| :-- | :-- | :-- |
| `es_sleep_threshold_pct` | 15 | limiar de sono (carga em %) |
| `es_wake_threshold_pct` | 60 | limiar de despertar (carga em %) |
| `es_min_active_cells` | 1 | mínimo de células ativas |
| `es_sleep_start_hour` | 22 | início da janela de economia (hora) |
| `es_sleep_end_hour` | 6 | fim da janela de economia (hora) |
| `es_tx_power_reduction` / `es_reduced_tx_power_dbm` | true / 30 | redução de potência com carga moderada |
| `es_min_target_rsrp_dbm` | −110 | cobertura mínima de cada UE na vizinha de destino |
| `es_evacuation_timeout_s` | 5 | prazo para a célula esvaziar antes de abortar |
| `es_min_dwell_s` | 30 | permanência mínima entre mudanças de estado da célula |
| `es_tx_power_hysteresis_pct` | 5 | histerese da restauração da potência |
| `es_nominal_tx_power_dbm` | não definido | potência restaurada; sem valor, não restaura |
| `es_utc_offset_h` | −3 | deslocamento do horário (Belém) |

**Melhorias de 2026-11-13** (motivadas pela comparação com o ES Orange original, docs/12): destino da evacuação pela cobertura dos UEs, confirmação de célula vazia, aborto com espera, permanência mínima, potência com histerese, hora reprodutível e registro de motivos. Testes em `tests/unit/test_energysaver_greenran_melhorias.py`.

**Pendente:** o handover dividido por UE (cada UE para a sua melhor vizinha). A RDL aplica o `HANDOVER` à célula inteira, porque `XAppAction` não tem o campo do UE. Exige o campo `ue` no esquema da proposta (RMR 30000) e na atuação, a ser coordenado com os campos novos do doc 14. No testbed, a RSRP das vizinhas por UE depende de o agente E2 reportá-la (por exemplo, por relatórios de medição RRC via E2SM-RC REPORT). Sem isso, a EnergySaver-GreenRAN usa o destino pela carga.

## 4. rApp Resource_Optimizer_GR (A1.7)

**Nome.** Resource_Optimizer_GR (até 3/12/2026, `greenran_resource_optimizer.py`, deployment
`rapp-greenran-optimizer`) é a implementação deste repositório do rApp-ResourceOptimizer previsto na proposta
GreenRAN (atividade A1.7). No cluster: deployment `rapp-resource-optimizer-gr` (namespace `nonrtric`) e serviço
`Resource_Optimizer_GR` no A1-PMS. As instâncias das políticas (`greenran-*`) não mudaram, porque o mapa de donos
dos campos A1 usa o ID da instância.

[`rapps/resource_optimizer_gr.py`](../rapps/resource_optimizer_gr.py) publica três políticas no A1-PMS, com as instâncias `greenran-rdl`, `greenran-ranslicer` e `greenran-energysaver`. Os donos dos campos estão no mapa `RDL_A1_FIELD_OWNERS` (doc 10 §5.1).

| Regra | Efeito |
| :-- | :-- |
| período (noite × dia) | noite prioriza energia; dia prioriza SLA |
| intenção (`energy_priority`, câmeras × Mb/s, atraso, células mínimas) | alvos do RANSlicer e janela/limiares do EnergySaver |
| SLA da fatia de câmeras em risco (`--kpi-url`/`--kpi-file`) | sobe o peso de SLA, proíbe desligar vizinhas, aumenta a margem do RANSlicer e torna o EnergySaver conservador |
| EnergySaver perdendo a arbitragem à noite sem risco de SLA (relatório da RDL) | mais peso de energia na RDL |
| conflito implícito reportado pela RDL | suspende os desligamentos |

A intenção em texto passa por um analisador de palavras-chave (`parse_intent_text`). A tradução de linguagem natural do GreenRAN (Agent-AI) é entregável da UNICAMP.

## 5. Backends do testbed: srsRAN (GERCOM) e OAI (LACIS)

Os dois laboratórios usam pilhas diferentes, e a escolha fica para depois da implantação. A RDL, a kpm-probe e as xApps não mudam entre eles; muda o perfil ([`configs/testbed_ufpa/backends/`](../configs/testbed_ufpa/backends/)).

| Perfil | Pilha | Estado |
| :-- | :-- | :-- |
| `nori_ns3.yaml` | NORI (ns-3.42 + 5G-LENA + E2 real) | verificado (G1–G5); pronto para o TB0 |
| `srsran_gercom.yaml` | srsRAN Project (gNB com agente E2 próprio) + Open5GS | 14 campos `A_CONFIRMAR` |
| `oai_lacis.yaml` | OpenAirInterface com agente E2 do FlexRIC | 15 campos `A_CONFIRMAR` |

O carregador ([`src/e2/backends/testbed_profiles.py`](../src/e2/backends/testbed_profiles.py)) fornece:

- os nomes das métricas KPM;
- os IDs dos RAN Parameters da cota de PRB;
- a lista de pendências: com qualquer `A_CONFIRMAR`, o TB0 não passa.

A kpm-probe lê o perfil por `RDL_BACKEND_PROFILE`. Sem IDs de RC confirmados, ela **não envia** o controle (evento `control_blocked`).

**Limite do codec:** hoje só o leiaute plano do NORI é implementado. Se o agente E2 do srsRAN ou do OAI usar o leiaute aninhado da norma E2SM-RC, ou o modelo de serviço de fatiamento próprio do FlexRIC, o codec precisa de uma extensão, que só pode ser escrita e verificada com o agente real.

**Testbed sem fatiamento:** em 2026-11-12, a equipe informou que o testbed não terá suporte a fatiamento. Isso afeta o RANSlicer-GreenRAN, os cenários com `PRB_QUOTA` por fatia e o gate TB7. As propostas para contornar a falta estão na [varredura dos testbeds, §7](compliance/VARREDURA_TESTBEDS_OPENRAN_BRASIL.md):

- P1: fatia no núcleo pelo SST/S-NSSAI, como no GT IQoS;
- P2: fatia lógica no escalonador;
- P3: teto de PRB da célula;
- P4: fatiamento desenvolvido na pilha aberta;
- P5: fatiamento medido no ns-3 e cadeia sem fatia no testbed;
- P6: outro laboratório.

A recomendação é P3, P1 e P5. Até a decisão, o passo 4 abaixo pode conferir o TB7 entre o EnergySaver e o Traffic Steering. O plano de P1 e P4 (etapas, portões, riscos e perguntas ao GT IQoS) está no [doc 15](15_plano_fatiamento_p1_p4.md).

**Passo a passo em cada laboratório:**

1. Preencher o perfil com a equipe: versões e commits, endereço do E2Term, RAN Function IDs anunciados no E2 Setup, nomes das métricas KPM por fatia, Style/Action e IDs da cota de PRB, canais de potência e de desligamento. Fecha o gate TB0.
2. Subir o Near-RT RIC (O-RAN SC; a bancada usa a Release J, `scripts/deploy_ric.sh`) e ligar o agente E2 da CU/DU ao E2Term. Gates TB1–TB4: E2 Setup, subscrição e KPM.
3. Implantar a kpm-probe com `RDL_BACKEND_PROFILE` e conferir RIC Control e ACK de cota de PRB (TB5–TB6).
4. Implantar a xApp RDL, a RANSlicer-GreenRAN e a EnergySaver-GreenRAN (papéis `ranslicer` e `energysaver` em `src/main.py`), o chart `ric-governance` e o registro de xApps; conferir a arbitragem entre as duas (TB7).
5. Implantar o A1-PMS (chart `a1pms`) e o rApp Resource_Optimizer_GR; conferir a política mudando a decisão (GR1).
6. Rodar o cenário GreenRAN pré-registrado com energia medida (GR4).

## 6. Testes

- `tests/unit/test_greenran_xapps.py`:
  - KPM normalizado e perfil sazonal;
  - quotas do RANSlicer e escudo da política aprendida;
  - evacuação, desligamento e religamento do EnergySaver, janela, mínimo de células e recusa da RDL;
  - propostas das duas xApps decididas pelo pipeline real da RDL;
  - políticas do rApp aceitas pelo esquema A1 e pelo mapa de donos.
- `tests/unit/test_testbed_profiles.py`: perfis e IDs de RC configuráveis no codec.
