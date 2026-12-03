# 22 — Avaliação do NORI para S0–S15 e da compatibilidade com o O-RAN SC (KPM, RC, CCC, xApps e rApps)

Avaliação de 2026-12-03, feita sobre o código compilado na bancada (NORI `8a30867` com os patches 0001–0004, árvore conferida por `scripts/conferir_patches_nori.sh`), o catálogo `simulations/ns3/conflicts/catalog.json`, o código das xApps, dos rApps e da RDL (`bancada/sdl`, `cd7dbbe`) e a evidência da campanha de 2026-12-02. Não houve execução nova: o cluster estava parado (o WSL reiniciou durante a noite).

**Fase 2 da campanha de 2026-12-02: concluída.** As 45 execuções `nori_S{0..8}_B3_seed950{1..5}` e as 10 `nori_S8_B3_xapps_seed96{01..10}` estão na bancada, certificadas em `reports/certification/certificate_20261202T194028Z.md`. O fim foi às 16:40 (`fim da campanha` no log). Os monitores e o processo que mantinha o WSL aberto foram encerrados com a sessão, depois do fim.

## 1. Veredito

| Pergunta | Resposta curta |
| :-- | :-- |
| O NORI atual cobre S0–S15? | **Não por inteiro.** O programa em uso (`nori-rc-slicing-flowmon`, 1 gNB, 2 UEs) só serve o S8 em malha fechada e a cadeia E2 de S0–S8 com propostas do catálogo. O exemplo multicélula do patch 0003 (`nori-rdl-multicell`) tem os controles de todos os cenários, mas nunca rodou pelo RIC, e o KPM não traz as medidas de que várias xApps dependem (atraso, RSRP e vizinhas, energia). |
| É compatível com o O-RAN SC? | **No transporte, sim; nos modelos de serviço, em parte.** E2AP v03.01 com o E2Term do Release J funciona (certificado, tshark de acordo). O E2SM-KPM v03.00 usa nomes 3GPP e estilos padrão, mas faltam medidas e há uma medida própria. O E2SM-RC tem dois desvios que impedem uma xApp do O-RAN SC de controlar o NORI sem adaptação (§4.3). |
| As métricas de operação das xApps seguem o O-RAN SC? | **Não.** A bancada mede a cadeia pelo PCAP e pelos eventos (melhor que o O-RAN SC para auditoria), mas não expõe as métricas do xApp framework (Prometheus em `/ric/v1/metrics`), e a kpm-probe nem carrega o `prometheus_client`. |
| E os rApps? | A1 pelo A1-PMS v2 do O-RAN SC: **conforme**. Dados: **fora do padrão** (leem a RDL por REST, sem O1/VES nem DME/R1) e o GreenRAN está implantado **sem fonte de KPI**, então o modo "SLA em risco" nunca é ativado. |

## 2. O que o NORI entrega hoje

### 2.1 E2SM-KPM v03.00 (OID `1.3.6.1.4.1.53148.1.3.2.2`, o mesmo do O-RAN SC)

- **Gatilho:** estilo 1, periódico (`E2Periodicity`, 1 s na bancada).
- **Estilo 1, formato 1 (nó):** `DRB.PdcpSduVolumeDL`, `RRU.PrbUsedDl`, `RRU.PrbAvailDl/Ul`, `TB.TotNbrDlInitial` (+ Qpsk, 16Qam, 64Qam), `TB.ErrTotalNbrDl.1`, `QosFlow.PdcpPduVolumeDL_Filter`, `DRB.MeanActiveUeDl`, `RRC.ConnMean`, `CARR.PDSCHMCSDist.Bin1–6`, `L1M.RS-SINR.Bin34–127`, `DRB.BufferSize.Qos`.
- **Estilo 4, formato 3 (por UE):** `DRB.UEThpDl` (corrigido pelo patch 0002: antes saía sempre 0), `QosFlow.PdcpPduVolumeDL_Filter`, `TB.*`, `RRU.PrbUsedDl`, `CARR.PDSCHMCSDist.*`, `L1M.RS-SINR.Bin*`, `DRB.BufferSize.Qos`, `DRB.NetworkSlicing.SST`, `HO.SrcCellQual.RS-SINR`, `DRB.EstabSucc.5QI`.

