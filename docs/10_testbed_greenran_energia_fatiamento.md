# 10 — Testbed: GreenRAN, modelo de energia e fatiamento

Este documento reúne: [Parte A — Modelo de energia: instrumentação no ns-3, modelo de potência da estação base e métrica por cenário](#parte-a--modelo-de-energia-instrumentação-no-ns-3-modelo-de-potência-da-estação-base-e-métrica-por-cenário); [Parte B — Plano de fatiamento para o testbed sem slicing: P1 (fatia no núcleo) e P4 (fatiamento na pilha aberta)](#parte-b--plano-de-fatiamento-para-o-testbed-sem-slicing-p1-fatia-no-núcleo-e-p4-fatiamento-na-pilha-aberta).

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

**Melhorias de 2026-11-13** (motivadas pela comparação com o ES Orange original, docs/08): destino da evacuação pela cobertura dos UEs, confirmação de célula vazia, aborto com espera, permanência mínima, potência com histerese, hora reprodutível e registro de motivos. Testes em `tests/unit/test_energysaver_greenran_melhorias.py`.

**Pendente:** o handover dividido por UE (cada UE para a sua melhor vizinha). A RDL aplica o `HANDOVER` à célula inteira, porque `XAppAction` não tem o campo do UE. Exige o campo `ue` no esquema da proposta (RMR 30000) e na atuação, a ser coordenado com os campos novos do doc 02, Parte C. No testbed, a RSRP das vizinhas por UE depende de o agente E2 reportá-la (por exemplo, por relatórios de medição RRC via E2SM-RC REPORT). Sem isso, a EnergySaver-GreenRAN usa o destino pela carga.

## 4. rApp Resource_Optimizer_GR (A1.7)

**Nome.** Resource_Optimizer_GR (até 3/12/2026, `greenran_resource_optimizer.py`, deployment
`rapp-greenran-optimizer`) é a implementação deste repositório do rApp-ResourceOptimizer previsto na proposta
GreenRAN (atividade A1.7). No cluster: deployment `rapp-resource-optimizer-gr` (namespace `nonrtric`) e serviço
`Resource_Optimizer_GR` no A1-PMS. As instâncias das políticas (`greenran-*`) não mudaram, porque o mapa de donos
dos campos A1 usa o ID da instância.

[`rapps/resource_optimizer_gr.py`](../rapps/resource_optimizer_gr.py) publica três políticas no A1-PMS, com as instâncias `greenran-rdl`, `greenran-ranslicer` e `greenran-energysaver`. Os donos dos campos estão no mapa `RDL_A1_FIELD_OWNERS` (doc 02 §B.5.1).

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

A recomendação é P3, P1 e P5. Até a decisão, o passo 4 abaixo pode conferir o TB7 entre o EnergySaver e o Traffic Steering. O plano de P1 e P4 (etapas, portões, riscos e perguntas ao GT IQoS) está no [doc 10, Parte B](10_testbed_greenran_energia_fatiamento.md#parte-b--plano-de-fatiamento-para-o-testbed-sem-slicing-p1-fatia-no-núcleo-e-p4-fatiamento-na-pilha-aberta).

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

---

## Parte A — Modelo de energia: instrumentação no ns-3, modelo de potência da estação base e métrica por cenário

> **Situação (2026-12-15): desenho; implementação fora do `main`.** O amostrador `RdlCellEnergySampler`, o `raw/rdl_cell_state.csv` e as métricas pelos modelos TR 38.864 e EARTH foram implementados no ramo `modelo-energia-c17` (três commits, até `a9d342bb`, 2026-11-13), que não foi integrado ao `main`. Nenhuma campanha usou o modelo, e o pré-registro 12 (§11) não foi registrado.

Status original: **desenho**, escrito em 2026-11-12 durante a campanha 10.

**Decisões do autor (2026-11-12):**
- Aprovados, para depois da campanha 10:
  - a correção **C17.1** (`P_SLEEP_W` de 4,3 W para 75 W, coerente com a macro de `P0_W = 130`);
  - o modo **`UniformPowerAllocBw`** na campanha de energia.
- **Ordem:** o pré-registro 12 espera o doc 08 e roda em malha fechada, com as xApps originais no laço. Não há exceção para malha aberta. O desenho do pré-registro (seção final) tem de ser ajustado a isso antes do registro.

Limite que este desenho resolve (artigo SBRC, seção Limitações): *"A energia não é medida, só aproximada por PRBs ativos e células ligadas; no 5G-LENA, a célula desligada é emulada por potência muito baixa."*

### A.1 Decisões

1. **O ns-3 grava grandezas do simulador; o modelo de potência é aplicado depois, em Python.** O C++ não calcula watts. Ele grava, por célula e janela, contadores de ocupação de recursos, de potência de TX e de estado. Assim o mesmo dado serve a mais de um modelo, e um parâmetro corrigido não exige rodar o ns-3 de novo.
2. **Modelo principal: 3GPP TR 38.864 V18.1.0 (Release 18), cláusula 5.1.** É o modelo de potência de estação base NR que o 3GPP padronizou para avaliar economia de energia. Ele tem estados de sono com tempo e energia de transição e escala com a ocupação de RBs e símbolos. O texto foi conferido no documento original (seção 4.1).
3. **Modelo de robustez: EARTH (Auer et al., 2011).** É o modelo linear clássico, em watts. Uma conclusão sobre energia só entra num artigo se o sinal da diferença pareada B3 − B0 for o mesmo nos dois modelos (H13.3).
4. **A campanha de energia roda com potência por PSD constante (`UniformPowerAllocBw`), e não com o padrão do 5G-LENA (`UniformPowerAllocUsed`).** No padrão, a potência total de TX se concentra nos RBs usados. Um teto de PRB, então, não reduz a potência irradiada (seção 2.3).
5. **Métrica:** energia na janela de conflito em unidades relativas do TR (u.r.·s) e em joules do EARTH; economia percentual contra o B0, que é a métrica do próprio TR; e energia por bit entregue.
6. **O que continua modelo:** o consumo em watts e o sono real da célula. O gate GR4 do testbed mede o consumo (seção 6).

### A.2 Ponto de partida (conferido no código e nas execuções)

#### A.2.1 O que a execução grava hoje

- `raw/rdl_kpi_timeseries.csv` (`RdlKpiSampler`, `simulations/ns3/rdl-nr-common.h`): `t_end_s,cell_id,rx_packets,rx_bytes,throughput_mbps,mean_delay_ms`, a cada `kpiPeriod` = 0,1 s (`scenario_rdl_multicell.cc`, `kpiPeriod = 0.1`).
  - A vazão é medida nos `UdpServer` dos UEs e atribuída à célula servidora do UE no instante da recepção.
  - **Lacuna:** `Flush()` só escreve as células que receberam pacotes na janela. Uma célula ociosa ou desligada não aparece. Para vazão isso não importa, porque a análise soma as células. Para energia importa: a célula ociosa consome.
  - Exemplo conferido: `experiments/runs/nr_G1_B3_seed9101/raw/rdl_kpi_timeseries.csv`, com 319 linhas de dados.
- `raw/rdl_actuation_log.csv` (`RdlActuation::Record`): `time_s,gnb,cell_id,parameter,value,ue,xapp_id,action_id,status,detail`. Por exemplo, `PRB_QUOTA` 80 → `RBG 85/106` no G1 com 20 MHz.
- Não há ocupação de PRB, potência de TX nem estado da célula por janela.

#### A.2.2 Como a célula "desligada" é emulada

`RdlActuation::Apply`, ramo `CELL_STATE` (`rdl-nr-common.h`):

- com valor 0, a potência de TX vai a `kSleepTxPowerDbm = -30.0` dBm e a potência anterior é guardada em `m_savedTxPower`;
- com valor 1, a potência é restaurada.

O 5G-LENA v5.1 não tem desligamento de célula. A célula a −30 dBm continua escalonando e transmitindo controle. Os UEs dela entram em falha de enlace (RLF, T310/N310) e se reconectam à vizinha (achado 57a, `docs/07`). Portanto:

- a energia de uma célula "desligada" **não pode** ser lida do simulador: ela é um estado do modelo, comandado pelo log de atuação;
- o simulador pode, sim, dizer se a célula "desligada" ainda transmitiu dados. O desenho grava esse **vazamento** (seção 3.2, `sleep_data_reg`) e o testa (H13.4).

#### A.2.3 Alocação de potência do 5G-LENA: um artefato que afeta energia e vazão

Conferido no código do 5G-LENA v5.1 instalado (`contrib/nr`, `nr_commit` `cedceadd`):

- O atributo `ns3::NrGnbPhy::PowerAllocationType` tem padrão `UniformPowerAllocUsed` (`nr-gnb-phy.cc`; `nr-phy.h`, `m_powerAllocationType`). Nenhum cenário do projeto o altera (busca por `PowerAllocation` em `simulations/ns3/` sem resultado).
- **`UniformPowerAllocUsed`:** PSD = P_TX ÷ (RBs ativos × largura do RB) (`NrSpectrumValueHelper::CreateTxPsdOverActiveRbs`). A potência total irradiada é P_TX sempre que algum RB é usado.
- **`UniformPowerAllocBw`:** PSD = P_TX ÷ (todos os RBs × largura) (`CreateTxPsdOverAllRbs`). A potência irradiada é proporcional aos RBs usados, como numa estação real com EPRE fixa.

Consequências:

1. **Energia:** no modo padrão, um teto de PRB não reduz a potência irradiada. Num modelo físico, a economia de um teto vem toda dos símbolos sem transmissão. Exemplo derivado dos parâmetros da seção 4, com demanda que ocuparia toda a banda e os 14 símbolos do slot:
   - modo BW, teto de 30 % contra 100 %: o TR Cat. 1/Set 2 cai de 200 para 137 u.r. (−31,5 %), e o EARTH (um TRX) cai de 224 para 158 W (−29,4 %);
   - modo USED: 0 % nos dois modelos.
2. **Vazão (ameaça à validade das campanhas com teto de PRB):** no modo USED, um teto concentra a potência nos RBs restantes. O ganho de PSD por RB é 10·log₁₀(1/teto): +5,2 dB com teto de 30 %, como no G1 (EnergySaver) e no S12. Isso **atenua a perda de vazão que o teto causaria** numa estação com EPRE fixa. Nenhum número já publicado está errado como medida *daquele* rádio simulado. A leitura "o teto do EnergySaver custa X % de vazão", porém, fica otimista. Isso entra na lista de correções (seção 8) e é quantificado no G1 (H13.6).

### A.3 Instrumentação no ns-3 (`rdl-nr-common.h`)

#### A.3.1 Fontes de traço do 5G-LENA usadas (conferidas no código)

| Fonte | Classe | Assinatura | O que dá |
| :-- | :-- | :-- | :-- |
| `SlotDataStats` | `NrGnbPhy` | `(const SfnSf&, uint32_t scheduledUe, uint32_t usedReg, uint32_t usedSym, uint32_t availableRb, uint32_t availableSym, uint16_t bwpId, uint16_t cellId)` | por slot: REG de dados usados (1 REG = 1 RB × 1 símbolo), símbolos de dados, RBs disponíveis e UEs escalonados |
| `SlotCtrlStats` | `NrGnbPhy` | mesma | idem para o controle |
| `DlScheduling` | `NrGnbMac` | `NrSchedulingCallbackInfo` (`m_tbSize`, `m_numSym`, `m_mcs`, `m_rnti`) | bytes de TB DL por alocação |
| `UlScheduling` | `NrGnbMac` | idem | bytes de TB UL, para limitar a parcela UL (ver abaixo) |

- `NrGnbPhy::DoStartSlot()` chama `GenerateAllocationStatistics` em **todo** slot, inclusive nos vazios. Logo, a contagem de slots pelo traço é completa.
- **Limite:** `usedReg` soma as alocações DL e UL do slot (`GenerateAllocationStatistics` conta toda DCI de tipo `DATA`/`MSG3`, sem olhar `m_format`). Os cenários só têm tráfego UDP no downlink, e o UL de dados se reduz a sinalização. O desenho não altera o módulo `nr`, que está fixado por `nr_commit` no manifesto. Em vez disso, grava os bytes de TB UL e DL e testa a parcela UL (H13.5).
- A conexão é direta em cada PHY e MAC, com `TraceConnectWithoutContext` sobre `NrHelper::GetGnbPhy(dev, b)` e `NrHelper::GetGnbMac(dev, b)`. Não usa caminho de `Config` e não consome número aleatório.

#### A.3.2 Nova classe `RdlCellEnergySampler` e arquivo `raw/rdl_cell_state.csv`

Os contadores são **cumulativos e monotônicos**, por célula. Cada janela é a diferença entre dois fechamentos. É isso que permite dividir a classe com o docs/08 (seção 7).

Uma linha por célula e janela, **para todas as células, inclusive as ociosas e as desligadas**:

| Campo | Definição |
| :-- | :-- |
| `t_end_s`, `cell_id`, `gnb` | fim da janela (mesma grade do `rdl_kpi_timeseries.csv`), célula e índice do gNB |
| `slots`, `slot_s`, `sym_per_slot`, `avail_rb` | slots na janela, duração do slot (`GetSlotPeriod`), símbolos por slot (`GetSymbolsPerSlot`) e RBs da portadora (`GetRbNum`) |
| `data_reg`, `ctrl_reg` | Σ `usedReg` de dados e de controle |
| `data_sym`, `ctrl_sym` | Σ símbolos de dados e de controle usados |
| `active_slots` | slots com `data_reg` > 0 |
| `sched_ue_sum` | Σ UEs escalonados por slot (UEs médios = ÷ `slots`) |
| `ptx_dbm_min`, `ptx_dbm_max` | potência de TX configurada no PHY (`GetTxPower`), mínima e máxima na janela |
| `reg_ptx_mw` | Σ por slot de (`data_reg` + `ctrl_reg`) × P_TX [mW] |
| `sym_ptx_mw` | Σ por slot de (`data_sym` + `ctrl_sym`) × P_TX [mW] |
| `sleep_slots` | slots com a célula em sono emulado (`RdlActuation::IsSleeping`, seção 3.3) |
| `sleep_data_reg` | `data_reg` transmitido em sono emulado (vazamento) |
| `dl_tb_bytes`, `ul_tb_bytes` | Σ `m_tbSize` dos traços `DlScheduling` e `UlScheduling` |
| `connected_ues` | UEs com `NrUeRrc::CONNECTED_NORMALLY` e `GetCellId()` igual à célula, no fechamento |
| `power_alloc` | `used` ou `bw` (atributo efetivo do PHY) |

Os dois somatórios ponderados pela potência (`reg_ptx_mw` e `sym_ptx_mw`) cobrem os dois modos de alocação sem gravar dados por slot. Os dois modelos são afins na ocupação de cada slot (seção 4), então a soma na janela basta.

Esqueleto (o desenho; a assinatura de `MakeBoundCallback` com dois argumentos ligados se confirma na compilação):

```cpp
// ---- Energia (docs/10, Parte A): contadores por célula; o modelo de potência é aplicado em Python ----
struct RdlCellCounters {            // cumulativos desde t = 0
  uint64_t slots{0}, activeSlots{0}, dataReg{0}, ctrlReg{0}, dataSym{0}, ctrlSym{0}, schedUe{0};
  uint64_t sleepSlots{0}, sleepDataReg{0}, dlTbBytes{0}, ulTbBytes{0};
  double regPtxMw{0.0}, symPtxMw{0.0}, ptxDbmMin{1e9}, ptxDbmMax{-1e9};
};

class RdlCellEnergySampler {
 public:
  RdlCellEnergySampler(NetDeviceContainer gnbDevs, NetDeviceContainer ueDevs,
                       const RdlActuation* actuation, double periodS, double simTime,
                       bool ownTimer = true);           // ownTimer=false: quem fecha a janela é o exportador do docs/08
  const RdlCellCounters& Cumulative(uint16_t cellId) const;   // leitura pelo RdlKpmExporter (docs/08)
  uint32_t ConnectedUes(uint16_t cellId) const;
  void CloseWindow();                                    // escreve uma linha por célula (diferenças) e guarda o fechamento
 private:
  void OnSlotData(const SfnSf&, uint32_t ue, uint32_t reg, uint32_t sym, uint32_t rb, uint32_t avSym,
                  uint16_t bwp, uint16_t cell);
  void OnSlotCtrl(const SfnSf&, uint32_t ue, uint32_t reg, uint32_t sym, uint32_t rb, uint32_t avSym,
                  uint16_t bwp, uint16_t cell);
  static void OnDlSched(RdlCellEnergySampler* self, uint16_t cell, NrSchedulingCallbackInfo info);
  static void OnUlSched(RdlCellEnergySampler* self, uint16_t cell, NrSchedulingCallbackInfo info);
  std::map<uint16_t, Ptr<NrGnbPhy>> m_phyByCell;  std::map<uint16_t, uint32_t> m_gnbByCell;
  std::map<uint16_t, RdlCellCounters> m_cum, m_lastClose;
  // ...
};
```

- **Custo:** um *callback* por slot e por célula, com aritmética inteira. Com SCS de 15 kHz (106 RBs a 20 MHz, como em `RBG 85/106` no G1), são 1000 slots/s por célula: no G1, 2 células × 30 s × 1000 = 60 mil chamadas. É desprezível perto da PHY. O custo real se mede no gate H13.0.

#### A.3.3 Mudanças pequenas fora da classe

- `RdlActuation`: um *getter* `bool IsSleeping(uint32_t gnb) const`, que devolve `m_savedTxPower.count(gnb) > 0`. É a única fonte do estado comandado. Não muda o comportamento.
- `scenario_rdl_multicell.cc` (e os demais cenários que forem usados): uma opção `--powerAllocation=used|bw`, com padrão `used`. O padrão reproduz as campanhas anteriores. Com `bw`, aplica-se `Config::SetDefault("ns3::NrGnbPhy::PowerAllocationType", EnumValue(NrSpectrumValueHelper::UNIFORM_POWER_ALLOCATION_BW))` antes de instalar os dispositivos. A instanciação do sampler fica logo depois do `RdlKpiSampler`.
- O cabeçalho do `rdl_kpi_timeseries.csv` **não muda**. A análise das execuções antigas continua lendo o mesmo formato.
- O executor certificado já copia todo `*.csv` do diretório de trabalho para `raw/` e o inclui nos hashes (`scripts/certification/run_ns3_certified.sh`, linhas 145–146). Também grava o sha256 do `rdl-nr-common.h` em `support_files_sha256`. Não é preciso mudar o executor.
- `run_native_campaign.sh` e `run_conflict_campaign.py` precisam repassar `--sim-arg` (o `run_conflict_experiment.py` já aceita), para que a campanha passe `--powerAllocation=bw`. O modo fica no `command` do manifesto e na coluna `power_alloc`.

### A.4 Modelos de potência

#### A.4.1 Modelo principal: 3GPP TR 38.864 V18.1.0, cláusula 5.1

Conferido no texto do TR (arquivo `38864-i10.zip` do arquivo público do 3GPP, documento "3GPP TR 38.864 V18.1.0 (2023-03)"; Tabelas 5.1-1 a 5.1-5 e fórmula de escala da cláusula 5.1).

**Configurações de referência (Tab. 5.1-1):**

- Set 1: FR1 TDD, 100 MHz, SCS 30 kHz, 64 TxRU, 55 dBm;
- Set 2: FR1 FDD, 20 MHz, SCS 15 kHz, 32 TxRU, 49 dBm.

**Potência relativa (Tab. 5.1-3), em u.r.:**

| Estado | Cat. 1, Set 1 | Cat. 1, Set 2 | Cat. 2, Set 1 | Cat. 2, Set 2 |
| :-- | --: | --: | --: | --: |
| Deep sleep (P1) | 1 | 1 | 1 | 1 |
| Light sleep (P2) | 25 | 25 | 2,1 | 2,1 |
| Micro sleep (P3) | 55 | 50 | 5,5 | 5 |
| Active DL (P4) | 280 | 200 | 32 | 26 |
| Active UL (P5) | 110 | 90 | 6,5 | 5,8 |

**Transição (Tab. 5.1-4 e 5.1-5):**

- tempo total: Cat. 1, deep 50 ms e light 6 ms; Cat. 2, deep 10 s e light 640 ms;
- energia adicional, em u.r.·ms: Cat. 1, deep 1000 e light 90; Cat. 2, deep 17000 e light 1088;
- durante a transição, consome-se a potência do estado de sono;
- micro sleep tem transição imediata.

**Escala do DL (cláusula 5.1):**

- P^DL = P_static + s_a·[P_dyn,ante + (s_f·s_p/η)·P_dyn,joint];
- P_static = P3 na linha de base (opcional: 1,5·P3);
- P_dyn,ante = A·(P4 − P_static) e P_dyn,joint = (1 − A)·(P4 − P_static), com η = 1;
- A = 0,4 na linha de base (opcionais 0,1 e 0,7);
- s_a: fração de TxRU ativas; s_f: razão de banda; s_p: razão de PSD por TxRU contra a referência.

O TR lista a ocupação de RBs e de símbolos entre as bases de escala admitidas, soma a potência do slot símbolo a símbolo e expressa o ganho como redução percentual contra a linha de base na mesma duração.

**Mapeamento para os cenários (hipóteses de modelagem, declaradas):**

- **Set por banda:** 20 MHz e 10 MHz (G1, S9, S12 e S15) usam o Set 2. Os cenários com o padrão de 100 MHz (G2, S10, S11 e S13; `bandwidth = 100e6` em `scenario_rdl_multicell.cc`) usam o Set 1. No S12 (10 MHz), s_f é multiplicado por 10/20, porque a banda de RF é metade da do Set 2.
- **s_a = 1.** Os cenários usam uma antena isotrópica 1×1 por gNB (`RdlBuildNrNetwork`) e não adaptam antenas. A antena simulada representa o arranjo inteiro.
- **Referência de potência:** s_p = 1 na potência nominal do cenário, ou seja, P_ref = 43 dBm (`txPowerDbm = 43.0`). Sob uma ação `TX_POWER`, s_p = P_TX/P_ref.
- **Por símbolo:** um símbolo com transmissão DL consome P3 + A·Δ + (1 − A)·Δ·s_f·s_p, com Δ = P4 − P3. Um símbolo sem transmissão, numa célula ativa, consome P3 (micro sleep). Como a expressão é afim em s_f·s_p, a soma na janela usa só os contadores:

  E_k = (T_slot/N_sym)·[ S_tx·(P3 + A·Δ) + (1 − A)·Δ·X + (N_slot·N_sym − S_tx)·P3 ],

  com S_tx = `data_sym` + `ctrl_sym` e:
  - no modo `bw`: X = `reg_ptx_mw` ÷ (`avail_rb` × P_ref[mW]);
  - no modo `used`: X = `sym_ptx_mw` ÷ P_ref[mW].
- **Sono emulado:** uma célula com `sleep_slots` > 0 consome, nesses slots, o estado mais profundo cujo tempo total de transição é menor que a duração do episódio de sono, conforme o próprio TR exige. Exemplos: Cat. 1, deep sleep (50 ms < 10 s); Cat. 2, light sleep, porque o deep de 10 s não cabe num episódio de 10 s. A energia de transição E_i entra uma vez por episódio. O vazamento (`sleep_data_reg` > 0) não altera a conta, mas é relatado (H13.4).
- **UL:** os cenários são DL; a potência de recepção UL é desprezada, como o TR faz para FDD.
- **Sinais comuns** (SSB, SIB): o 5G-LENA não os modela como ocupação de recursos. A energia da célula ociosa fica, então, no piso de micro sleep (P3). O TR trata a transmissão de SSB e SIB1 como fonte de consumo. É uma subestimação conhecida.
- **Categorias:** a Cat. 1 é a principal; a Cat. 2 entra na robustez (H13.3). O TR dá valores para as duas categorias sem associá-las a um tipo de equipamento. A escolha da Cat. 1 se justifica pelos tempos de transição de 6–50 ms, compatíveis com janelas de conflito de 8–10 s.

#### A.4.2 Modelo de robustez: EARTH (Auer et al., 2011)

- **Forma:** P_in = N_TRX·(P0 + Δp·P_out) para 0 < P_out ≤ P_max, e P_in = N_TRX·P_sleep para P_out = 0.
- **Parâmetros:**

  | Tipo | N_TRX | P_max (W) | P0 (W) | Δp | P_sleep (W) |
  | :-- | --: | --: | --: | --: | --: |
  | Macro | 6 | 20 | 130 | 4,7 | 75 |
  | Micro | 2 | 6,3 | 56 | 2,6 | 39 |
  | Pico | 2 | 0,13 | 6,8 | 4,0 | 4,3 |

  Os valores são para LTE com 2×10 MHz e MIMO 2×2.
- **Conferência:** feita na Tabela I de uma fonte secundária (arXiv:1901.10021, que os atribui ao relatório EARTH D2.3 e ao artigo de Auer et al.). O artigo original está atrás de *paywall* (IEEE Xplore), **a confirmar na tabela do original antes de citar números**. Os metadados do artigo foram conferidos no Crossref (DOI 10.1109/MWC.2011.6056691).
- **Mapeamento:** cada célula simulada é **um TRX de macro** (N_TRX = 1), porque é setor único com antena única. P_max = 20 W = 43 dBm, exatamente a potência nominal dos cenários.
  - P_out médio da janela: `reg_ptx_mw`/(`avail_rb`·N_sym·N_slot) no modo `bw`; `sym_ptx_mw`/(N_sym·N_slot) no modo `used`.
  - Célula ativa: P0 + Δp·P_out. Célula em sono emulado: P_sleep. Sem energia de transição, porque o EARTH não a define.
- **Unidades:** joules, como Σ_k P_in,k × 0,1 s.
- **Diferença que importa entre os modelos** (derivada dos parâmetros acima): desligar uma célula ociosa economiza 1 − 75/130 = 42 % da energia dela no EARTH, 1 − 1/50 = 98 % no TR Cat. 1/Set 2 e 1 − 1/5 = 80 % no TR Cat. 2/Set 2. Um teto de PRB economiza parcelas parecidas nos dois modelos (seção 2.3). Logo, comparações entre "desligar célula" e "limitar PRB", centrais no GreenRAN, dependem do modelo. É por isso que existe a H13.3.

#### A.4.3 Parâmetros versionados

`simulations/ns3/energy/energy_models.json` (novo):

- os parâmetros das Tabelas 5.1-1 a 5.1-5, os valores de A, η e P_static, o mapeamento de Set por banda e a tabela do EARTH;
- para cada valor, a fonte (documento, tabela e versão);
- o sha256 do arquivo, gravado no relatório de análise.

Mudar um parâmetro é um commit com motivo, como na curva de calibração da Fase 2 (`cardl/marl/calibration.py`, `EXPECTED_SHA256`).

### A.5 Métrica de energia e integração na análise

#### A.5.1 Métricas por execução (janela de conflito do catálogo, t0 < t ≤ t1, a mesma convenção de `window_stats`)

| Métrica | Definição | Unidade |
| :-- | :-- | :-- |
| `energy_conflict_tr1` | Σ células Σ janelas E_k, TR Cat. 1 | u.r.·s |
| `energy_conflict_tr2` | idem, TR Cat. 2 | u.r.·s |
| `energy_conflict_j` | Σ células Σ janelas P_in·0,1 s, EARTH | J |
| `energy_conflict_fullload_s` | `energy_conflict_tr1` ÷ P4 do Set: segundos equivalentes de célula a plena carga, para leitura | s |
| `bits_conflict` | 8 × Σ `rx_bytes` de `rdl_kpi_timeseries.csv` na janela (entregues à aplicação) | bit |
| `energy_per_bit_j` | `energy_conflict_j` ÷ `bits_conflict`; `None` se `bits_conflict` = 0 | J/bit (relatado em µJ/bit) |
| `energy_per_mbit_tr1` | `energy_conflict_tr1` ÷ (`bits_conflict`/10⁶) | u.r.·s/Mbit |
| `prb_occupancy_conflict` | Σ `data_reg` ÷ Σ(`avail_rb`·`sym_per_slot`·`slots`), por célula ativa | 0–1 |
| `sleep_time_s` | Σ `sleep_slots`·`slot_s` | s |
| `sleep_leak_reg` | Σ `sleep_data_reg` | REG |
| `ul_share` | Σ `ul_tb_bytes` ÷ Σ(`ul_tb_bytes` + `dl_tb_bytes`) | 0–1 |

A comparação entre baselines é pareada por semente:

- ΔE = E(B3) − E(Bx) nos três modelos;
- economia = 1 − E(B3)/E(B0), em %, a métrica do TR;
- Δ(J/bit).

#### A.5.2 Mudanças em `scripts/certification/analyze_conflict_runs.py`

- Novo módulo `scripts/certification/energy_model.py`:
  - dataclasses `Tr38864Model(category, set_by_bandwidth, A, eta, static_factor)` e `EarthModel(...)`;
  - `load_models(path)`, que confere o sha256;
  - `energy_window(cell_rows, model, t0, t1, sleep_episodes)`.
- `analyze_run()`:
  - se `raw/rdl_cell_state.csv` existir, calcula as métricas da tabela 5.1;
  - se não existir, devolve `None` nessas chaves. As execuções antigas continuam no relatório, com "—" nas colunas de energia;
  - os episódios de sono saem do `rdl_actuation_log.csv` (`CELL_STATE` `APPLIED`), cruzados com `sleep_slots`.
- `METRICS` ganha as colunas da tabela 5.1. `render()` ganha uma tabela de energia separada, por cenário × baseline e por modelo, com o modelo e o sha256 dos parâmetros no cabeçalho.
- O JSON do relatório inclui `energy_models_sha256` e `power_alloc` por execução.
- **Testes de unidade:**
  - célula ociosa a vida toda dá N_slot·T_slot·P3;
  - célula em sono dá P1 mais uma vez E1;
  - modo `used` dá a mesma energia com teto de 30 % e de 100 % quando todos os símbolos transmitem;
  - linhas sem `rdl_cell_state.csv` dão `None`.
- O nível 0, só com o log de atuação (o proxy atual do artigo: cota de PRB comandada e células ligadas), fica como coluna `energy_proxy_commanded`. Ele serve **só** para as campanhas sem instrumentação, rotulado como proxy.

### A.6 O que continua modelo, e como o GR4 fecha isso

#### A.6.1 O que é medição no simulador e o que é modelo

| Grandeza | Situação depois deste desenho |
| :-- | :-- |
| Ocupação de RB e símbolos, por slot e célula | **medida no simulador** (traço do PHY) |
| Potência de TX configurada e radiada (modo `bw`) | **medida no simulador** (atributo do PHY e contadores) |
| UEs conectados e escalonados | **medidos no simulador** |
| Vazamento em sono emulado | **medido no simulador** |
| Consumo da estação (W, J, u.r.) | **modelo** (TR 38.864 e EARTH), com parâmetros publicados, não do equipamento |
| Sono real da célula, tempos e energia de transição | **modelo** (Tab. 5.1-4 e 5.1-5 do TR); no simulador, o sono é potência de −30 dBm |
| Consumo de CU/DU, transporte e refrigeração | **fora do modelo** |

O texto dos artigos troca então "energia aproximada por PRBs ativos" por "energia estimada pelo modelo do 3GPP TR 38.864 a partir da ocupação de recursos medida no simulador". Não se escreve "energia medida".

#### A.6.2 Gate GR4 (testbed, `docs/10` §6, item 6)

O GR4 só fecha com medição física. Desenho do gate, a pré-registrar com o laboratório:

1. **Medidor:** potência AC em linha em cada elemento que a decisão afeta (RU/SDR, servidor do DU/CU), com registro ≥ 1 Hz e exatidão declarada pelo fabricante. No servidor, também a energia de CPU por RAPL, quando houver. As séries vão para `raw/` da execução, com hash, pela mesma cadeia de certificação, e são sincronizadas por NTP com o relógio da xApp.
2. **Ocupação de PRB pelo E2:** medida KPM de uso de PRB DL do 3GPP TS 28.552 (`RRU.PrbUsedDl`, a confirmar na especificação e no perfil TB0 de cada agente E2). As medidas PEE (`PEE.AvgPower`, `PEE.Energy`) do TS 28.552 também ficam a confirmar na especificação e no suporte do agente. Os perfis srsRAN e OAI têm 14 e 15 campos pendentes (`docs/10`), e o TB0 não passa com pendência.
   - **Cuidado já documentado:** no NORI, o `RRU.PrbUsedDl` do nó passou dos PRBs disponíveis (225 de 139 a 100 Mb/s), e o `DRB.UEThpDl` sai sempre 0 (`docs/06` §5.4).
   - O GR4 confere, então, o uso de PRB do KPM contra o log do escalonador do agente antes de usá-lo no modelo. Se não bater, a ocupação vem do log do escalonador.
3. **Calibração do modelo para o equipamento** (o mesmo padrão da curva teto → vazão da Fase 2):
   - medir o consumo ocioso, a plena carga e em 3–5 níveis de teto de PRB;
   - ajustar P_static e a inclinação por mínimos quadrados;
   - fixar o arquivo de parâmetros do laboratório com sha256.
4. **Critério do GR4**, em execuções que não entraram no ajuste:
   - (a) a energia por janela prevista pelo modelo calibrado, a partir da ocupação medida por KPM, fica dentro de ±10 % da medida em ≥ 90 % das janelas;
   - (b) o sinal da diferença pareada B3 − B0 na energia medida coincide com o previsto em ≥ 4 de 5 pares.
5. **Limite que o testbed não resolve:** num testbed com SDR, a RU tem consumo quase estático e o DU em CPU domina. O GR4 valida a cadeia instrumentação → modelo → métrica e o sinal das decisões **naquele equipamento**, não os watts de uma macro. O desligamento de célula também depende de o agente expor um canal de desligamento ("canais de potência e desligamento" do perfil, pendentes).

### A.7 Convivência com o docs/08 (malha fechada), que também altera `rdl-nr-common.h`

O docs/08 (§3.1, etapa E1) prevê ampliar o `RdlKpiSampler` com "uso de PRB, UEs conectados, estado (ligada, desligada) e potência" por célula, e criar o `RdlKpmExporter` e o modo `--control-socket`. Esses campos por célula são exatamente os deste desenho. Regras para as duas mudanças não colidirem:

1. **Uma fonte por grandeza.** O `RdlCellEnergySampler` é o único consumidor de `SlotDataStats`, `SlotCtrlStats`, `DlScheduling` e `UlScheduling`. O exportador do docs/08 lê `Cumulative(cellId)` e `ConnectedUes(cellId)` e calcula as diferenças da janela de decisão (0,2 s) por conta própria. Como os contadores são cumulativos, as duas cadências (0,1 s do CSV e 0,2 s do KPM) não interferem.
2. **Estado da célula:** a única fonte é `RdlActuation::IsSleeping`. O modo em passo travado do docs/08 reutiliza o `RdlActuation::Apply` atual, então o estado continua coerente.
3. **Fechamento da janela:** com `ownTimer = true` (modo cronograma), o sampler agenda o próprio `CloseWindow()`. No passo travado, o exportador do docs/08 pode chamar `CloseWindow()` na barreira, desde que o sampler seja criado com `ownTimer = false`. Nunca há dois temporizadores.
4. **Formato:** o `rdl_kpi_timeseries.csv` não muda de cabeçalho nos dois desenhos. O que for por UE ou por fatia (docs/08) vai para arquivos novos.
5. **Ordem:** este desenho entra primeiro, como etapa "E1a" do docs/08. O exportador consome a classe pronta, e o gate H13.0 (instrumentação neutra) vale também para o E1 do docs/08.
6. **Código:** um bloco delimitado (`// ---- Energia (docs/10, Parte A) ----`) logo depois do `RdlKpiSampler`; o exportador do docs/08 vem depois dele. Cada mudança é um commit próprio, com o pré-registro que a usa, nunca durante campanha. O sha256 do `rdl-nr-common.h` no manifesto separa as execuções de cada versão.
7. **Conflito de sementes (achado ao ler o docs/08):** o rascunho do pré-registro 11 (docs/08 §9) usa as sementes 12001–12005, que o pré-registro 09 já usou (`experiments/runs/nr_{S2,S13,S15}_{B3,B3A}_seed12001..12005`). Sugestão: 16001–16005, livres em `experiments/runs/`.

### A.8 Lista de correções (divergências achadas ao escrever este desenho)

| # | Onde | Divergência | Proposta |
| :-: | :-- | :-- | :-- |
| C17.1 | `src/core/reasoning.py` (`P_SLEEP_W = 4.3`, com `P0_W = 130.0` e `DELTA_P = 4.7`) | 4,3 W é o P_sleep da **pico** no EARTH; 130 W e 4,7 são da **macro**, cujo P_sleep é 75 W. Assim, s_energia(`CELL_STATE` = 0) = 1 − 4,3/130 = 0,967, em vez de 1 − 75/130 = 0,423. O sono pesa mais do que o próprio modelo citado indica. `N_TRX = 4` difere do 6 da macro (sem efeito, porque o escore é normalizado) | corrigir para o par coerente (macro) ou derivar do modelo do TR. Muda decisões do EEVS (G2, S9, S13): conferir no cronograma, sem ns-3, e pré-registrar antes de qualquer campanha |
| C17.2 | docstring de `Reasoning` | promete "Capacidade de Shannon com SINR real" e "Fila M/G/1 com curva sigmoide"; o código usa tabelas fixas (s_vazão = v/100, s_SLA por faixa de prioridade). O `docs/02` §4 descreve o código corretamente | corrigir a docstring |
| C17.3 | `rdl_kpi_timeseries.csv` (`RdlKpiSampler::Flush`) | só escreve células com pacotes na janela | documentar no `docs/03` e no cabeçalho; análises por célula não podem supor todas as células presentes |
| C17.4 | `rdl-nr-common.h` e `docs/03` | o modo de alocação de potência (`UniformPowerAllocUsed`, padrão) não está documentado; ele concentra a potência nos RBs usados (+5,2 dB por RB com teto de 30 %) | documentar; tratar como ameaça à validade nos artigos que usam teto de PRB no ns-3 (G1, S12) até a H13.6 quantificar |
| C17.5 | artigo SBRC, Limitações | "energia aproximada por PRBs ativos e células ligadas" | depois do pré-registro 12, trocar pelo texto da seção 6.1 e manter "não medida" até o GR4 |
| C17.6 | Fase 2 (`artigos/scripts/insights_complemento.py`, linha 9: `energy_ratio = min(100, teto_crit + teto_embb)/100`) | o "PRB ativo" da RDL-N2 é a soma dos tetos, não a ocupação | no artigo da Fase 2, chamar de "soma dos tetos de PRB (proxy)" |

### A.9 Referências novas (não inseridas no `references.bib`)

Marcadas **NOVA**. Metadados conferidos: o TR no próprio documento; o artigo do EARTH no Crossref. Os valores do EARTH ainda precisam ser conferidos na tabela do original.

```bibtex
% NOVA - conferida no documento original (38864-i10.docx, cabeçalho "3GPP TR 38.864 V18.1.0 (2023-03)")
@techreport{3gpp_tr38864,
  author      = {{3GPP}},
  title       = {Study on network energy savings for {NR} ({Release} 18)},
  institution = {3rd Generation Partnership Project (3GPP), Technical Specification Group Radio Access Network},
  type        = {Technical Report},
  number      = {TR 38.864},
  note        = {Version 18.1.0},
  year        = {2023},
  month       = mar,
  url         = {https://www.3gpp.org/ftp/Specs/archive/38_series/38.864/38864-i10.zip}
}

% NOVA - metadados do Crossref (DOI 10.1109/MWC.2011.6056691); valores da tabela de parâmetros a conferir no original
@article{auer2011earth,
  author  = {Auer, Gunther and Giannini, Vito and Desset, Claude and G{\'o}dor, Istv{\'a}n and
             Skillermark, Per and Olsson, Magnus and Imran, Muhammad Ali and Sabella, Dario and
             Gonzalez, Manuel J. and Blume, Oliver and Fehske, Albrecht},
  title   = {How Much Energy Is Needed to Run a Wireless Network?},
  journal = {IEEE Wireless Communications},
  volume  = {18},
  number  = {5},
  pages   = {40--49},
  year    = {2011},
  month   = oct,
  doi     = {10.1109/MWC.2011.6056691}
}
```

Grafias divergentes entre fontes (Crossref "Oliver Blume" e "Muhammad Imran"; repositório do imec "Olivier" e "Muhammad Ali"): conferir na página do artigo antes de submeter.

### A.10 Etapas

| Etapa | Entrega | Gate |
| :-- | :-- | :-- |
| EN0 | campanha 10 concluída e analisada; nenhum commit antes | — |
| EN1 | `RdlCellEnergySampler`, `IsSleeping`, `--powerAllocation` e repasse de `--sim-arg` no executor de campanha | compila; H13.0 (instrumentação neutra) |
| EN2 | `energy_model.py`, `energy_models.json` e colunas em `analyze_conflict_runs.py`; testes de unidade | testes verdes; execuções antigas analisadas sem mudança nas colunas existentes |
| EN3 | piloto: G1 e G2 × B0 e B3 × semente 9103, modo `bw` (não confirmatório) | todas as colunas preenchidas; H13.4 e H13.5 avaliáveis; duração medida |
| EN4 | pré-registro 12 fechado e commitado antes da campanha | seção 11 |
| EN5 | campanha e análise; artigos atualizados só pelos scripts | — |

### A.11 Rascunho do pré-registro 12 (não registrado)

Formato dos pré-registros 08–10. É fechado e commitado depois do piloto (EN3) e antes da campanha.

#### A.1 Objetivo

Estimar a energia que cada baseline gasta na janela de conflito dos cenários com ações de energia, com o modelo de potência do 3GPP TR 38.864 aplicado à ocupação de recursos medida no ns-3. Verificar se o sinal das diferenças se mantém num segundo modelo (EARTH).

#### A.2 Estado do código

- O commit deste pré-registro, o mesmo da execução, com `RdlCellEnergySampler`, `--powerAllocation`, `energy_model.py` e `energy_models.json` (sha256 citado aqui).
- O B3 usa a agregação do EEVS que for o padrão nesse commit (`mean` ou `additive`, conforme o merge de `eevs-aditivo-padrao`), declarada aqui.

#### A.3 Desenho

- **Cenários:** G1, G2, S9, S10, S12, S13 e S15, os que têm proposta de `energy_saving` no catálogo. S11 e S14 ficam fora: não têm ação de energia.
- **Baselines:** B0, B1, B2 e B3.
- **Modo de potência:** `--powerAllocation=bw` em todas as execuções. Somente no G1, também `used` (H13.6).
- **Sementes:** **13001 a 13005**, nunca rodadas (conferido em `experiments/runs/` em 2026-11-12), as mesmas para todos os baselines.
- **Execuções:** 7 × 4 × 5 = 140, mais 20 do G1 em `used`, num total de 160.
- **Duração estimada:** pelas estimativas do pré-registro 10 (S12 ≈ 37 min, S10 e S13 ≈ 25 min, G1 ≈ 6,5 min, S9, S15 e G2 < 2 min por execução), cerca de 35 h de CPU, ou cerca de 18 h de relógio com 2 em paralelo. O piloto corrige a estimativa, porque o modo `bw` muda a carga da PHY.
- **Comandos** (Ubuntu do WSL, em primeiro plano, no painel Terminal):

  ```bash
  bash scripts/run_native_campaign.sh --scenarios "G1 G2 S9 S10 S12 S13 S15" --baselines "B0 B1 B2 B3" \
    --seeds 13001-13005 --jobs 2 --sim-arg "--powerAllocation=bw"
  bash scripts/run_native_campaign.sh --scenarios "G1" --baselines "B0 B1 B2 B3" \
    --seeds 13001-13005 --jobs 2 --sim-arg "--powerAllocation=used" --run-suffix U
  ```

  `--sim-arg` e `--run-suffix` são opções novas do executor (etapa EN1). O sufixo evita colisão de `run_id` entre os dois modos (por exemplo `nr_G1_B3U_seed13001`; o padrão `B\d[A-Z]?` do analisador aceita).

#### A.4 Hipóteses e critérios

Comparação pareada por semente, na janela de conflito do catálogo. Modelo principal: TR 38.864 Cat. 1; robustez: Cat. 2 e EARTH.

| Hipótese | Cenário | Critério |
| :-- | :-- | :-- |
| H13.0 (gate, antes da campanha) | G1/B3 e S13/B0, semente 11001, modo `used` | `rdl_kpi_timeseries.csv` e `rdl_actuation_log.csv` com sha256 idêntico ao das execuções da campanha 10. Se falhar, a instrumentação não é neutra e a campanha não começa |
| H13.1a | G1 | `energy_conflict_tr1` do B3 ≥ a do B0 em ≥ 4/5 sementes. Justificativa: o B3 aplica o teto de 80 % do RANSlicer, e o B0 fica a maior parte de cada segundo no teto de 30 % do EnergySaver (cronograma da semente 9101: 20 ações aplicadas no B0, 9 no B3) |
| H13.1b | G1 | `energy_per_bit_j` e `energy_per_mbit_tr1` do B3 < as do B0 em ≥ 4/5 sementes. Justificativa: o consumo estático domina, e o B3 entrega mais bits (semente 9101: 30,30 contra 23,30 Mb/s, `p3_exploratorio_semente_unica.csv`) |
| H13.2a | G2 | `energy_conflict_tr1` do B0 (desliga as duas RUs) < a do B3 em ≥ 4/5 sementes |
| H13.2b | G2 | `energy_per_mbit_tr1` do B3 < a do B0 em ≥ 4/5 sementes (o B0 perde a cobertura; com `bits_conflict` = 0, o B0 conta como pior) |
| H13.3 (robustez entre modelos) | todos | o sinal de ΔE(B3 − B0) é o mesmo em TR Cat. 1, TR Cat. 2 e EARTH em ≥ 90 % dos pares (cenário, semente). Cenário em que isso falhar terá a conclusão de energia declarada dependente do modelo |
| H13.4 (consistência do sono emulado) | execuções com `CELL_STATE` = 0 aplicado | `sleep_leak_reg` ≤ 1 % dos REG da mesma célula no segundo anterior ao sono. Se falhar, a energia de sono daquela execução é relatada como limite inferior |
| H13.5 (UL desprezível) | todas | `ul_share` ≤ 1 % na janela de conflito. Se falhar, a ocupação é relatada como limite superior (DL + UL) |
| H13.6 (artefato da alocação de potência) | G1, `bw` × `used` | sem direção: diferença pareada de `thp_conflict` (B3 − B0) entre os modos, com IC 95 %. Quantifica quanto o modo `used` atenua a perda de vazão do teto de 30 % |

- **Descritivo, em todos os cenários e modelos:** `energy_conflict_*`, economia contra o B0 (%), `energy_per_bit_j`, `prb_occupancy_conflict`, `sleep_time_s`, `thp_conflict` e `delay_conflict_ms`, com IC 95 % e diferenças pareadas B3 − Bx.
- **Sem comparação de vazão com a campanha 10:** o modo `bw` muda o rádio. As vazões deste pré-registro são de outra configuração e não substituem as da campanha 10.

#### A.5 Regras de relato

- Execução com falha do ns-3 é repetida uma vez com a mesma semente (`--retry-failed`). Se falhar de novo, entra como falha.
- Interrupção (desligamento, falta de disco ou de memória): retomada com o mesmo comando; execuções incompletas são refeitas desde o início.
- A energia é sempre chamada de "estimada pelo modelo X a partir da ocupação medida no simulador", nunca de "medida".
- `energy_models.json` não muda depois do registro. Uma correção de parâmetro vira reanálise declarada como desvio, com as duas versões relatadas.
- Nada fixado aqui é alterado depois de ver os dados.

### A.12 Fontes

- Código: `simulations/ns3/rdl-nr-common.h`, `simulations/ns3/scenario_rdl_multicell.cc`, `scripts/certification/analyze_conflict_runs.py`, `scripts/certification/run_ns3_certified.sh`, `src/core/reasoning.py`.
- 5G-LENA v5.1 instalado (`~/ns3-oran-workspace/ns-3-oran/contrib/nr`): `model/nr-gnb-phy.{h,cc}`, `model/nr-phy.h`, `model/nr-gnb-mac.{h,cc}`, `helper/nr-spectrum-value-helper.cc`.
- Execuções: `experiments/runs/nr_G1_B3_seed9101/` (formato dos arquivos), manifestos `nr_*_seed1100[1-5]` (durações parciais da campanha 10) e listagem das sementes usadas em `experiments/runs/`.
- Dados dos artigos: `artigos/dados/insights/p3_exploratorio_semente_unica.csv`.
- 3GPP TR 38.864 V18.1.0, cláusula 5.1 (texto conferido no documento do arquivo público do 3GPP).
- EARTH: Auer et al. (2011); valores conferidos na Tabela I de arXiv:1901.10021, a confirmar no original.

---

## Parte B — Plano de fatiamento para o testbed sem slicing: P1 (fatia no núcleo) e P4 (fatiamento na pilha aberta)

**Estado:** proposta, 2026-11-24. Detalha as propostas P1 e P4 da [varredura dos testbeds, §B.7](compliance/VARREDURA_TESTBEDS_OPENRAN_BRASIL.md), escritas depois de a equipe do GreenRAN informar, em 2026-11-12, que o testbed não terá fatiamento ([doc 10](10_testbed_greenran_energia_fatiamento.md)). Nada aqui foi implementado ainda.

### B.1 Onde P1 e P4 entram

A arbitragem da RDL não depende de fatiamento: a cota de PRB por fatia (`PRB_QUOTA`) é um dos parâmetros controlados (`src/e2/rc/control_parameter.py`). A falta de fatiamento no testbed afeta o papel do xSlice (hoje a qSlice), o RANSlicer-GreenRAN, os cenários com cota por fatia (S0, S1, S2, S6, S7, S8, S12, S14 e G1) e o gate TB7.

| Proposta | O que preserva | Prazo | Quem faz |
| :-- | :-- | :-- | :-- |
| P3 (teto de PRB da célula) | o conflito de PRB, sem fatias | imediato | RDL |
| **P1 (fatia no núcleo)** | o RANSlicer com fatia real, decidida pela xApp ou pela rApp e aplicada no 5GC | médio | RDL com o GT IQoS (UFPA) |
| **P4 (fatiamento na pilha aberta)** | a cota de PRB por fatia via E2SM-RC, como na norma | longo | grupo do GreenRAN e parceiros (entregáveis de código de fatiamento com a ASSE) |
| P5 (separar a evidência) | regra de relato: o que foi medido no ns-3 e o que foi medido no testbed | sempre | artigos |

Descrição: P1 e P4 não competem. O P1 dá fatia real logo, mas com troca lenta (no núcleo); o P4 dá a cota de PRB por fatia na RAN, que é o que a RDL arbitra na janela de 200 ms, mas depende de desenvolvimento na pilha.

### B.2 P1: fatia no núcleo (5GC)

#### B.2.1 Ideia

Cada fatia é um S-NSSAI (SST e SD) no núcleo, com DNN, SMF e UPF próprios e QoS ou AMBR por fatia. A decisão de fatia (que UE fica em que fatia, e com que limite) vem do RANSlicer-GreenRAN, da rApp Resource_Optimizer_GR ou da RDL; a troca acontece no núcleo. É o caminho que o GT IQoS da UFPA já percorreu no testbed: xApp classificadora e gerenciadora de fatias em srsRAN, RIC do O-RAN SC e Open5GS, trocando a fatia do UE pelo SST da sessão PDU no núcleo, com vazão e PRB do KPM como entradas ([varredura, §B.3](compliance/VARREDURA_TESTBEDS_OPENRAN_BRASIL.md)).

#### B.2.2 Arquitetura

| Camada | Componente | Papel no P1 |
| :-- | :-- | :-- |
| UE | UEs comerciais ou srsUE com mais de um S-NSSAI permitido | pedem a sessão PDU na fatia indicada |
| RAN | gNB srsRAN (ou OAI) com a lista de S-NSSAI da célula | anuncia as fatias; não precisa de cota de PRB por fatia |
| Núcleo | Open5GS: AMF, NSSF, UDM e UDR comuns; um SMF e um UPF por fatia | seleciona SMF e UPF pelo S-NSSAI ([exemplo com Open5GS e srsRAN][s5ui-srsran]; [com UERANSIM][s5ui-snssai]); limita cada fatia pelo AMBR ou QoS da assinatura |
| Near-RT RIC | RIC do O-RAN SC, xApp RDL, RANSlicer-GreenRAN, KPM | o RANSlicer propõe; a RDL arbitra com as demais xApps |
| Atuador do núcleo (novo) | adaptador entre a RDL e o provisionamento do Open5GS | aplica a troca de fatia e o limite por fatia; devolve o resultado como um ACK do RC |
| Non-RT RIC | rApp Resource_Optimizer_GR e A1 21000 | intenção por fatia, como já é para o RANSlicer |

Descrição: o que é novo para a RDL é só o atuador do núcleo e o parâmetro que ele aplica; KPM, arbitragem, Safety Guard e registro continuam os mesmos.

#### B.2.3 Mudanças na RDL

| Peça | Mudança |
| :-- | :-- |
| Parâmetro | `SLICE_ASSIGN` (param_id 7): fatia (índice na lista de S-NSSAI do perfil do testbed) de um UE; e `SLICE_AMBR` (param_id 8), limite por fatia em Mb/s. Sem capacidade padrão: só despachados quando o perfil do testbed declara o atuador do núcleo (fail-closed, como `CELL_STATE` e `A3_OFFSET`). |
| Safety Guard | faixa e frequência por UE: no máximo uma troca de fatia por UE a cada `T_troca` (a medir, provavelmente segundos), porque a troca reanexa a sessão |
| Percepção | conflitos novos: `SLICE_ASSIGN` × `HANDOVER` do mesmo UE (indireto) e `SLICE_AMBR` × `PRB_QUOTA` ou `TX_POWER` na mesma célula (indireto); disputa de `SLICE_AMBR` entre o RANSlicer e outra xApp (direto) |
| RDL-N2 | entram nas famílias do docs/07 da Fase 2 (§8): `SLICE_AMBR` direto na família E e os pares na família B; `SLICE_ASSIGN` × `HANDOVER` numa família nova, só depois de haver conflitos reais |
| Laço | a troca de fatia fica fora da janela de 200 ms: a RDL arbitra na janela, mas a ação só é confirmada quando o núcleo responde. A histerese do Refinement cobre o tempo de reanexação. |
| Despacho | o `control_dispatcher` ganha o backend do núcleo ao lado do E2; o registro da decisão e o ACK seguem o formato da cadeia E2, marcados como `canal: núcleo` |
| KPM e fatia do UE | a fatia de cada UE vem do núcleo (SST da sessão), como fez o GT IQoS, enquanto a RAN não reportar `DRB.NetworkSlicing.SST` no KPM |

Descrição: param_ids 7 e 8 seguem os já usados (1 a 6, `src/e2/rc/control_parameter.py`); os nomes são propostas.

#### B.2.4 Etapas e portões

| Portão | Entrega | Critério |
| :-- | :-- | :-- |
| C0 | Perguntas ao GT IQoS respondidas (§B.2.6) e acesso ao código e à configuração deles | mecanismo de troca de fatia conhecido e reproduzível |
| C1 | Open5GS com duas fatias (SST 1 eMBB e SST 2 URLLC), um SMF e um UPF por fatia, na bancada do projeto (k3s, Helm) | um UE conecta em cada fatia; o tráfego passa pelo UPF certo |
| C2 | Limite por fatia aplicado e medido | vazão de cada fatia respeita o limite configurado |
| C3 | Atuador do núcleo com testes contra o núcleo real (sem backend falso; regra do projeto desde 2026-12-02) | troca de fatia e limite aplicados com ACK e motivo de recusa |
| C4 | `SLICE_ASSIGN` e `SLICE_AMBR` na RDL (parâmetros, Safety Guard, percepção, registro) | testes de unidade; conflitos detectados nos casos sintéticos |
| C5 | Malha com o RANSlicer na bancada (NORI ou srsRAN emulado) e o atuador do núcleo | o RANSlicer propõe, a RDL arbitra com a EnergySaver, o núcleo aplica, o KPM mostra o efeito |
| C6 | Testbed da UFPA | TB7 com fatia real no núcleo; tempo de troca medido |

Descrição: C1 a C5 podem ser feitos na bancada do projeto, sem depender do testbed; C6 depende do acesso à ilha do GreenRAN.

#### B.2.5 Riscos

| Risco | Efeito | Mitigação |
| :-- | :-- | :-- |
| Troca de fatia lenta (reanexação da sessão) | não cabe na janela de 200 ms; a disputa com o PRB da RAN muda de escala de tempo | tratar como decisão Non-RT (A1) ou com histerese longa; medir em C6 |
| UE comercial sem suporte a vários S-NSSAI | a troca não acontece | srsUE na bancada; confirmar os UEs da ilha |
| Fatia no núcleo não isola recursos de rádio | a fatia URLLC divide os PRBs com a eMBB; o atraso no ar não melhora | combinar com P3 (teto de PRB da célula) ou P2 (peso por UE); relatar como limite |
| Mecanismo do GT IQoS não documentado | retrabalho em C0 | pedir o código cedo |

#### B.2.6 Perguntas ao GT IQoS

1. Como a xApp troca a fatia: provisionamento da assinatura no Open5GS seguido de nova sessão, modificação da sessão existente ou outro meio? Quanto tempo leva?
2. Versões de Open5GS, srsRAN e RIC do O-RAN SC, e os arquivos de configuração das fatias.
3. Que UEs foram usados, e se aceitam mais de um S-NSSAI.
4. Se o limite por fatia foi aplicado pelo AMBR da sessão, pela QoS do PCF ou pelo UPF.
5. Se o código pode ser usado no projeto, e sob que licença.

### B.3 P4: fatiamento na pilha aberta

#### B.3.1 Estado das pilhas

| Pilha | Fatiamento | E2 | Observação |
| :-- | :-- | :-- | :-- |
| srsRAN Project | listado no Anexo IV do testbed; S-NSSAI (SST e SD) por célula na configuração do gNB ([referência de configuração][srs-cfg]); RAN slicing nas notas da versão 24.10 ([notas][srs-rel]) | KPM e RC; no RC, só CONTROL Style 2 ([documentação][srs-pdf]). O RIC simplificado da SRS traz uma xApp de exemplo que muda a cota de PRB por fatia pelo RC CONTROL Style 2 ([oran-sc-ric][srs-ric], [simple_rc_xapp.py][srs-rc]) | a documentação de fevereiro de 2026 diz que o srsRAN Project foi descontinuado e passou ao OCUDU ([PDF][srs-pdf]): a trilha precisa confirmar onde o fatiamento e o E2 continuam |
| OAI (com FlexRIC) | por um modelo de serviço próprio do FlexRIC (controle e indicação de fatia), com a xApp `xapp_slice_moni_ctrl` ([nSxApp][nsxapp]; [OAI e FlexRIC][oai-flexric]) | sem RC CONTROL Style 2 no testbed (Anexo IV) | a RDL fala RMR com o RIC do O-RAN SC; com o FlexRIC, precisa de ponte E42 ↔ RMR ou rodar como xApp do FlexRIC |

Descrição: um trabalho externo já controlou a cota de PRB por fatia (razões mínima, máxima e dedicada) em srsRAN e em OAI com a mesma xApp ([xDevSM][xdevsm]); isso indica que a cota existe nas duas pilhas, mas não substitui a confirmação na ilha.

#### B.3.2 Trilha A: srsRAN (ou OCUDU) com o RIC do O-RAN SC

| Etapa | Entrega | Critério |
| :-- | :-- | :-- |
| A0 | Confirmar com o GERCOM e com a ilha qual pilha e versão vão rodar (srsRAN Project ou OCUDU) | versão e commit no perfil do testbed (TB0) |
| A1 | Duas fatias por célula na configuração do gNB e no núcleo | UEs nas duas fatias; tráfego separado |
| A2 | Cota de PRB por fatia pela xApp de exemplo da SRS | razão máxima por fatia muda a vazão medida |
| A3 | Capturar o E2 Setup e o RIC Control (tshark), para fixar Style, Action, IDs dos RAN Parameters e o leiaute | IDs no perfil do testbed; leiaute documentado |
| A4 | Estender o codec da RDL para o leiaute da pilha (hoje só o leiaute plano do NORI; doc 10) | ida e volta do codec com as mensagens capturadas em A3 |
| A5 | KPM por fatia (nomes 3GPP) na kpm-probe | vazão, PRB e atraso por fatia no KPM |
| A6 | RANSlicer, EnergySaver e RDL no testbed | TB7 com cota por fatia via E2 |

Descrição: visão geral; o detalhamento de A3, A4 e A5, que são as três peças que faltam à RDL, está em §B.3.2.1 a §B.3.2.6.

##### B.3.2.1 Ponto de partida

O codec E2 que a xApp RDL e a kpm-probe usam no E2 real (`src/e2/v3/codec.py`) já codifica o E2SM-RC v03.01 com o ASN.1 compilado (`asn1tools`, ASN.1 do NORI fixado por commit e sha256) e já implementa a ação de cota de PRB por fatia. A diferença para o srsRAN está na **árvore de RAN Parameters** e no **UE do cabeçalho**:

| Item | NORI (aceito hoje) | srsRAN, pela xApp de exemplo da SRS ([e2sm_rc_module.py][srs-rcmod]) |
| :-- | :-- | :-- |
| Estilo e ação | RC CONTROL Style 2, Action 6 (Slice-level PRB quota) | o mesmo (`send_control_request_style_2_action_6`) |
| Formatos | Control Header Format 1; Control Message Format 1 | os mesmos |
| UE no cabeçalho | `gNB-UEID` nominal (a cota é por fatia; o NORI só registra o UE em log) | `gNB-DU-UEID` com o `gNB-CU-UE-F1AP-ID` do UE |
| Árvore de parâmetros | 1 = RRM Policy Ratio List, lista de estruturas com 3 = SST, 4 = Max, 5 = Min, 6 = Dedicated | 1 RRM Policy Ratio List (lista) → 2 RRM Policy Ratio Group (estrutura) → 3 RRM Policy (estrutura) → 5 RRM Policy Member List (lista) → 6 RRM Policy Member (estrutura) → 7 PLMN Identity e 8 S-NSSAI (9 SST, 10 SD); 11 Min, 12 Max e 13 Dedicated PRB Policy Ratio |
| Unidade das razões | inteiro, porcentagem | inteiro, porcentagem de 0 a 100; Max < Min é recusado pela própria xApp |
| RAN Function ID do RC | 3 | 3 (padrão da xApp de exemplo) |
| Versão do E2SM-RC | v03.01 | o gNB declara v03.00 ([tutorial do Near-RT RIC][srs-tut]); o ASN.1 da xApp não foi conferido |
| Mensagem RMR | 12040 | 12040 |

Descrição: a posição de 11 a 13 na árvore (irmãos do 5, dentro do 3) vem dos comentários e da indentação do código da SRS, não de texto explícito; o próprio código anota que o ID 4 não existe na norma. A captura (A3) é que fixa a árvore.

**Licença:** o `oran-sc-ric` da SRS é AGPL-3.0. Ele entra só como ferramenta externa de captura e de comparação; nenhum trecho é copiado para a RDL (Apache-2.0). O ASN.1 continua vindo do NORI ou da especificação O-RAN, conferido por sha256.

##### B.3.2.2 Bancada da captura (A1 e A2)

Antes do testbed, na bancada do projeto (WSL, k3s, Helm), para não depender do acesso à ilha:

| Peça | Escolha | Observação |
| :-- | :-- | :-- |
| gNB | srsRAN Project (ou OCUDU) na versão que o GERCOM confirmar em A0, com ZMQ (rádio por software) | `e2: enable_du_e2: true, e2sm_kpm_enabled: true, e2sm_rc_enabled: true`; duas fatias em `cell_cfg.slicing` (SST 1 e SST 2, com `sched_cfg.min_prb_policy_ratio` e `max_prb_policy_ratio`) ([referência de configuração][srs-cfg]; [exemplo de gNB com ZMQ][srs-zmq]) |
| UEs | srsUE com ZMQ, um por fatia | os UEs pedem a sessão no S-NSSAI da sua fatia |
| Núcleo | Open5GS com os dois S-NSSAI (a mesma peça do P1, portão C1) | sem a fatia no núcleo o UE não entra na fatia 2 ([discussão #602 do srsRAN][srs-602]) |
| Near-RT RIC | a Release J que a bancada usa desde 2026-11-27 (plano escrito com a Release I); o `oran-sc-ric` da SRS (i-release) como referência se o RIC recusar o E2 Setup | a kpm-probe e a xApp RDL rodam na Release I |
| Captura | `tcpdump` na interface SCTP do E2 (porta 36421 do gNB e 36422 do E2Term) e dissecação com `tshark` | o mesmo procedimento da bancada NORI (doc 04) |

Descrição: rodar tudo por ZMQ na bancada tira o rádio do caminho; o objetivo de A1 e A2 é ter o E2 do srsRAN funcionando com duas fatias e a xApp de exemplo mudando a cota, que é a referência do que o gNB aceita.

##### B.3.2.3 A3: captura e fixação do perfil

| Mensagem | O que extrair | Campo do perfil (`configs/testbed_ufpa/backends/srsran_gercom.yaml`) |
| :-- | :-- | :-- |
| E2 Setup Request: RAN Function Definition do RC | RAN Function ID, OID, versão, estilos e ações de CONTROL anunciados, lista de RAN Parameters da ação 6 (IDs, nomes, tipos) | `rc.version`, `rc.ran_function_id`, `rc.prb_quota.param_ids`, `rc.prb_quota.layout` |
| E2 Setup Request: RAN Function Definition do KPM | RAN Function ID, OID, estilos de REPORT, nomes de métricas, se aceita rótulo de fatia (`sliceID`) | `kpm.version`, `kpm.ran_function_id`, `kpm.metrics`, `kpm.slice.ue_sst` |
| RIC Control Request da xApp de exemplo | bytes do cabeçalho e da mensagem para uma entrada conhecida (PLMN, SST, SD, Min, Max, Dedicated) | arquivos de referência dos testes do codec (A4) |
| RIC Control Acknowledge ou Failure | se o gNB aplica, recusa ou ignora; causa da recusa | regras de ACK e de recusa da kpm-probe |
| KPM antes e depois do Control | efeito da cota na vazão de cada fatia | critério de A2 |

**Perguntas que a captura precisa responder:**
1. A cota vale para a fatia inteira ou só para o UE do cabeçalho? A xApp de exemplo manda o F1AP ID de um UE. Se a cota for por fatia, a RDL envia o UE nominal, como no NORI. Se for por UE, o `PRB_QUOTA` da RDL vira uma ação por UE da fatia, e a percepção precisa saber disso.
2. Como a cota do RC se combina com o `sched_cfg` estático da configuração: substitui, limita ou soma?
3. A razão dedicada (13) reserva PRBs mesmo sem tráfego? A xApp de exemplo usa 100 por padrão. A convenção da RDL (`PRB_QUOTA` = teto da eMBB) precisa de uma regra de tradução fixada aqui (§B.3.2.4).
4. O gNB anuncia a ação 6 no E2 Setup? Se não anunciar, a RDL não despacha (registro de capacidades em modo estrito, `src/e2/rc/capability_registry.py`).

**Saída:** os PCAPs com sha256 em `experiments/` (fora do git, como as demais evidências brutas), o perfil sem `A_CONFIRMAR` nos campos de RC e KPM e uma nota em `docs/compliance/` com a dissecação. Fecha os gates TB0 a TB4 na bancada e prepara TB5 e TB6.

##### B.3.2.4 A4: extensão do codec

| Peça | Mudança | Arquivo |
| :-- | :-- | :-- |
| Leiaute | `layout` lido do perfil: `nori_flat` (atual) ou `oran_nested` (árvore 1 → 2 → 3 → 5 → 6 → 7, 8 (9, 10); 11, 12, 13) | `src/e2/v3/codec.py` (`rc_slice_quota_message`) |
| IDs | os IDs da árvore vêm de `rc.prb_quota.param_ids` do perfil, conferidos contra o E2 Setup; sem coincidência, o despacho é recusado (fail-closed) | `src/e2/v3/codec.py`, `src/e2/rc/capability_registry.py` |
| Cabeçalho | UE `gNB-DU-UEID` (F1AP ID) além do `gNB-UEID` nominal, escolhido pelo perfil; UE real só se A3 mostrar que a cota é por UE | `rc_slice_quota_header` |
| Fatia | PLMN, SST e SD de cada fatia vêm do perfil (o NORI só usa SST) | `SlicePrbQuota` |
| Tradução da convenção | `PRB_QUOTA` da RDL = teto da fatia eMBB → Max da eMBB; Min e Dedicated fixos por fatia no perfil; a fatia protegida (URLLC) recebe Min fixo. A regra fica no perfil e no registro da decisão | `src/e2/rc/mapper.py` |
| ASN.1 | se a versão anunciada pelo gNB for a v03.00, compilar o ASN.1 dessa versão com sha256 fixado (`ensure_asn1`), sem trocar o do NORI | `src/e2/v3/codec.py` |
| Decodificação | ida e volta nos dois leiautes; a kpm-probe registra o leiaute usado em cada RIC Control | `src/e2/v3/codec.py`, `deploy/helm/xapp-kpm-probe` |

**Testes:**
- arquivos de referência de A3: para a mesma entrada, o codec da RDL tem de gerar os mesmos bytes que a xApp da SRS (o APER é determinístico) e decodificar os bytes dela sem perda;
- o `tshark` disseca o RIC Control da RDL igual ao da SRS;
- o leiaute `nori_flat` continua byte a byte igual ao de hoje (as campanhas na bancada NORI não mudam);
- perfil com `A_CONFIRMAR` ou IDs divergentes do E2 Setup: despacho recusado com motivo.

**Critério:** os testes passam e, na bancada de A2, o RIC Control enviado pela kpm-probe muda a vazão da fatia como o da xApp de exemplo (TB5 e TB6).

##### B.3.2.5 A5: KPM por fatia

O que o srsRAN Project declara no tutorial do Near-RT RIC ([limitações][srs-tut]): REPORT Styles 1 a 5; período de medida de no mínimo 1 s; as métricas `DRB.UEThpDl`, `DRB.UEThpUl`, `DRB.RlcPacketDropRateDl`, `DRB.PacketSuccessRateUlgNBUu`, `DRB.RlcSduTransmittedVolumeDL` e `DRB.RlcSduTransmittedVolumeUL`, mais CQI, RSRP e RSRQ "dummy". Nenhuma métrica com rótulo de fatia é citada, e o tutorial é de 2024 (pode estar desatualizado).

| Caminho | Como | Quando usar |
| :-- | :-- | :-- |
| K1: rótulo de fatia | assinar com `labelInfoList` com `sliceID` (S-NSSAI) em vez de `noLabel` (hoje a kpm-probe pede `noLabel`, `kpm_action_definition`) | se A3 mostrar o rótulo no RAN Function Definition |
| K2: KPM por UE e mapa UE → fatia | REPORT Style 4 ou 5 (o codec já decodifica o Indication Format 3, por UE) e soma por fatia na kpm-probe, com o mapa UE → S-NSSAI vindo da configuração dos UEs ou do núcleo (P1) | padrão, se K1 não existir |
| K3: medida fora do E2 | vazão e atraso por fatia no UPF de cada fatia (P1) ou na aplicação | só para validar K1 ou K2, nunca como entrada das xApps |

**Lacunas que mudam o que as xApps veem:**
- **Atraso:** nenhuma métrica de atraso está na lista. A qSlice decide pelo atraso da fatia URLLC; sem ela, a qSlice não roda no srsRAN. Saídas: pedir ou desenvolver uma métrica de atraso por DRB do 3GPP TS 28.552 (o nome exato a escolher com a equipe da pilha) como parte do P4, ou deixar a qSlice só no ns-3 (P5).
- **PRB por fatia:** sem uso de PRB por fatia, o RANSlicer e a percepção de conflito implícito de `PRB_QUOTA` (nível 3 da governança) ficam sem a medida que usam no NORI (`sst1_prb_share_pct`).
- **Período:** com 1 s de período mínimo, a RDL recebe KPM a cada 1 s, e não a cada 200 ms como no ns-3; a janela de decisão continua de 200 ms, mas as xApps decidem sobre medidas de 1 s. Isso entra no relato.

**Critério:** vazão por fatia no KPM coerente (±10 %) com a medida no UPF ou na aplicação (K3), nas duas fatias, com a cota mudando.

##### B.3.2.6 A6: integração e TB7

1. A kpm-probe e a xApp RDL com o perfil `srsran_gercom` completo; RANSlicer-GreenRAN e EnergySaver-GreenRAN como proponentes (papéis `ranslicer` e `energysaver` em `src/main.py`).
2. Cenário com as duas fatias e a EnergySaver propondo teto de PRB (no testbed ela não tem canal de potência, varredura §B.5): conflito direto de `PRB_QUOTA` na mesma fatia, arbitrado pela RDL.
3. Cadeia completa registrada como na bancada NORI: E2 Setup, subscrição, KPM_t0, decisão, RIC Control, ACK e KPM_t1 com o efeito por fatia (`scripts/closed_loop/verificar_cadeia.py`).
4. Primeiro na bancada (srsRAN por ZMQ), depois na ilha do GreenRAN, com o mesmo perfil e só os endereços trocados.

**Responsabilidades:**

| Parte | RDL (este projeto) | GERCOM, ilha e grupo do GreenRAN |
| :-- | :-- | :-- |
| A0 versão da pilha | perguntar e registrar no perfil | responder |
| A1 e A2 bancada com srsRAN | montar na bancada do projeto | conferir a configuração |
| A3 captura | capturar, dissecar e preencher o perfil | confirmar o que difere na ilha |
| A4 codec | implementar e testar | — |
| A5 KPM por fatia | K2 na kpm-probe | K1 e a métrica de atraso na pilha (desenvolvimento do P4) |
| A6 TB7 | executar e registrar | acesso à ilha e operação do rádio |

#### B.3.3 Trilha B: OAI com FlexRIC

| Etapa | Entrega | Critério |
| :-- | :-- | :-- |
| B0 | Confirmar com o LACIS o ramo do OAI e do FlexRIC com fatiamento | versão e commit no perfil |
| B1 | Fatias e `xapp_slice_moni_ctrl` funcionando | cota por fatia muda a vazão |
| B2 | Ponte E42 ↔ RMR (a mesma que o xSlice e o Energy Saving originais precisam; doc 08) ou a RDL como xApp do FlexRIC | proposta da RDL vira controle de fatia do FlexRIC |
| B3 | Codec do modelo de serviço de fatia do FlexRIC | ida e volta com mensagens capturadas |
| B4 | TB7 na ilha do OAI | arbitragem com cota por fatia |

Descrição: a trilha A é mais curta para a RDL (RMR e RC padrão); a trilha B serve se a ilha do GreenRAN usar OAI.

#### B.3.4 Riscos

| Risco | Efeito | Mitigação |
| :-- | :-- | :-- |
| srsRAN Project descontinuado (passagem ao OCUDU) | versões novas podem mudar o E2 e o fatiamento | fixar versão e commit no perfil; acompanhar o OCUDU |
| Leiaute do RC diferente do NORI | o codec recusa ou codifica errado | A3 e A4 antes de qualquer campanha |
| Fatiamento do OAI fora do E2SM-RC | a RDL não entra sem ponte | trilha B só se a ilha usar OAI |
| Desenvolvimento na pilha fora do escopo da RDL | prazo depende do grupo e da ASSE | a RDL entrega o codec, a kpm-probe e os testes; a pilha fica com o grupo |

### B.4 Ordem proposta

1. **Agora:** P3 no testbed e P5 nos artigos (não mudam).
2. **P1, em paralelo:** C0 com o GT IQoS; C1 a C5 na bancada do projeto; C6 quando a ilha da UFPA estiver disponível.
3. **P4, trilha A:** A0 a A3 assim que o GERCOM ou a ilha confirmarem a pilha (são capturas e configuração); A4 a A6 depois, como entregável do grupo com a RDL.
4. **P4, trilha B:** só se a ilha do GreenRAN usar OAI.

Descrição: o P1 dá fatia real primeiro; o P4 traz a cota por fatia na RAN, que é o mesmo parâmetro dos cenários do ns-3, e por isso é o que torna comparáveis os números do testbed e da simulação.

### B.5 O que muda na evidência

- Com o P1, o testbed mede a arbitragem com fatia no núcleo; o ns-3 continua medindo a cota de PRB na RAN. Os artigos dizem qual é qual (P5).
- Com o P4 na trilha A, o testbed passa a medir o mesmo parâmetro do ns-3 (`PRB_QUOTA`), mas por fatia, enquanto o ns-3 aplica a cota como teto de RBGs da célula (`simulations/ns3/rdl-nr-common.h`). A diferença de semântica entra no relato.
- Nenhum resultado do P1 ou do P4 entra em campanha antes de o perfil do testbed fechar os campos `A_CONFIRMAR` correspondentes.

### B.6 Em aberto

- O que exatamente falta na ilha do GreenRAN: várias fatias no gNB, a cota por fatia do RC ou o KPM por fatia (varredura, §B.7).
- Qual pilha a ilha vai rodar, e em que versão.
- Se o núcleo da ilha aceita mais de um S-NSSAI com QoS próprio.
- As respostas do GT IQoS (§B.2.6).

### Fontes

- [Varredura dos testbeds do OpenRAN@Brasil](compliance/VARREDURA_TESTBEDS_OPENRAN_BRASIL.md) (Anexo IV, GT IQoS, xDevSM).
- Exemplos de configuração do Open5GS com seleção de SMF e UPF pelo S-NSSAI: [com srsRAN][s5ui-srsran] e [com UERANSIM][s5ui-snssai].
- srsRAN Project: [referência de configuração][srs-cfg], [notas de versão][srs-rel] e [documentação em PDF][srs-pdf] (E2 só com KPM e RC CONTROL Style 2; descontinuação e passagem ao OCUDU).
- RIC simplificado da SRS: [oran-sc-ric][srs-ric] e a [xApp de exemplo de cota por fatia][srs-rc].
- Detalhes da trilha A: [biblioteca E2SM-RC da SRS][srs-rcmod] (IDs da ação 6), [tutorial do Near-RT RIC do srsRAN][srs-tut] (versões, métricas KPM e limitações), [configuração do gNB com ZMQ][srs-zmq] e [discussão sobre várias fatias][srs-602].
- OAI e FlexRIC: [nSxApp (arXiv 2507.11499)][nsxapp] e [README de integração][oai-flexric].
- [xDevSM (arXiv 2602.03821)][xdevsm]: cota de PRB por fatia controlada em srsRAN e OAI pela mesma xApp.

[s5ui-srsran]: https://www.github.com/s5uishida/open5gs_5gc_srsran_sample_config
[s5ui-snssai]: https://github.com/s5uishida/open5gs_5gc_ueransim_snssai_upf_sample_config
[srs-cfg]: https://docs.srsran.com/projects/project/en/latest/user_manuals/source/config_ref.html
[srs-rel]: https://docs.srsran.com/projects/project/en/latest/general/source/5_release_notes.html
[srs-pdf]: https://docs.srsran.com/_/downloads/project/en/latest/pdf/
[srs-ric]: https://github.com/srsran/oran-sc-ric
[srs-rc]: https://github.com/srsran/oran-sc-ric/blob/main/xApps/python/simple_rc_xapp.py
[nsxapp]: https://web3.arxiv.org/pdf/2507.11499
[oai-flexric]: https://projetos.imd.ufrn.br/reginalab/sdran-openairinterface/-/blame/158dfd5f8cf0943ef34ef06a052d8077dda7f1b6/openairinterface5g/flexric_bkp/README.md
[xdevsm]: https://arxiv.org/pdf/2602.03821
[srs-rcmod]: https://github.com/srsran/oran-sc-ric/blob/main/xApps/python/lib/e2sm_rc_module.py
[srs-tut]: https://docs.srsran.com/projects/project/en/latest/tutorials/source/near-rt-ric/source/index.html
[srs-zmq]: https://github.com/srsran/oran-sc-ric/blob/main/e2-agents/srsRAN/gnb_zmq.yaml
[srs-602]: https://github.com/srsran/srsRAN_Project/discussions/602
