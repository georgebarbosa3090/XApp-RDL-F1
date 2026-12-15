# 09 — Bancada NORI: cobertura de S0–S15, O-RAN SC e patches

Este documento reúne: [Parte A — Relatório técnico dos patches do NORI (ns-3.42 + 5G-LENA + e2sim)](#parte-a--relatório-técnico-dos-patches-do-nori-ns-342--5g-lena--e2sim).

Avaliação de 2026-12-03, feita sobre o código compilado na bancada (NORI `8a30867` com os patches 0001–0004), o catálogo, o código das xApps, dos rApps e da RDL e a evidência da campanha de 2026-12-02. As 55 execuções dessa campanha estão certificadas em `reports/certification/certificate_20261202T194028Z.md`.

> Texto resumido em 2026-12-15; a versão completa está no histórico do git (commit `9b153425`).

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

OID, estilos 1 e 4, formatos 1 e 3 e nomes 3GPP: compatíveis com o KPIMON-go e com as xApps do O-RAN SC no transporte. Para o conteúdo, faltam as medidas de §2.1. O conjunto que AD, QP e TS do O-RAN SC esperam (o do conjunto de dados Viavi: `RF.serving.RSRP/RSRQ/RSSINR`, vizinhas, posição) não existe no NORI. Por isso a bancada emula o AD e o QP no adaptador (docs/08, decisão D3).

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

---

## Parte A — Relatório técnico dos patches do NORI (ns-3.42 + 5G-LENA + e2sim)

Base: NORI `8a30867` (ns-3.42, 5G-LENA, e2sim). Os patches ficam em [`deploy/helm/nori-ns3/files/patches`](../deploy/helm/nori-ns3/files/patches), com o sha256 em [`reproducibility/versions.lock`](../reproducibility/versions.lock) (`nori_patches`). O entrypoint do chart os aplica em ordem, com detecção cumulativa; um patch fora do lock reprova a regra R6. Cada número abaixo vem de uma execução identificada, decodificada do PCAP da interface E2.

| Patch | Assunto | Estado |
|---|---|---|
| 0001 `rc-control-ack` | RICcontrolAcknowledge para o Control E2SM-RC de cotas de PRB | aplicado |
| 0002 `rdl-controles-e2` | handover, A3, peso do escalonador (RC) e estado/potência da célula (CCC), com ACK ou Failure | aplicado |
| 0003 `rdl-cenarios-multicelula` | exemplo `nori-rdl-multicell` (um nó E2 por gNB) | aplicado |
| 0004 `rdl-control-no-tempo-simulado` | trabalho da thread do E2 executado no tempo simulado (achado 73) | aplicado |
| 0005 `rdl-medidas-kpm` | medidas do KPM para as xApps em malha fechada (este documento, §A.5) | validado na área de desenvolvimento (9707, §A.5.5); S8 oficial depende do `helm upgrade` do chart |

---

### A.5 Patch 0005 — medidas do KPM para as xApps em malha fechada

#### A.5.1 Problema

O KPM do NORI não sustentava as xApps em malha fechada: não reportava atraso por UE, RSRP, RSRQ nem potência; a fila por UE saía fixa em 0; e o número de PRBs estava fixo em 139, sem relação com a BWP.

#### A.5.2 Linha de base: primeira versão do 0005 (execução `nori_S8_B3_p5_seed9701`)

S8 em malha fechada, 40 s simulados, 2 UEs, 300 Mb/s por UE, 960 Indications decodificadas sem falha. Três medidas saíram impossíveis ou sem informação: RSRP de −247 dBm, atraso constante de 1,56 ms e fila de centenas de MB. A vazão saiu cerca de 12 vezes menor que a do FlowMonitor. Já `RRU.PrbAvailDl` deu 266: o valor fixo antigo (139) subestimava a portadora em 48 %.

#### A.5.3 Diagnóstico (lido no código do 5G-LENA, `contrib/nr/model`)

##### A.5.3.1 RSRP de −247 dBm

O trace `ReportUeMeasurements` usa a PSD do PSS de controle, que não passa pelo modelo de propagação do canal; o RSRQ dele é sempre 0. **Decisão:** calcular pela definição do 3GPP TS 38.215, com o modelo de propagação do próprio canal:

- RSRP da célula *c* (dBm por RE) = P_tx,c − 10·log10(12·N_RB,c) − L(c, UE);
- RSSI = Σ_c P_RE,c · 12 · N_RB (carga plena) + ruído k·T·Δf·12·N_RB·NF_UE;
- RSRQ = N_RB · RSRP_servidora / RSSI (dB).

**Descartados:** corrigir o PHY do UE (os patches só tocam `contrib/nori`) e derivar o RSRP da SINR L3 (que já inclui interferência). **Limitação:** o RSRP calculado não inclui o ganho de feixe nem o desvanecimento rápido; equivale a um RSRP filtrado em L3.

##### A.5.3.2 Atraso constante de 1,56 ms

No RLC UM, o carimbo de tempo é posto ao montar a PDU para o MAC, e não na chegada do SDU. O trace mede só MAC, HARQ e ar, sem a espera na fila, que é a parte que muda com a carga e com as cotas.

##### A.5.3.3 "Backlog" de centenas de MB

O RLC UM tem `MaxTxBufferSize` = 10 KB e descarta quase tudo o que excede. A estimativa "enviado pelo PDCP − recebido pelo RLC do UE" somava os descartes como se fossem fila.

##### A.5.3.4 Vazão do KPM 12 vezes menor que a do FlowMonitor

No patch 0002, a vazão por UE era o volume desde o último relatório dividido pela periodicidade nominal (1 s). Com 12 subscrições ativas, cada relatório cobria cerca de 1/12 s. **Correção:** dividir pela duração real da janela.

**Implicação:** decisões que usaram `DRB.UEThpDl` absoluto do NORI com várias xApps assinando viram uma vazão subestimada na proporção do número de subscrições. Razões entre fatias ou UEs não foram afetadas.

**Observação (5G-LENA):** com `m_enablePdcpDiscarding` ligado, o `TxDrop` dispara, mas o pacote continua armazenado. Esse modo não é usado no projeto.

#### A.5.4 Método adotado na segunda versão do 0005

A fila de transmissão do RLC de cada DRB é reconstruída pelos traces, sem mexer em `contrib/nr`:

| Evento | Trace | Efeito na fila *Q* |
|---|---|---|
| SDU entra no RLC | `TxPDU` do `NrPdcp` do DRB | Q += tamanho |
| SDU descartado (buffer cheio) | `TxDrop` do `NrRlc` | Q −= tamanho |
| PDU sai para o MAC | `TxPDU` do `NrRlc` | Q −= (tamanho − 2 bytes de cabeçalho estimados), com Q limitado a [0, MaxTxBufferSize] |

- **`DRB.BufferSize.Qos`:** Q no instante do relatório (bytes), por UE; no nó, a soma.
- **`DRB.RlcSduDelayDl`** (0,1 ms): espera na fila pela lei de Little (W_q = ΔÁrea / ΔBytes servidos) mais o atraso médio da PDU.
- **`DRB.RlcPacketDropRateDl` (%):** SDUs descartados ÷ SDUs que chegaram na janela.

O erro da estimativa fica abaixo de 0,2 % para PDUs de 1 KB. Em RLC AM a fila fica subestimada; as execuções do projeto usam UM.

#### A.5.5 Resultados da segunda versão

Duas execuções da S8 em malha fechada pelo RIC real (Release J), na configuração da §A.5.2: **`nori_S8_B3_p5f_seed9706`** (vazão ainda pelo PDCP) e **`nori_S8_B3_p5g_seed9707`** (versão final, com a vazão entregue pelo RLC do UE; sha256 `d754d9c988ec…`). As 958 Indications de cada uma foram decodificadas sem falha. Na 9707, a cadeia E2 saiu completa, com o tshark de acordo em 1052 mensagens e o ACK em 6,5 ms.

Medianas por UE:

<table>
<thead>
<tr><th rowspan="2">Medida</th><th colspan="2">9701 (1ª versão)</th><th colspan="2">9706</th><th colspan="2">9707 (final)</th><th rowspan="2">Referência independente</th></tr>
<tr><th>UE1</th><th>UE2</th><th>UE1</th><th>UE2</th><th>UE1</th><th>UE2</th></tr>
</thead>
<tbody>
<tr><td><code>RF.serving.RSRP</code> (dBm)</td><td colspan="2" align="center">−247</td><td align="right">−100,47</td><td align="right">−111,03</td><td align="right">−102,95</td><td align="right">−107,55</td><td>UMi-LOS (TR 38.901) sem ganho de feixe: ≈ −102 (20 m) e −108 dBm (40 m)</td></tr>
<tr><td><code>RF.serving.RSRQ</code> (dB)</td><td colspan="2" align="center">0</td><td align="right">−10,81</td><td align="right">−11,00</td><td align="right">−10,82</td><td align="right">−10,88</td><td>carga plena: 10·log10(1/12) ≈ −10,79 dB</td></tr>
<tr><td><code>RF.serving.RSSINR</code> (L3, dB)</td><td align="right">51,7</td><td align="right">37,0</td><td align="right">49,36</td><td align="right">36,68</td><td align="right">44,64</td><td align="right">39,94</td><td>SINR do 5G-LENA, com ganho dos arranjos</td></tr>
<tr><td><code>DRB.BufferSize.Qos</code> (fila do RLC)</td><td colspan="2" align="center">centenas de MB</td><td colspan="2" align="center">9486 B (máx. 10 034)</td><td colspan="2" align="center">9486 B (máx. 9780)</td><td><code>MaxTxBufferSize</code> = 10 KB</td></tr>
<tr><td><code>DRB.RlcSduDelayDl</code> (×0,1 ms)</td><td colspan="2" align="center">15,6 (constante)</td><td colspan="2" align="center">19,4</td><td colspan="2" align="center">19,4 (1,94 ms)</td><td>espera na fila (Little) + atraso de ar</td></tr>
<tr><td><code>DRB.RlcPacketDropRateDl</code></td><td colspan="2" align="center">—</td><td colspan="2" align="center">50,85 %</td><td colspan="2" align="center">50,85 %</td><td>perda da FlowMonitor: 50,85 %</td></tr>
<tr><td><code>DRB.UEThpDl</code></td><td colspan="2" align="center">12× menor que a FlowMonitor</td><td colspan="2" align="center">308,8 Mb/s (carga oferecida)</td><td colspan="2" align="center"><b>152,0 Mb/s</b></td><td>FlowMonitor: <b>151,49 Mb/s</b> por fluxo</td></tr>
<tr><td><code>PEE.AvgPower</code> (nó)</td><td colspan="2" align="center">520 W</td><td colspan="2" align="center">520,05 W</td><td colspan="2" align="center">520,05 W</td><td>EARTH com TxPower de 4 dBm (§A.5.7)</td></tr>
</tbody>
</table>

- **Vazão.** O volume do PDCP é a carga **oferecida**; a versão final mede o volume **entregue** e coincide com o FlowMonitor (erro de 0,3 %).
- **Rádio.** O RSRP fica dentro de 1 dB da referência do TR 38.901, e o RSRQ segue a carga plena. RSRP e SINR mudam entre a 9706 e a 9707; a causa não foi investigada.
- **Fila, atraso e descarte** são coerentes entre si e com a perda medida pelo FlowMonitor.
- **Efeito do RIC Control.** As regras v5 e v6 deram INCONSISTENT e NOT_TESTABLE: os tetos decididos (40 % e 60 %) não restringem com dois UEs saturados. Não está ligado ao 0005.
- **Proveniência.** As duas rodaram com o 0005 na área de desenvolvimento, e a proveniência lista só os patches 0001–0004. Validam a técnica, mas não entram em campanha certificada.

#### A.5.6 Falha de E2 Setup durante a validação: plataforma, não patch

Nas execuções 9702 a 9705, o NORI enviou o E2 Setup Request e não recebeu resposta.

- **O patch não é a causa.** A 9704, com um E2 Setup idêntico ao da 9701 (1757 bytes), também ficou sem resposta.
- **Primeira causa (9702–9704, achado 49).** O E2Mgr estava sem instância de E2T registrada (`/v1/e2t/list` vazio), e sem isso não aceita o E2 Setup. O E2Term não registra nada em log.
- **Segunda causa (9705, achado 84).** Um E2Term recém-reiniciado só tem rota para o E2Mgr quando o RtMgr distribui a tabela nova, o que levou 32 s. O E2 Setup que chega antes é perdido (`RMR_ERR_NOENDPT`, 12001), e o e2sim não o reenvia.

**Correção em `scripts/bancada_ordem.sh`:**

- **2b:** confere `/v1/e2t/list`; o `reparar` reinicia o E2Term quando a lista está vazia ou quando ele subiu antes do RtMgr.
- **3b:** confere no log que o RMR do E2Term está pronto ("stop sending E2_TERM_INIT" e, depois, nenhum `RMR_ERR_NOENDPT` com 12001); o `reparar` espera até 3 min.

**Lição para quem desenvolve xApps no O-RAN SC:** pods prontos não bastam. É preciso conferir o registro do E2T no E2Mgr, as rotas 12001 e 1101 nas tabelas do RtMgr e se o RMR do E2Term já as recebeu.

#### A.5.7 Pontos em aberto

- **`PEE.AvgPower`:** com o `TxPower` padrão do 5G-LENA (4 dBm), o termo de carga do modelo EARTH vale no máximo 0,05 W, e o PEE só distingue ativo de sono. Estudos de energia precisam de um `TxPower` realista.
- **RSRP × SINR:** o SINR L3 inclui o ganho dos arranjos de antena, e o RSRP calculado, não. Isso pesa ao comparar limiares de handover.
- **Handover com medidas ruidosas:** falta o filtro L3 (TS 38.331) sobre um RSRP com desvanecimento rápido.
- **`DRB.RlcPacketDropRateDl`** é a medida mais sensível para a xApp de fatiamento: mostra quanto cada fatia perde.

### A.6 Plataforma: laço Non-RT fechado (rApps, A1-PMS, A1 Mediator e RDL)

#### A.6.1 Sintoma

Em 3/12/2026, os rApps estavam em CrashLoopBackOff (59 reinícios), e o A1-PMS recebia 503 do A1 Mediator. A RDL decidia só com a configuração de base.

#### A.6.2 Causa (achado 82 do docs/07)

O DBaaS rodava sem persistência. Quando a bancada reiniciou, os tipos de política A1 se perderam; o A1 Mediator passou a recusar as políticas (503), o A1-PMS marcou o `ric1` como UNAVAILABLE e respondeu 423 aos rApps, que saíam com código 1.

#### A.6.3 Correção

- **Bancada** (`scripts/bancada_ordem.sh`, passo 6): verifica os 6 tipos A1 (20000, 20001, 20002, 21000, 21001 e 20008), o `ric1` AVAILABLE e os rApps prontos. O `reparar` recria os tipos pelo E2Mgr, reinicia o pod AD/QP (que registra o 20008) e reinicia os rApps parados.
- **rApps:** 423, 503 e RDL fora do ar passam a ser transitórios, e a política é republicada no ciclo seguinte (`tests/unit/test_rapps_resiliencia.py`).
- **Nome:** o rApp do GreenRAN passou a se chamar **Resource_Optimizer_GR** (`rapps/resource_optimizer_gr.py`, deployment `rapp-resource-optimizer-gr`). As instâncias `greenran-*` não mudaram, porque o mapa de donos usa esse ID. Desde 2026-12-15, o nome é **RO** (`rapps/ro.py`, deployment `rapp-ro`).

#### A.6.4 Verificação de ponta a ponta (3/12/2026, commit `e04c4b18`)

| Elo | Evidência |
| :-- | :-- |
| rApp → A1-PMS | Resource_Optimizer_GR publica 20001/`greenran-rdl`, 21000/`greenran-ranslicer` e 21001/`greenran-energysaver` com HTTP 201; a governança publica 20000/`rdl-governance` com HTTP 200 |
| A1-PMS → A1 Mediator | `ric1` AVAILABLE, `policytype_ids` = 20000, 20001, 20002, 20008, 21000, 21001; 5 políticas (`ts-limiar`, `rdl-governance`, `greenran-rdl`, `greenran-energysaver`, `greenran-ranslicer`) |
| A1 Mediator → RDL | eventos `a1_policy` na kpm-probe com `status: OK` e `applied: true`; a política efetiva muda `energy_weight`, `sla_weight` e `allow_neighbor_sleep` |

#### A.6.5 O que levar para o testbed

- DBaaS com persistência (§A.6.6). Sem ela, qualquer reinício do Redis abre o laço Non-RT sem aviso nos rApps.
- Um rApp de produção trata 423 e 503 como transitórios e expõe seu estado ao SMO, em vez de sair.
- `bancada_ordem.sh verificar` é o critério de "bancada em ordem": E2 (passos 1–5) e A1 (passo 6).

#### A.6.6 DBaaS persistente (achado 85; critério 5 do gate GA1)

O chart `dbaas` do ric-dep não tem opção de persistência no modo autônomo. Sem alterar o chart, o pós-renderizador do Helm (`deploy/ric/helm-postrenderer/ric_helm_post_renderer.py`) monta o ConfigMap em `/conf`, cria um PVC em `/data` e liga o AOF (`appendonly yes`, `appendfsync everysec`). O `scripts/deploy_ric.sh` faz isso por padrão:

```bash
bash scripts/deploy_ric.sh                                  # RIC_DBAAS_PERSIST=1, PVC de 1Gi
RIC_DBAAS_STORAGECLASS=<classe> bash scripts/deploy_ric.sh  # testbed: classe com reclaimPolicy Retain
RIC_DBAAS_PERSIST=0 bash scripts/deploy_ric.sh              # chart oficial, Redis sem disco
```

Quando a persistência muda, o script apaga e recria o StatefulSet do DBaaS, o que apaga o estado antigo. Depois disso, rode `bash scripts/bancada_ordem.sh reparar`. O `reparar` recria o E2Term com escala 0 e 1, porque o pod novo falhava com o antigo ainda vivo (`fs.inotify.max_user_instances=128` no WSL).

**Verificação na bancada (3/12/2026):** o pod do DBaaS foi apagado e recriado, e voltaram iguais as 23 chaves do Redis, os 6 tipos A1, as 5 políticas e o registro do E2T, com `verificar` em ordem sem `reparar`.

**No testbed.** Use uma StorageClass com `reclaimPolicy: Retain` e repita o teste: apague o pod do DBaaS e rode o `verificar` sem `reparar`. Isso fecha o critério 5 do GA1.