Problemas no KPM:

| Problema | Onde | Efeito |
| :-- | :-- | :-- |
| sem atraso (`DRB.RlcSduDelayDl`, `DRB.PdcpSduDelayDl`, `DRB.AirIfDelayDl`) | não implementado | xSlice, qSlice e RANSlicer não disparam pela regra de atraso; URLLC sem medida de SLA |
| sem RSRP/RSRQ da servidora e das vizinhas (`RF.serving.*`, medidas L3 de vizinhança) | só `HO.SrcCellQual.RS-SINR`, da servidora, em índice 3GPP | Load Balancer, Traffic Steering (próprio e o do O-RAN SC via QP), MRO, CCO e o AD/QP originais ficam sem entrada |
| `RRU.PrbAvailDl/Ul` fixo em 139 (`// TODO: make configurable`) | `E2-interface.cc` | errado para 10 e 50 MHz (S12, S14) e numerologias diferentes: carga e cota mal calculadas |
| `DRB.BufferSize.Qos` por UE sempre 0 (`// TODO: implement RLC buffer`) | `E2-interface.cc` | sem indicador de fila por UE |
| sem energia (`PEE.AvgPower`, `PEE.Energy`) | não implementado | EnergySaver e rApp GreenRAN sem consumo medido |
| fatia por medida própria `DRB.NetworkSlicing.SST` | `kpm-function-description.cc` | não é 3GPP TS 28.552; o KPM v3 prevê rótulo `sNSSAI` na medida (`RRU.PrbUsedDl.SNSSAI`, `DRB.UEThpDl.SNSSAI`) |
| sem posição do UE | — | o AD original usa x, y |
| só gatilho periódico | estilo 1 | sem relatórios por evento ou condição (estilos 2, 3 e 5) |

### 2.2 E2SM-RC v03.01 (OID `1.3.6.1.4.1.53148.1.3.2.3`)

| Controle | Estilo e ação anunciados | Situação |
| :-- | :-- | :-- |
| Cota de PRB por fatia | estilo **1** ("Radio Bearer Control"), ação 6 "Slice-level PRB quota" | **desvio:** na especificação E2SM-RC a ação 6 "Slice-level PRB quota" pertence ao estilo **2** ("Radio Resource Allocation Control") |
| Handover | estilo 3, ação 1 "Handover Control" | conforme |
| Offset A3 | estilo 3, ação 65001 | extensão própria |
| Peso do escalonador | estilo 2, ação 65002 | extensão própria |

**Desvio principal:** o NORI escolhe o tipo de controle pelo `ricRequestorID` (`RAN_SLICING = 1003`, `RDL_HANDOVER = 1004`, `RDL_A3_OFFSET = 1005`, `RDL_SCHEDULER_WEIGHT = 1006`, além dos 1001 e 1002 herdados) e só depois confere o estilo e a ação do cabeçalho E2SM-RC. Pela O-RAN, o `ricRequestorID` identifica quem pede, e o tipo de controle vem do estilo e da ação. Uma xApp do O-RAN SC que mande "estilo 2, ação 6" com outro requestor não tem a cota aplicada.

Além disso, a cota de PRB (`--scheduler=rl`) e o peso do escalonador (`--scheduler=pf`) exigem escalonadores diferentes e não convivem na mesma execução.

### 2.3 E2SM-CCC (JSON, OID `1.3.6.1.4.1.53148.1.6.2.4`)

- **Controles:** potência (`O-NrCellDu`) e estado administrativo (LOCKED/UNLOCKED). O "desligamento" é emulado com a potência a −30 dBm, porque o 5G-LENA não desliga a célula.
- **Desvio:** a indicação reporta sempre `operationalState: ENABLED` e `cellState: ACTIVE`, mesmo com a célula em LOCKED. Um consumidor que leia o estado pelo CCC não vê a célula dormindo.

