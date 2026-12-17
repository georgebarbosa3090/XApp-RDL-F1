# 10 — Testbed: GreenRAN, modelo de energia e fatiamento

Este documento reúne: [Parte A — Modelo de energia: instrumentação no ns-3, modelo de potência da estação base e métrica por cenário](#parte-a--modelo-de-energia-instrumentação-no-ns-3-modelo-de-potência-da-estação-base-e-métrica-por-cenário); [Parte B — Plano de fatiamento para o testbed sem slicing: P1 (fatia no núcleo) e P4 (fatiamento na pilha aberta)](#parte-b--plano-de-fatiamento-para-o-testbed-sem-slicing-p1-fatia-no-núcleo-e-p4-fatiamento-na-pilha-aberta).

Implementado em 2026-11-11, conforme a proposta GreenRAN (atividades A1.5, A1.6 e A1.7) e o relatório de adequação ([`reports/avaliacao/adequacao_f1_f2_greenran_ufpa_20261110.md`](../reports/avaliacao/adequacao_f1_f2_greenran_ufpa_20261110.md)). Autor: George Barbosa ([`AUTHORS.md`](../AUTHORS.md)).

**Estado:** testado em unidade e integrado ao pipeline real de decisão da RDL; **sem execução em RAN real**. No GreenRAN, a RANSlicer-GreenRAN é entregável da UFRGS e o EnergySaver-GreenRAN da UFPA. As versões daqui servem para integrar e testar a coordenação até as definitivas chegarem; elas usam o mesmo contrato (RMR 30000/30001 e A1).

## 1. Arquitetura

```mermaid
flowchart TD
    I["Intenção do operador<br/>(JSON ou texto; Agent-AI = UNICAMP)"] --> R["rApp RO<br/>rapps/ro.py"]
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

**Pendente:** o handover dividido por UE. A RDL aplica o `HANDOVER` da EnergySaver à célula inteira. No testbed, a RSRP das vizinhas por UE depende de o agente E2 reportá-la; sem isso, vale o destino pela carga. Testes em `tests/unit/test_energysaver_greenran_melhorias.py`.

## 4. rApp RO (A1.7)

[`rapps/ro.py`](../rapps/ro.py) é a implementação deste repositório do rApp-ResourceOptimizer da proposta GreenRAN. Nomes anteriores: `greenran_resource_optimizer.py` até 2026-12-03 e `Resource_Optimizer_GR` até 2026-12-15; hoje é **RO** (deployment `rapp-ro`). Publica três políticas no A1-PMS, com as instâncias `greenran-rdl`, `greenran-ranslicer` e `greenran-energysaver` (donos dos campos no [02 §B.5.1](02_modelo_de_decisao_h_rdl.md)).

| Regra | Efeito |
| :-- | :-- |
| período (noite × dia) | noite prioriza energia; dia prioriza SLA |
| intenção (`energy_priority`, câmeras × Mb/s, atraso, células mínimas) | alvos do RANSlicer e janela/limiares do EnergySaver |
| SLA da fatia eMBB em risco: atraso acima do limite ou vazão abaixo do alvo (`--kpi-url`/`--kpi-file`; na malha fechada, KPM do ns-3) | sobe o peso de SLA, proíbe desligar vizinhas, aumenta a margem do RANSlicer e torna o EnergySaver conservador |
| EnergySaver perdendo a arbitragem à noite sem risco de SLA (relatório da RDL) | mais peso de energia na RDL |
| conflito implícito reportado pela RDL | suspende os desligamentos |

O alvo de vazão é câmeras × Mb/s por câmera ou, se a intenção trouxer `embb_target_mbps`, esse valor. Na malha fechada, sem intenção do cenário, é 90 % da taxa oferecida pelos UEs da fatia (`sla_offer_fraction` em `closed_loop.json`), e o KPI é a média desde o ciclo anterior.

A intenção em texto passa por um analisador de palavras-chave (`parse_intent_text`). A tradução de linguagem natural (Agent-AI) é entregável da UNICAMP.

## 5. Backends do testbed: srsRAN (GERCOM) e OAI (LACIS)

Os dois laboratórios usam pilhas diferentes, e a escolha fica para depois da implantação. A RDL, a kpm-probe e as xApps não mudam entre eles; muda o perfil ([`configs/testbed_ufpa/backends/`](../configs/testbed_ufpa/backends/)).

| Perfil | Pilha | Estado |
| :-- | :-- | :-- |
| `nori_ns3.yaml` | NORI (ns-3.42 + 5G-LENA + E2 real) | verificado (G1–G5); pronto para o TB0 |
| `srsran_gercom.yaml` | srsRAN Project (gNB com agente E2 próprio) + Open5GS | 14 campos `A_CONFIRMAR` |
| `oai_lacis.yaml` | OpenAirInterface com agente E2 do FlexRIC | 15 campos `A_CONFIRMAR` |

O carregador ([`src/e2/backends/testbed_profiles.py`](../src/e2/backends/testbed_profiles.py)) fornece os nomes das métricas KPM, os IDs dos RAN Parameters e a lista de pendências. Com qualquer `A_CONFIRMAR`, o TB0 não passa, e a kpm-probe **não envia** o controle (`control_blocked`). O codec só implementa o leiaute plano do NORI (§B.3.2.4).

**Testbed sem fatiamento:** em 2026-11-12, a equipe informou que o testbed não terá suporte a fatiamento. As seis propostas estão na [varredura dos testbeds, §7](compliance/VARREDURA_TESTBEDS_OPENRAN_BRASIL.md); a recomendação é P3 (teto de PRB da célula), P1 (fatia no núcleo) e P5 (separar a evidência). P1 e P4 estão na [Parte B](#parte-b--plano-de-fatiamento-para-o-testbed-sem-slicing-p1-fatia-no-núcleo-e-p4-fatiamento-na-pilha-aberta).

**Passo a passo em cada laboratório:**

**Passo a passo em cada laboratório:**

1. Preencher o perfil com a equipe: versões e commits, endereço do E2Term, RAN Function IDs anunciados no E2 Setup, nomes das métricas KPM por fatia, Style/Action e IDs da cota de PRB, canais de potência e de desligamento. Fecha o gate TB0.
2. Subir o Near-RT RIC (O-RAN SC; a bancada usa a Release J, `scripts/deploy_ric.sh`) e ligar o agente E2 da CU/DU ao E2Term. Gates TB1–TB4: E2 Setup, subscrição e KPM.
3. Implantar a kpm-probe com `rc.backendProfile` (chart `xapp-kpm-probe`; roteiro no [04 §7.7.3](04_instalacao_e_operacao.md#773-ran-real)) e conferir RIC Control e ACK de cota de PRB (TB5–TB6).
4. Implantar a xApp RDL, a RANSlicer-GreenRAN e a EnergySaver-GreenRAN (papéis `ranslicer` e `energysaver` em `src/main.py`), o chart `ric-governance` e o registro de xApps; conferir a arbitragem entre as duas (TB7).
5. Implantar o A1-PMS (chart `a1pms`) e o rApp RO; conferir a política mudando a decisão (GR1).
6. Rodar o cenário GreenRAN pré-registrado com energia medida (GR4).

## 6. Testes

`tests/unit/test_greenran_xapps.py` (xApps, propostas no pipeline real da RDL, políticas do rApp) e `tests/unit/test_testbed_profiles.py` (perfis e IDs de RC).

---

## Parte A — Modelo de energia: instrumentação no ns-3, modelo de potência da estação base e métrica por cenário

> **Situação (2026-12-15): desenho; implementação fora do `main`.** O amostrador `RdlCellEnergySampler`, o `raw/rdl_cell_state.csv` e as métricas pelos modelos TR 38.864 e EARTH estão no ramo `modelo-energia-c17` (até `a9d342bb`, 2026-11-13). Nenhuma campanha usou o modelo, e o pré-registro 12 (§A.11) não foi registrado.
>
> O desenho detalhado, de 2026-11-12, está no histórico do git (commit `9b153425`). Decisões do autor: aprovada a correção C17.1 e o modo `UniformPowerAllocBw` na campanha de energia; o pré-registro 12 roda em malha fechada.

### A.1 Decisões

1. **O ns-3 grava grandezas do simulador** (ocupação, potência de TX, estado); o modelo de potência é aplicado depois, em Python.
2. **Modelo principal:** 3GPP TR 38.864 V18.1.0, cláusula 5.1. **Robustez:** EARTH (Auer et al., 2011). Uma conclusão só vale se o sinal de B3 − B0 for o mesmo nos dois.
3. **Potência por PSD constante** (`UniformPowerAllocBw`) na campanha de energia (§A.2.3).
4. **Métrica:** energia na janela de conflito, economia contra o B0 e energia por bit entregue.
5. **Continua modelo:** o consumo em watts e o sono real da célula. O gate GR4 do testbed mede o consumo (§A.6.2).

### A.2 Ponto de partida (conferido no código e nas execuções)

#### A.2.1 O que a execução grava hoje

`raw/rdl_kpi_timeseries.csv` só tem linhas das células que receberam pacotes na janela: uma célula ociosa não aparece, embora consuma. Não há ocupação de PRB, potência de TX nem estado da célula por janela.

#### A.2.2 Como a célula "desligada" é emulada

Com `CELL_STATE` = 0, a potência de TX vai a −30 dBm (`kSleepTxPowerDbm`). O 5G-LENA v5.1 não tem desligamento de célula: ela continua escalonando, e os UEs entram em falha de enlace e se reconectam à vizinha (achado 57a). A energia de uma célula "desligada" é, portanto, um estado do modelo, comandado pelo log de atuação.

#### A.2.3 Alocação de potência do 5G-LENA: um artefato que afeta energia e vazão

- **`UniformPowerAllocUsed`** (padrão, usado em todos os cenários): a potência total se concentra nos RBs usados.
- **`UniformPowerAllocBw`:** a potência irradiada é proporcional aos RBs usados, como numa estação real com EPRE fixa.

Consequências do padrão:

1. **Energia:** um teto de PRB não reduz a potência irradiada. Com teto de 30 % contra 100 %, o modo BW economiza 31,5 % no TR Cat. 1/Set 2 e 29,4 % no EARTH; o modo USED, 0 %.
2. **Vazão (ameaça à validade):** um teto de 30 % dá +5,2 dB por RB, como no G1 (EnergySaver) e no S12. Isso **atenua a perda de vazão que o teto causaria** numa estação com EPRE fixa.

### A.3 Instrumentação no ns-3 (`rdl-nr-common.h`)

A classe `RdlCellEnergySampler` lê os traços `SlotDataStats` e `SlotCtrlStats` do `NrGnbPhy` e `DlScheduling` e `UlScheduling` do `NrGnbMac`. Grava, em `raw/rdl_cell_state.csv`, uma linha por célula e janela, inclusive das ociosas e das desligadas: slots, REG e símbolos de dados e controle, potência de TX, slots em sono, vazamento em sono, bytes de TB e UEs conectados. Uma opção `--powerAllocation=used|bw` escolhe a alocação de potência (padrão `used`). O cabeçalho do `rdl_kpi_timeseries.csv` não muda.

**Limite:** `usedReg` soma DL e UL. Os cenários só têm tráfego de descida, e a parcela UL é gravada e testada (H13.5).

### A.4 Modelos de potência

#### A.4.1 Modelo principal: 3GPP TR 38.864 V18.1.0, cláusula 5.1

Potência relativa (Tab. 5.1-3), em u.r. (Set 1: 100 MHz, 55 dBm; Set 2: 20 MHz, 49 dBm):

| Estado | Cat. 1, Set 1 | Cat. 1, Set 2 | Cat. 2, Set 1 | Cat. 2, Set 2 |
| :-- | --: | --: | --: | --: |
| Deep sleep (P1) | 1 | 1 | 1 | 1 |
| Light sleep (P2) | 25 | 25 | 2,1 | 2,1 |
| Micro sleep (P3) | 55 | 50 | 5,5 | 5 |
| Active DL (P4) | 280 | 200 | 32 | 26 |
| Active UL (P5) | 110 | 90 | 6,5 | 5,8 |

- **Escala do DL:** P^DL = P_static + s_a·[P_dyn,ante + (s_f·s_p/η)·P_dyn,joint], com P_static = P3, A = 0,4 e η = 1.
- **Set por banda:** 20 MHz e 10 MHz usam o Set 2 (G1, S9, S12 e S15); 100 MHz, o Set 1 (G2, S10, S11 e S13).
- **Sono emulado:** consome o estado mais profundo cuja transição cabe no episódio (Cat. 1, deep sleep; Cat. 2, light sleep).
- **Subestimação conhecida:** o 5G-LENA não modela SSB e SIB como ocupação de recursos.

#### A.4.2 Modelo de robustez: EARTH (Auer et al., 2011)

P_in = N_TRX·(P0 + Δp·P_out) com a célula ativa e N_TRX·P_sleep em sono:

  | Tipo | N_TRX | P_max (W) | P0 (W) | Δp | P_sleep (W) |
  | :-- | --: | --: | --: | --: | --: |
  | Macro | 6 | 20 | 130 | 4,7 | 75 |
  | Micro | 2 | 6,3 | 56 | 2,6 | 39 |
  | Pico | 2 | 0,13 | 6,8 | 4,0 | 4,3 |

Valores conferidos na Tabela I de uma fonte secundária (arXiv:1901.10021), **a confirmar na tabela do original antes de citar números** (DOI 10.1109/MWC.2011.6056691). Cada célula simulada é um TRX de macro.

**Diferença que importa:** desligar uma célula ociosa economiza 42 % da energia dela no EARTH, 98 % no TR Cat. 1/Set 2 e 80 % no TR Cat. 2/Set 2. Comparar "desligar célula" com "limitar PRB" depende, portanto, do modelo.

### A.5 Métrica de energia e integração na análise

Por execução, na janela de conflito: energia nos três modelos (`energy_conflict_tr1`, `energy_conflict_tr2`, `energy_conflict_j`), energia por bit, ocupação de PRB, tempo em sono e vazamento. A comparação é pareada por semente, com economia = 1 − E(B3)/E(B0). Execuções sem `rdl_cell_state.csv` saem com "—".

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

Nos artigos, a energia é "estimada pelo modelo do 3GPP TR 38.864 a partir da ocupação de recursos medida no simulador", nunca "medida".

#### A.6.2 Gate GR4 (testbed, `docs/10` §6, item 6)

1. **Medidor:** potência AC em cada elemento que a decisão afeta, com registro ≥ 1 Hz, sincronizado por NTP com a xApp.
2. **Ocupação de PRB pelo E2:** conferida contra o log do escalonador antes de entrar no modelo.
3. **Calibração:** consumo ocioso, a plena carga e em 3–5 níveis de teto de PRB, com parâmetros fixados por sha256.
4. **Critério**, em execuções fora do ajuste: energia prevista dentro de ±10 % da medida em ≥ 90 % das janelas, e o mesmo sinal de B3 − B0 em ≥ 4 de 5 pares.
5. **Limite:** num testbed com SDR, a RU tem consumo quase estático. O GR4 valida a cadeia e o sinal das decisões naquele equipamento, não os watts de uma macro.

### A.7 Convivência com a malha fechada

O `RdlCellEnergySampler` é a única fonte de ocupação, e `RdlActuation::IsSleeping`, a única do estado da célula. Os contadores são cumulativos, e a janela do CSV (0,1 s) não interfere na do KPM (0,2 s).

### A.8 Lista de correções (divergências achadas ao escrever este desenho)

| # | Onde | Divergência | Proposta |
| :-: | :-- | :-- | :-- |
| C17.1 | `src/core/reasoning.py` (`P_SLEEP_W = 4.3`, com `P0_W = 130.0` e `DELTA_P = 4.7`) | 4,3 W é o P_sleep da **pico** no EARTH; 130 W e 4,7 são da **macro**, cujo P_sleep é 75 W. Assim, s_energia(`CELL_STATE` = 0) = 1 − 4,3/130 = 0,967, em vez de 1 − 75/130 = 0,423. O sono pesa mais do que o próprio modelo citado indica. `N_TRX = 4` difere do 6 da macro (sem efeito, porque o escore é normalizado) | corrigir para o par coerente (macro) ou derivar do modelo do TR. Muda decisões do EEVS (G2, S9, S13): conferir no cronograma, sem ns-3, e pré-registrar antes de qualquer campanha |
| C17.2 | docstring de `Reasoning` | promete "Capacidade de Shannon com SINR real" e "Fila M/G/1 com curva sigmoide"; o código usa tabelas fixas (s_vazão = v/100, s_SLA por faixa de prioridade). O `docs/02` §4 descreve o código corretamente | corrigir a docstring |
| C17.3 | `rdl_kpi_timeseries.csv` (`RdlKpiSampler::Flush`) | só escreve células com pacotes na janela | documentar no `docs/03` e no cabeçalho; análises por célula não podem supor todas as células presentes |
| C17.4 | `rdl-nr-common.h` e `docs/03` | o modo de alocação de potência (`UniformPowerAllocUsed`, padrão) não está documentado; ele concentra a potência nos RBs usados (+5,2 dB por RB com teto de 30 %) | documentar; tratar como ameaça à validade nos artigos que usam teto de PRB no ns-3 (G1, S12) até a H13.6 quantificar |
| C17.5 | artigo SBRC, Limitações | "energia aproximada por PRBs ativos e células ligadas" | depois do pré-registro 12, trocar pelo texto da seção 6.1 e manter "não medida" até o GR4 |
| C17.6 | Fase 2 (`artigos/scripts/insights_complemento.py`, linha 9: `energy_ratio = min(100, teto_crit + teto_embb)/100`) | o "PRB ativo" da RDL-N2 é a soma dos tetos, não a ocupação | no artigo da Fase 2, chamar de "soma dos tetos de PRB (proxy)" |

### A.9 Referências

3GPP TR 38.864 V18.1.0 (2023-03), "Study on network energy savings for NR (Release 18)"; e G. Auer et al., "How Much Energy Is Needed to Run a Wireless Network?", IEEE Wireless Communications, v. 18, n. 5, p. 40–49, 2011. As entradas BibTeX estão no histórico do git.

### A.10 Etapas

Integrar o ramo `modelo-energia-c17`, provar que a instrumentação é neutra (H13.0), rodar o piloto, registrar o pré-registro 12 e só então a campanha.

### A.11 Rascunho do pré-registro 12 (não registrado)

Previa G1, G2, S9, S10, S12, S13 e S15 × B0–B3 × sementes 13001–13005 no modo `bw`, mais o G1 em `used` (160 execuções). Comparava o sinal de B3 − B0 nos modelos TR Cat. 1, TR Cat. 2 e EARTH (H13.3) e quantificava o artefato da alocação de potência no G1 (H13.6). Hipóteses, critérios e comandos estão no texto original; precisam ser reescritos para malha fechada antes de qualquer registro.

---

## Parte B — Plano de fatiamento para o testbed sem slicing: P1 (fatia no núcleo) e P4 (fatiamento na pilha aberta)

**Estado:** proposta, 2026-11-24; nada foi implementado. Detalha as propostas P1 e P4 da [varredura dos testbeds, §B.7](compliance/VARREDURA_TESTBEDS_OPENRAN_BRASIL.md).

### B.1 Onde P1 e P4 entram

A arbitragem da RDL não depende de fatiamento: a cota de PRB por fatia (`PRB_QUOTA`) é um dos parâmetros controlados (`src/e2/rc/control_parameter.py`). A falta de fatiamento no testbed afeta o papel do xSlice (hoje a qSlice), o RANSlicer-GreenRAN, os cenários com cota por fatia (S0, S1, S2, S6, S7, S8, S12, S14 e G1) e o gate TB7.

| Proposta | O que preserva | Prazo | Quem faz |
| :-- | :-- | :-- | :-- |
| P3 (teto de PRB da célula) | o conflito de PRB, sem fatias | imediato | RDL |
| **P1 (fatia no núcleo)** | o RANSlicer com fatia real, decidida pela xApp ou pela rApp e aplicada no 5GC | médio | RDL com o GT IQoS (UFPA) |
| **P4 (fatiamento na pilha aberta)** | a cota de PRB por fatia via E2SM-RC, como na norma | longo | grupo do GreenRAN e parceiros (entregáveis de código de fatiamento com a ASSE) |
| P5 (separar a evidência) | regra de relato: o que foi medido no ns-3 e o que foi medido no testbed | sempre | artigos |

P1 e P4 não competem. O P1 dá fatia real logo, com troca lenta; o P4 dá a cota de PRB por fatia na RAN, que é o que a RDL arbitra, mas depende de desenvolvimento na pilha.

### B.2 P1: fatia no núcleo (5GC)

Cada fatia é um S-NSSAI no núcleo, com SMF e UPF próprios e limite por fatia. É o caminho que o GT IQoS da UFPA já percorreu ([varredura, §B.3](compliance/VARREDURA_TESTBEDS_OPENRAN_BRASIL.md)). Para a RDL, o que é novo é o **atuador do núcleo** (adaptador entre a RDL e o provisionamento do Open5GS, [exemplo com srsRAN][s5ui-srsran] e [com UERANSIM][s5ui-snssai]) e os parâmetros `SLICE_ASSIGN` (param_id 7) e `SLICE_AMBR` (param_id 8), sem capacidade padrão. A troca de fatia fica fora da janela de 200 ms: só é confirmada quando o núcleo responde.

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

Um trabalho externo já controlou a cota de PRB por fatia em srsRAN e em OAI com a mesma xApp ([xDevSM][xdevsm]).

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

##### B.3.2.1 Ponto de partida

O codec (`src/e2/v3/codec.py`) já codifica a cota de PRB por fatia do E2SM-RC v03.01. A diferença para o srsRAN está na árvore de RAN Parameters e no UE do cabeçalho:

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

A captura (A3) é que fixa a árvore. **Licença:** o `oran-sc-ric` da SRS é AGPL-3.0; entra só como ferramenta externa de captura, sem copiar trecho para a RDL (Apache-2.0).

##### B.3.2.2 Bancada da captura (A1 e A2)

srsRAN Project ou OCUDU com ZMQ, duas fatias em `cell_cfg.slicing` ([referência de configuração][srs-cfg]; [exemplo com ZMQ][srs-zmq]), um srsUE por fatia, Open5GS com os dois S-NSSAI ([sem a fatia no núcleo, o UE não entra na fatia 2][srs-602]), RIC Release J e captura com `tcpdump` e `tshark`.

##### B.3.2.3 A3: captura e fixação do perfil

Da captura saem os campos de RC e KPM do perfil `configs/testbed_ufpa/backends/srsran_gercom.yaml` e os arquivos de referência dos testes do codec.

**Perguntas que a captura precisa responder:**
1. A cota vale para a fatia inteira ou só para o UE do cabeçalho? A xApp de exemplo manda o F1AP ID de um UE. Se a cota for por fatia, a RDL envia o UE nominal, como no NORI. Se for por UE, o `PRB_QUOTA` da RDL vira uma ação por UE da fatia, e a percepção precisa saber disso.
2. Como a cota do RC se combina com o `sched_cfg` estático da configuração: substitui, limita ou soma?
3. A razão dedicada (13) reserva PRBs mesmo sem tráfego? A xApp de exemplo usa 100 por padrão. A convenção da RDL (`PRB_QUOTA` = teto da eMBB) precisa de uma regra de tradução fixada aqui (§B.3.2.4).
4. O gNB anuncia a ação 6 no E2 Setup? Se não anunciar, a RDL não despacha (registro de capacidades em modo estrito, `src/e2/rc/capability_registry.py`).

**Saída:** os PCAPs com sha256 em `experiments/` (fora do git, como as demais evidências brutas), o perfil sem `A_CONFIRMAR` nos campos de RC e KPM e uma nota em `docs/compliance/` com a dissecação. Fecha os gates TB0 a TB4 na bancada e prepara TB5 e TB6.

##### B.3.2.4 A4: extensão do codec

O leiaute (`nori_flat` ou `oran_nested`), os IDs, o tipo de UE do cabeçalho e a tradução da convenção (`PRB_QUOTA` = teto da eMBB) vêm do perfil, conferidos contra o E2 Setup. Sem coincidência, o despacho é recusado. **Critério:** para a mesma entrada, o codec gera os mesmos bytes que a xApp da SRS; o leiaute do NORI continua byte a byte igual; e o RIC Control da kpm-probe muda a vazão da fatia (TB5 e TB6).

##### B.3.2.5 A5: KPM por fatia

O srsRAN declara REPORT Styles 1 a 5 e período mínimo de 1 s, sem métrica com rótulo de fatia ([tutorial][srs-tut], de 2024):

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

kpm-probe e RDL com o perfil completo, RANSlicer-GreenRAN e EnergySaver-GreenRAN como proponentes, conflito direto de `PRB_QUOTA` na mesma fatia e cadeia completa registrada (`verificar_cadeia.py`). Primeiro na bancada, depois na ilha. A RDL entrega a captura, o codec, a kpm-probe e os testes; a pilha e o rádio ficam com o GERCOM e o grupo do GreenRAN.

#### B.3.3 Trilha B: OAI com FlexRIC

| Etapa | Entrega | Critério |
| :-- | :-- | :-- |
| B0 | Confirmar com o LACIS o ramo do OAI e do FlexRIC com fatiamento | versão e commit no perfil |
| B1 | Fatias e `xapp_slice_moni_ctrl` funcionando | cota por fatia muda a vazão |
| B2 | Ponte E42 ↔ RMR (a mesma que o xSlice e o Energy Saving originais precisam; doc 08) ou a RDL como xApp do FlexRIC | proposta da RDL vira controle de fatia do FlexRIC |
| B3 | Codec do modelo de serviço de fatia do FlexRIC | ida e volta com mensagens capturadas |
| B4 | TB7 na ilha do OAI | arbitragem com cota por fatia |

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

- **P1:** o testbed mede a arbitragem com fatia no núcleo; o ns-3 continua medindo a cota de PRB na RAN.
- **P4, trilha A:** o testbed mede o mesmo parâmetro, mas por fatia, enquanto o ns-3 aplica a cota como teto da célula.
- Nenhum resultado entra em campanha antes de o perfil fechar os campos `A_CONFIRMAR`.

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