### 2.4 Topologia

- **Programa em uso:** 1 gNB, 2 UEs (eMBB e URLLC), sem mobilidade, só a cota de PRB atuável.
- **`nori-rdl-multicell` (patch 0003):** porte do `scenario_rdl_multicell` do ns-3.48 para o ns-3.42 com os mesmos argumentos do catálogo (`--gnbs`, `--ueGroups` com mobilidade, `--channel`, `--bandwidth`, `--txPowerDbm`, `--scheduler`, `--handoverAlgo`). Cada gNB vira um nó E2. **Compilado, nunca executado pelo RIC.**

## 3. Cenários S0–S15 × NORI

Legenda: **pronto** = roda hoje pelo RIC com a cadeia validada; **multicélula** = os controles existem no `nori-rdl-multicell`, falta portar e validar; **bloqueado** = falta medida no KPM ou recurso no NORI para o cenário ter sentido em malha fechada.

| Cenário | Requisitos (catálogo) | Controles | Situação no NORI | O que falta |
| :-- | :-- | :-- | :-- | :-- |
| S0 | 2 gNBs, 30 UEs; PRB + potência em células diferentes | PRB, TX_POWER | catálogo: **pronto** (5/5, 1 gNB); topologia real: multicélula | descrever a topologia nos argumentos do multicélula |
| S1 | 1 gNB, 20 UEs; conflito direto de PRB | PRB | **pronto** (catálogo 5/5) | malha fechada: o gatilho de atraso da xSlice exige `DRB.RlcSduDelayDl` |
| S2 | macro + small cell; reserva de PRB × handover | PRB, HANDOVER | catálogo: decisão completa, só a cota chega; handover: multicélula | atraso (xSlice) e RSRP de vizinhas (TS) para a malha fechada |
| S3 | 2 gNBs, 50 MHz; potência × potência | TX_POWER (CCC) | catálogo: decidido, **não atuável** no programa atual | multicélula com CCC; `PrbAvail` correto a 50 MHz |
| S4 | 2 gNBs, 40 UEs; handover para célula em economia | HANDOVER, TX_POWER | multicélula | RSRP de vizinhas (TS); estado CCC real |
| S5 | 2 gNBs, 24 UEs; ping-pong TS × LB | HANDOVER | multicélula; **bloqueado** em malha fechada | RSRP de vizinhas (o LB decide pela diferença de RSRP) |
| S6 | 4 gNBs; 8 propostas de 5 xApps | PRB, TX_POWER | catálogo: **pronto** (5/5, só PRB); completo: multicélula | RSRP e SINR em dB para LB e Beamformer |
| S7 | xApp rogue fora dos limites | PRB, TX_POWER | **pronto** (Safety Guard: 10/10 recusadas) | nada para a barreira; potência atuável só no multicélula |
| S8 | NORI, 300 Mb/s, teto eMBB × URLLC | PRB | **pronto** (catálogo 5/5 e malha fechada 12/12) | atraso para a xSlice e o qSlice protegerem a URLLC pelo SLA |
| S9 | NTN rural, LEO a 600 km; estado de célula + handover | CELL_STATE, HANDOVER | multicélula, **a verificar** | canal NTN-Rural no ns-3.42/5G-LENA do NORI (não testado); estado CCC real; RSRP |
| S10 | gNB em UAV a 100 m; potência + handover | TX_POWER, HANDOVER | multicélula | RSRP de vizinhas |
| S11 | V2X a 120 km/h; ping-pong | HANDOVER (A3/MRO) | multicélula | RSRP de vizinhas; estatísticas de handover para o MRO (`HO.ExeAtt`, `HO.ExeSucc`, falhas) |
| S12 | fábrica IIoT, InH, 10 MHz; PRB direto | PRB | multicélula; **bloqueado** pela medida | `PrbAvail` fixo em 139 (errado a 10 MHz); atraso para a xSlice |
| S13 | desastre: gNB falha + handover + economia | CELL_STATE, HANDOVER | multicélula | estado CCC real; RSRP |
| S14 | ISAC, UMi, 50 MHz; PRB direto | PRB | multicélula; **bloqueado** pela medida | `PrbAvail` correto a 50 MHz |
| S15 | NTN com xApp rogue (handover para célula inexistente, 90 dBm) | HANDOVER, PRB, TX_POWER | multicélula, **a verificar** (NTN) | canal NTN; a barreira já recusa o destino inexistente e a potência |

**Resumo:** prontos pelo RIC hoje: S1, S7 e S8 por inteiro; S0, S2, S6 com a cota de PRB (catálogo). Com o multicélula e as correções de medida, todos têm os controles necessários. O que trava a malha fechada na maioria é o KPM, não o RC.

## 4. Compatibilidade com o O-RAN SC

### 4.1 E2AP

Conforme. E2 Setup, subscrição pelo SubMgr, Indication, RIC Control, ACK e Failure pelo E2Term do Release J. Na campanha: 1026–1034 mensagens por execução com o tshark de acordo em todas; 258 Controls e 258 ACKs, todos pela subscrição da própria xApp, depois da correção do `ricInstanceID` e do patch do RtMgr.

### 4.2 E2SM-KPM

OID, estilos 1 e 4, formatos 1 e 3 e nomes 3GPP: compatíveis com o KPIMON-go e com as xApps do O-RAN SC no transporte. Para o conteúdo, faltam as medidas de §2.1. O conjunto que AD, QP e TS do O-RAN SC esperam (o do conjunto de dados Viavi: `RF.serving.RSRP/RSRQ/RSSINR`, vizinhas, posição) não existe no NORI. Por isso a bancada emula o AD e o QP no adaptador (docs/12, decisão D3).

### 4.3 E2SM-RC

- **Cota de PRB no estilo 1, ação 6:** deve ir para o estilo 2, ação 6, mantendo o estilo 1 como compatibilidade enquanto a RDL migra.
- **Despacho pelo `ricRequestorID`:** deve passar a usar estilo e ação, com o requestor só para correlação. É o que permite a uma xApp do O-RAN SC, ou à RC xApp (`ric-app-rc`, que manda o handover em estilo 3, ação 1), controlar o NORI.
- **Ações 65001 e 65002:** extensões legítimas, mas proprietárias. Para interoperar, o offset A3 cabe na ação de parâmetros de mobilidade do estilo 3, e o peso do escalonador num parâmetro do estilo 2, se houver equivalente na versão do E2SM-RC usada.
- **RAN Function Description:** já lista os estilos 1, 2 e 3 com as ações. Uma xApp que leia a descrição no E2 Setup acha o que existe.

### 4.4 E2SM-CCC

Formato JSON e objeto `O-NrCellDu` alinhados. O estado reportado precisa refletir o LOCKED, e o desligamento real (ou um estado "sleep" explícito) precisa ser distinguido da potência baixa.

## 5. Métricas de operação das xApps

| Métrica | O-RAN SC | Bancada |
| :-- | :-- | :-- |
| Contadores da xApp (mensagens RMR, erros, decisões) | xApp framework exporta Prometheus em `/ric/v1/metrics`, coletado pela plataforma | **ausente**: a kpm-probe registra "prometheus_client indisponível"; os eventos ficam em JSONL |
| Saúde e prontidão | `/ric/v1/health/alive` e `/ready` | presente na kpm-probe |
| Sucesso do RIC Control | contagem de ACK/Failure | medido por Control, correlacionado (258/258 ACK, 0 Failure) |
| Latência Control → ACK | não padronizada | medida: mediana 1,73 ms |
| Percepção → ação na RAN | não padronizada | medida no PCAP: mediana 8,6 ms |
| Tempo de decisão | não padronizado | medido: mediana 0,93 ms |
| Efeito na RAN | não padronizado | regras v5/v6 e leitura por Control |

A bancada mede mais e melhor que o O-RAN SC para auditoria da cadeia, mas não expõe as métricas no formato que a plataforma do O-RAN SC coleta (Prometheus/VES). Para interoperar com ferramentas do SMO, a kpm-probe, as proponentes e a RDL devem exportar os contadores do xApp framework e as métricas próprias em Prometheus.

## 6. rApps

| Item | O-RAN SC | Bancada | Situação |
| :-- | :-- | :-- | :-- |
| Políticas | A1-PMS (`/a1-policy/v2`) → A1 Mediator → xApp | igual | **conforme** |
| Dados de entrada | O1 (PM/VES) e DME/ICS (R1) | REST da RDL (`/governance`, `/kg`) e, no GreenRAN, um `--kpi-url` ou `--kpi-file` | **fora do padrão** |
| Fonte de KPI do GreenRAN | — | **nenhuma configurada** (os charts e scripts não passam `--kpi-url`) | o modo "SLA em risco" (SLA 0,75, que protegeria a URLLC no S8) nunca é ativado |
| Resiliência | — | sem tratamento do 503: caem em CrashLoopBackOff no modo catálogo | corrigir |
| Ciclo de vida | rApp Manager | Deployments do Helm | aceitável para a bancada |

## 7. Plano de atualização priorizado

| Prioridade | Mudança | Onde | Desbloqueia |
| :-- | :-- | :-- | :-- |
| P0 | KPM: atraso por UE e por fatia (`DRB.RlcSduDelayDl`, ou `DRB.PdcpSduDelayDl`) a partir do RLC/PDCP do 5G-LENA | patch 0005 no NORI | malha fechada de S1, S2, S8 e S12 (xSlice, qSlice, RANSlicer) |
| P0 | KPM: RSRP/RSRQ/SINR da servidora e das vizinhas por UE (medidas L3 que o 5G-LENA já calcula para o handover) | patch 0005 | TS, LB, MRO, CCO, AD/QP originais; S2, S4, S5, S9–S11, S13 |
| P0 | `RRU.PrbAvail*` pelo número real de RBs da portadora | patch 0005 | S12, S14 e qualquer largura diferente de 20 MHz |
| P0 | Fonte de KPI do rApp GreenRAN (`--kpi-url` apontando para um resumo do KPM) | chart dos rApps | modo "SLA em risco" e proteção da URLLC pela política |
| P1 | RC: despacho por estilo e ação; cota de PRB no estilo 2, ação 6 | patch 0006 no NORI + codec da RDL | interoperar com xApps e RC xApp do O-RAN SC |
| P1 | CCC: estado reportado real (LOCKED/sono) | patch 0006 | S9, S13, G2; leitura de estado por rApps |
| P1 | Rodar o `nori-rdl-multicell` pelo RIC (script de execução, várias subscrições, `bancada_ordem`) e portar S0–S7 para os argumentos dele | scripts + catálogo | malha fechada em S0–S15 |
| P1 | rApps tolerantes a 503; governança exposta também no modo catálogo | rApps + kpm-probe | campanhas em catálogo sem rApps caídos |
| P2 | Métricas Prometheus nas xApps (`prometheus_client` na kpm-probe e proponentes) | charts | coleta pela plataforma do O-RAN SC |
| P2 | Energia (`PEE.AvgPower`) pelo modelo de consumo; fatia por rótulo `sNSSAI` no lugar de `DRB.NetworkSlicing.SST` | patch 0005 | EnergySaver e conformidade 3GPP |
| P2 | Verificar o canal NTN-Rural no ns-3.42/5G-LENA do NORI | teste curto | S9, S15 |
| P2 | Medidas de handover (`HO.ExeAtt`, `HO.ExeSucc`, falhas) | patch 0005 | MRO (S11) |

Cada patch novo entra no chart `nori-ns3`, com o sha256 no `versions.lock`, e é detectado pelo entrypoint (achado 82). O R6 do certificador recusa patch fora do lock.
