# 09 — Bancada NORI: cobertura de S0–S15, O-RAN SC e patches

Este documento reúne: [Parte A — Relatório técnico dos patches do NORI (ns-3.42 + 5G-LENA + e2sim)](#parte-a--relatório-técnico-dos-patches-do-nori-ns-342--5g-lena--e2sim).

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

> Documento vivo. Registra, patch a patch, **o problema, a justificativa, o método, as decisões (inclusive o que foi
> descartado) e os resultados medidos**, para servir de base a pesquisas futuras e ao desenvolvimento de xApps (Near-RT
> RIC), rApps (Non-RT RIC) e funções O-CU/O-DU simuladas. Nenhum número aqui é sintético: cada valor vem de uma
> execução identificada (`experiments/runs/<execução>`), decodificada do PCAP da interface E2.

Base: NORI `8a30867` (ns-3.42, 5G-LENA, e2sim). Os patches ficam em
[`deploy/helm/nori-ns3/files/patches`](../deploy/helm/nori-ns3/files/patches) e o sha256 de cada um está em
[`reproducibility/versions.lock`](../reproducibility/versions.lock) (`nori_patches`). O entrypoint do chart aplica os
patches em ordem, com detecção cumulativa; um patch fora do lock reprova a regra R6 da certificação.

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

A avaliação do [doc 09](09_bancada_nori.md) §2.1 mostrou que o relatório KPM do NORI não sustentava as
xApps em malha fechada:

- o atraso por UE não era reportado;
- o RSRP e o RSRQ, por célula e da servidora, também não;
- a fila por UE (`DRB.BufferSize.Qos`) saía fixa em 0;
- o número de PRBs da portadora estava fixo em 139, sem relação com a BWP;
- não havia medida de potência para as xApps e o rApp de energia.

#### A.5.2 Linha de base: primeira versão do 0005 (execução `nori_S8_B3_p5_seed9701`)

Configuração da execução:

- **Simulação:** S8 em malha fechada (`RC_MODE=xapps`), `nori-rc-slicing-flowmon`, 40 s simulados, 2 UEs, 1 gNB;
- **Tráfego:** `--trafficRate=300Mb/s` por UE;
- **Indications:** 960 Indications no PCAP (480 de nó e 480 por UE), todas decodificadas pelo codec E2SM-KPM do
  projeto (`src/e2/v3/codec`), sem falha.

Nesta primeira versão:

- o RSRP vinha do trace `NrUePhy::ReportUeMeasurements`;
- o atraso vinha da média de `RxPDU` do `NrBearerStatsCalculator`;
- a fila era estimada pela diferença de volume entre o PDCP do gNB e o RLC do UE.

<table>
<thead>
<tr><th rowspan="2">Medida</th><th colspan="3">UE 1</th><th colspan="3">UE 2</th><th rowspan="2">Leitura</th></tr>
<tr><th>mín.</th><th>mediana</th><th>máx.</th><th>mín.</th><th>mediana</th><th>máx.</th></tr>
</thead>
<tbody>
<tr><td><code>RF.serving.RSRP</code> (dBm)</td><td align="right">−250,27</td><td align="right">−246,91</td><td align="right">−88,89</td><td align="right">−286,60</td><td align="right">−282,75</td><td align="right">−101,69</td><td><b>impossível</b> (§A.5.3.1)</td></tr>
<tr><td><code>RF.serving.RSSINR</code> (dB, SINR L3)</td><td align="right">0,00</td><td align="right">51,68</td><td align="right">51,68</td><td align="right">0,00</td><td align="right">37,05</td><td align="right">37,05</td><td>plausível (UE perto do gNB)</td></tr>
<tr><td><code>DRB.RlcSduDelayDl</code> (0,1 ms)</td><td align="right">15,63</td><td align="right">15,63</td><td align="right">15,64</td><td align="right">15,63</td><td align="right">15,63</td><td align="right">15,64</td><td><b>constante</b>, só MAC+ar (§A.5.3.2)</td></tr>
<tr><td><code>DRB.BufferSize.Qos</code> (bytes)</td><td align="right">0</td><td align="right">3,7·10⁸</td><td align="right">7,6·10⁸</td><td align="right">0</td><td align="right">3,9·10⁸</td><td align="right">7,8·10⁸</td><td><b>impossível</b> com buffer de 10 KB (§A.5.3.3)</td></tr>
<tr><td><code>DRB.UEThpDl</code> (kbit/s)</td><td align="right">0</td><td align="right">14 207,92</td><td align="right">77 506,94</td><td align="right">0</td><td align="right">14 207,92</td><td align="right">77 506,94</td><td>~14 Mb/s servidos contra 300 Mb/s oferecidos</td></tr>
<tr><td><code>RRU.PrbUsedDl</code> por UE</td><td align="right">0</td><td align="right">228</td><td align="right">228</td><td align="right">0</td><td align="right">228</td><td align="right">228</td><td>célula saturada</td></tr>
</tbody>
</table>

No nó, as medidas foram estas:

- `RRU.PrbAvailDl` = 266 em todas as 480 amostras. O valor fixo antigo (139) subestimava a portadora em 48 %.
- `RRU.PrbUsedDl` teve mediana de 266 e `RRU.PrbTotDl` (%) teve mediana de 100.
- `PEE.AvgPower` ficou entre 520,00 e 520,05 W.
- `DRB.MeanActiveUeDl` = 2 e `RRC.ConnMean` = 2.

O PEE confere com o modelo EARTH implementado, P = N_TRX·(P0 + Δp·P_tx·carga), com N_TRX = 4, P0 = 130 W e Δp = 4,7.
O exemplo `nori-rc-slicing-flowmon` não define `TxPower`, então o gNB fica no padrão do 5G-LENA, 4 dBm (≈ 2,5 mW).
Com carga 1, P = 4 × (130 + 4,7 × 0,0025) = 520,047 W, exatamente o máximo medido. Com P_tx de 4 dBm, a carga quase
não move a potência: para estudos de energia, o cenário precisa de uma potência de macro/micro célula realista (por
exemplo, 40 a 46 dBm; §A.5.7).

#### A.5.3 Diagnóstico (lido no código do 5G-LENA, `contrib/nr/model`)

##### A.5.3.1 RSRP de −247 dBm

O mapa de RSRP que o `NrUePhy` entrega no trace `ReportUeMeasurements` sai da PSD do PSS de controle. Essa PSD não
passa pelo modelo de propagação do canal, portanto não reflete o canal real. O ruído térmico por elemento de recurso
fica em −174 + 10·log10(30 kHz) ≈ −129 dBm. Um RSRP de −247 dBm estaria, portanto, cerca de 118 dB abaixo do ruído, o
que não é compatível com o SINR de 51,7 dB medido no mesmo UE. Os poucos valores próximos de −89 dBm (máximo) mostram
que o trace às vezes acerta a ordem de grandeza, mas não de forma confiável. O RSRQ do mesmo trace é sempre 0: o código
traz o comentário "LEAVE IT 0 FOR THE MOMENT".

**Decisão:** abandonar o trace e calcular o RSRP e o RSRQ pela definição do 3GPP TS 38.215, com o modelo de propagação
do próprio canal (`SpectrumChannel::GetPropagationLossModel()->CalcRxPower`):

- RSRP da célula *c* (dBm por RE) = P_tx,c − 10·log10(12·N_RB,c) − L(c, UE), em que L é a perda do modelo 3GPP do
  canal (perda de percurso, sombreamento e LOS/NLOS), sem o ganho de feixe e o desvanecimento rápido;
- RSSI = Σ_c P_RE,c · 12 · N_RB, somado sobre as células do mesmo canal (carga plena), mais o ruído
  k·T·Δf·12·N_RB·NF_UE;
- RSRQ = N_RB · RSRP_servidora / RSSI (dB).

**Descartados:**

- *Corrigir o PHY do UE no 5G-LENA.* Os patches do projeto se aplicam apenas a `contrib/nori`; mexer em `contrib/nr`
  exigiria outro mecanismo de patch e afastaria o simulador da versão publicada.
- *Usar a SINR L3 para derivar o RSRP.* A SINR já inclui interferência, então não permite separar o RSRP de cada célula.

**Limitação assumida:** o RSRP calculado não inclui o ganho de beamforming nem o desvanecimento rápido. Ele equivale a
um RSRP filtrado em L3, que é justamente o que as xApps de handover e de mobilidade consomem.

##### A.5.3.2 Atraso constante de 1,56 ms

No RLC UM do 5G-LENA, o carimbo de tempo (`NrRlcTag`) é colocado ao montar a PDU para o MAC (linha 415 de
`nr-rlc-um.cc`), e não na chegada do SDU (`DoTransmitPdcpPdu`). Por isso, o atraso do trace `RxPDU` mede só MAC, HARQ
e ar, deixando de fora a espera na fila de transmissão, que é a parte que muda com a carga e com as cotas de PRB. Daí
o valor praticamente fixo (15,63 a 15,64 × 0,1 ms) durante toda a execução, com a célula saturada.

##### A.5.3.3 "Backlog" de centenas de MB

O RLC UM tem `MaxTxBufferSize` = 10 KB (padrão, linha 24 de `nr-rlc-um.cc`). Com 300 Mb/s oferecidos e cerca de
14 Mb/s servidos, quase todo SDU que chega com o buffer cheio é descartado (`TxDrop`, linhas 136–147). A estimativa
"volume enviado pelo PDCP − volume recebido pelo RLC do UE" soma esses descartes como se fossem fila, e por isso
cresce sem limite (7,6·10⁸ bytes ao fim). A fila real nunca passa de 10 KB por DRB.

##### A.5.3.4 Vazão do KPM 12 vezes menor que a do FlowMonitor

O `DRB.UEThpDl` da linha de base teve mediana de 14,2 Mb/s, enquanto o FlowMonitor da mesma simulação mede
151,49 Mb/s por UE: 300 Mb/s oferecidos, 50,85 % de perda e 2,94 ms de atraso fim a fim. Esses números saem da
execução `nori_S8_B3_p5b_seed9702`, cuja simulação rodou até o fim (§A.5.5).

A causa está no patch 0002. Ali, a vazão por UE é o volume do PDCP desde o último relatório por UE, dividido pela
periodicidade nominal (1 s). A referência ("último relatório") é única por UE, mas há uma subscrição por xApp. Na
S8, os 480 relatórios de nó em 40 s com periodicidade de 1 s indicam 12 subscrições ativas. Cada relatório cobre, portanto, cerca de
1/12 s de volume, e a divisão por 1 s dá uma vazão cerca de 12 vezes menor: 151,49 / 12 ≈ 12,6 Mb/s, compatível
com a mediana de 14,2 Mb/s.

**Correção (0005):** dividir pela duração real da janela. Relatórios de outras subscrições no mesmo instante
simulado repetem a última vazão calculada, para não reportar 0. A mesma regra vale para o atraso e o descarte.

**Implicação para trabalhos anteriores:** decisões de xApps que usaram `DRB.UEThpDl` absoluto do NORI com várias
xApps assinando viram uma vazão subestimada na proporção do número de subscrições. Decisões baseadas em razões
entre fatias ou entre UEs não foram afetadas, porque o fator é o mesmo para todos.

**Observação lateral (5G-LENA):** com `m_enablePdcpDiscarding` ligado, o RLC UM dispara `TxDrop` por atraso de cabeça
de fila, mas o pacote continua sendo armazenado (linhas 103–131). O trace, nesse caso, não corresponde a um descarte
de fato. Esse modo não é usado nas execuções do projeto, mas qualquer contagem de perdas que o ative precisa levar isso
em conta.

#### A.5.4 Método adotado na segunda versão do 0005

A fila de transmissão do RLC de cada DRB do gNB é reconstruída pelos traces, sem mexer em `contrib/nr`:

| Evento | Trace | Efeito na fila *Q* |
|---|---|---|
| SDU entra no RLC | `TxPDU` do `NrPdcp` do DRB | Q += tamanho |
| SDU descartado (buffer cheio) | `TxDrop` do `NrRlc` | Q −= tamanho |
| PDU sai para o MAC | `TxPDU` do `NrRlc` | Q −= (tamanho − 2 bytes de cabeçalho estimados), com Q limitado a [0, MaxTxBufferSize] |

A cada evento, a área ∫Q dt é acumulada. Em cada janela de relatório (entre dois relatórios por UE), as medidas são:

- **`DRB.BufferSize.Qos`:** Q no instante do relatório (bytes), por UE. No nó, é a soma dos UEs.
- **`DRB.RlcSduDelayDl`** (unidade de 0,1 ms do TS 28.552): espera na fila mais o atraso da PDU, em que
  - a espera na fila sai da lei de Little, W_q = ΔÁrea / ΔBytes servidos;
  - o atraso da PDU (MAC, HARQ e ar) é a média de `RxPDU` na janela.
- **`DRB.RlcPacketDropRateDl` (%):** SDUs descartados ÷ SDUs que chegaram na janela.

**Detalhes de implementação:**

- Os traces de cada DRB são ligados na primeira vez em que ele aparece no relatório.
- O objeto do RLC é mantido vivo, para que o endereço usado como chave não seja reaproveitado.
- Quando um DRB some (handover), a fila dele é zerada.

**Erro da estimativa:** o cabeçalho do RLC UM tem 2 bytes mais os indicadores de comprimento, e a fila é limitada a
cada transmissão; o erro fica abaixo de 0,2 % para PDUs de 1 KB. Em RLC AM (sem limite de buffer), retransmissões e
PDUs de status entram como saída, e a fila fica subestimada; as execuções do projeto usam UM.

#### A.5.5 Resultados da segunda versão

Duas execuções da S8 em malha fechada pelo RIC real (Release J), com o mesmo exemplo da §A.5.2 (300 Mb/s oferecidos
por UE, 40 s simulados, E2Periodicity de 1 s):

- **`nori_S8_B3_p5f_seed9706`:** segunda versão do 0005, ainda com a vazão pelo PDCP.
- **`nori_S8_B3_p5g_seed9707`:** versão final, com a vazão entregue pelo RLC do UE (sha256 do patch
  `d754d9c988ec…` no `versions.lock`).

As estatísticas vêm de **todas** as Indications do PCAP E2, decodificadas pelo codec do projeto (958 em cada
execução, 0 falhas de decodificação), e não de amostras.

**Cadeia (9707):**

- E2 Setup (#002), Subscription (#012), KPM_t0 (#176), RIC Control decidido pela RDL-N1 (#177), ACK (#178) e
  KPM_t1 (#201);
- concordância do tshark 4.2.2 com o codec em 1052 mensagens;
- ACK correlacionado na xApp em 6,5 ms;
- 78 Indications recebidas pela xApp por RMR, todas casadas por sha256 com o PCAP.

Medianas por UE. Nas medidas de rádio, cada execução tem uma subcoluna por UE; nas demais, um valor por execução. Na 9701, o RSRP e o RSRQ deram um só valor para os dois UEs.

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

**Leitura dos resultados:**

- **Vazão.** A 9706 mostrou que o volume do PDCP é a carga **oferecida**: metade dos pacotes é descartada na fila
  do RLC antes da transmissão. A versão final mede o volume **entregue** ao RLC do UE e coincide com a FlowMonitor
  (erro de 0,3 %). Para uma xApp de fatiamento, essa é a diferença entre ver a demanda e ver o serviço prestado.
- **Rádio.** O RSRP fica dentro de 1 dB do valor de referência do TR 38.901. O RSRQ segue a carga plena de um gNB
  com todos os PRBs ocupados (266 de 266 no nó), como esperado com 300 Mb/s oferecidos.
- **Fila, atraso e descarte.** São coerentes entre si: fila quase cheia (9,5 de 10 KB), espera de cerca de 1,9 ms
  e descarte igual à perda medida de forma independente pela FlowMonitor.
- **RSRP e SINR mudam entre as execuções 9706 e 9707,** embora a configuração de rádio seja a mesma. Medido, não
  investigado: a causa provável é a posição dos UEs ou o sombreamento, que dependem da semente.
- **PEE.** Continua sem sensibilidade à carga com o TxPower padrão; ver §A.5.7.

**Efeito do RIC Control nas duas execuções.** As regras v5 e v6 deram INCONSISTENT e NOT_TESTABLE: os tetos
decididos (SST1 ≤ 40 %, SST2 ≤ 60 %) não restringem com dois UEs saturados, e a vazão por fatia ficou em 151,49 Mb/s
antes e depois. Isso não está ligado ao 0005: é a calibração do cenário S8 (níveis que restringem: 10, 15, 20 e
30 %).

**Proveniência.** As duas execuções rodaram com o 0005 aplicado à área de desenvolvimento do NORI. A proveniência
registrada lista os patches do chart (0001–0004), então elas validam a técnica, mas não entram em campanha
certificada. A S8 oficial com o 0005 depende do `helm upgrade` do chart `nori-ns3`, que já leva o patch e o sha256.

#### A.5.6 Falha de E2 Setup durante a validação: plataforma, não patch

Nas execuções 9702, 9703 e 9704 o NORI enviou o E2 Setup Request e não recebeu resposta: a cadeia ficou vazia e
houve 0 Indications, embora a simulação tenha rodado até o fim. Como o tamanho do E2 Setup crescia a cada versão do
0005 (1757, 1774 e 1799 bytes), a hipótese inicial era que a descrição da função KPM, com nomes novos de medida,
estivesse estourando algum limite do RIC. As verificações foram estas:

1. **Mensagem bem formada.** Os E2 Setup Requests da 9701 (boa) e da 9703 (sem resposta) decodificam sem erro com o
   codec ASN.1 do projeto.
2. **Caminho no E2Term (código público, `ric-plt-e2`, `sctpThread.cpp`).** O E2Term converte o E2 Setup inteiro
   para XER, num buffer que cresce conforme a necessidade, e o envia ao E2Mgr por RMR, com mensagem do tamanho do
   XML mais 256 bytes. Toda falha nesse caminho gera log de erro, e não houve nenhum. O E2Mgr aceita mensagens RMR de
   até 65 536 bytes (`maxMsgSize`), muito acima dos poucos KB desse XML.
3. **Teste discriminante.** A 9704 foi recompilada sem os dois nomes novos, com um E2 Setup idêntico ao da 9701
   (1757 bytes), e também ficou sem resposta. Isso descarta o patch 0005 como causa.
4. **Causa.** O E2Mgr estava sem instância de E2T registrada (`/v1/e2t/list` vazio, "an empty E2T address
   received"). O keep-alive 1101 do E2Mgr para o E2Term também falhava por falta de rota ("could not find an
   endpoint based on msg type"). É o **achado 49** de novo: o RtMgr monta a rota do keep-alive a partir da lista de
   E2T do próprio E2Mgr, e, se essa lista se perde, o E2Mgr deixa de aceitar o E2 Setup, sem nenhum log no E2Term.

5. **Segunda causa, depois do reinício do E2Term (9705).** Com o E2T de novo na lista, a 9705 também ficou sem
   resposta. O log do E2Term mostra a conexão do NORI e, logo depois, `RMR_ERR_NOENDPT` ao enviar o E2 Setup ao
   E2Mgr (tipo 12001). O RMR de um E2Term recém-reiniciado só passa a ter rota para o E2Mgr quando o RtMgr distribui
   a tabela nova: na 9705 isso levou 32 s depois da conexão do NORI. O E2 Setup que chega nesse intervalo é perdido
   sem resposta, e o e2sim não o reenvia. Além disso, `/v1/e2t/list` lista o E2T pelo IP fixo do serviço, então a
   entrada aparece mesmo antes de o RMR estar pronto: o passo 2b sozinho dá falso positivo.

**Correção na bancada.** O `scripts/bancada_ordem.sh` ganhou dois passos:

- **2b:** confere `/v1/e2t/list` no E2Mgr. O `reparar` reinicia o E2Term quando a lista está vazia ou quando o
  E2Term subiu antes do RtMgr, porque ao subir ele envia o E2_TERM_INIT e se registra de novo; depois espera o
  registro (até 3 min).
- **3b:** confere que o RMR do E2Term está pronto. O log precisa ter "stop sending E2_TERM_INIT" e, depois disso,
  nem "GOT No messages from any xApp" nem `RMR_ERR_NOENDPT` com 12001. O `reparar` espera até 3 min por isso antes
  de liberar o NORI.

A verificação de ordem antiga aprovava a bancada nos dois estados, e por isso a falha passou despercebida. Com 2b e
3b, a 9706 teve a cadeia completa (E2 Setup, subscrição, Indications, RIC Control e ACK).

**Lição para quem desenvolve xApps no O-RAN SC:**

- Não basta checar se os pods do RIC estão prontos.
- É preciso conferir o estado lógico do RIC: o registro do E2T no E2Mgr, as rotas 12001 (E2 Setup) e 1101
  (keep-alive) nas tabelas do RtMgr e se o RMR do E2Term já recebeu essas rotas.
- Uma xApp que não recebe Indications pode estar diante de um RIC que nunca aceitou o nó E2, e nenhum componente
  avisa isso em log de erro.

#### A.5.7 Pontos em aberto e ideias para pesquisas futuras

- **PEE.AvgPower:** o modelo EARTH (P = N_TRX·(P0 + Δp·P_tx·carga) ativo; 4,3 W em sono) já pondera a potência de
  RF pela carga. Com o `TxPower` padrão do 5G-LENA (4 dBm), o termo de carga vale no máximo 0,05 W, e o PEE só
  distingue ativo de sono. Para estudos de energia (S2, GreenRAN, rApp de energia), os cenários precisam fixar um
  `TxPower` realista. Isso muda também o RSRP absoluto, mas não o RSRQ nem o SINR em cenários limitados por
  interferência.
- **Escolha da potência de TX:** o exemplo também posiciona os UEs a 20 m e a 40 m de um gNB a 10 m de altura,
  canal UMi-LOS a 3,5 GHz, 100 MHz e numerologia 1 (30 kHz, 266 PRBs úteis). Pelo modelo UMi-LOS do TR 38.901,
  PL = 32,4 + 21·log10(d₃D) + 20·log10(f_GHz), o RSRP esperado sem ganho de feixe e sem sombreamento fica perto de
  −102 dBm (UE a 20 m) e de −108 dBm (UE a 40 m). O SINR L3 reportado (51,7 e 37,0 dB) inclui o ganho dos arranjos
  de antena, que o RSRP calculado não inclui (§A.5.3.1). Essa diferença deve ser levada em conta ao comparar limiares
  de handover em RSRP e em SINR.
- O RSRP calculado é determinístico para a geometria. Para estudos de handover baseados em medidas ruidosas, convém
  acrescentar o filtro L3 (TS 38.331, coeficiente k) sobre um RSRP com desvanecimento rápido, quando o 5G-LENA o expuser.
- `DRB.RlcPacketDropRateDl` é a medida mais sensível para a xApp de fatiamento: com 300 Mb/s oferecidos, a fração de
  descarte expõe diretamente quanto cada fatia perde, o que a vazão sozinha não mostra.

### A.6 Plataforma: laço Non-RT fechado (rApps, A1-PMS, A1 Mediator e RDL)

Não é patch do NORI, mas fecha a malha que o NORI alimenta. Registrado aqui porque condiciona qualquer xApp ou rApp
que dependa de política A1.

#### A.6.1 Sintoma

Em 3/12/2026 o laço Non-RT estava aberto:

- os rApps de governança e do GreenRAN estavam em CrashLoopBackOff (59 reinícios);
- o A1-PMS recebia 503 do A1 Mediator ao recriar a política `20008/ts-limiar`, a cada minuto.

A RDL decidia só com a configuração de base, sem as políticas de energia, SLA e governança.

#### A.6.2 Causa (achado 82 do docs/07)

1. O DBaaS (Redis do SDL do RIC) roda sem persistência (`appendonly no`, `save ""`). Os tipos de política A1 ficam
   nele.
2. A bancada reiniciou (WSL). O A1 Mediator voltou com `GET /A1-P/v2/policytypes` = `[]` e passou a responder
   "Policy Type Not Found" (HTTP 503) ao PUT do A1-PMS.
3. O A1-PMS sincroniza o RIC recriando as políticas que guarda. A falha marcou o `ric1` como UNAVAILABLE, com
   `policytype_ids` vazio.
4. Com o RIC indisponível, o A1-PMS respondeu 423 aos rApps. Os rApps tratavam qualquer resposta diferente de
   200/201 como fatal e saíam com código 1, e o Kubernetes os reiniciava sem fim.

#### A.6.3 Correção

- **Bancada** (`scripts/bancada_ordem.sh`, passo 6): verifica os 6 tipos A1 (20000 governança, 20001 intenção
  GreenRAN, 20002 modelo CARDL, 21000 RANSlicer-GreenRAN, 21001 EnergySaver-GreenRAN, 20008 TS), o `ric1`
  AVAILABLE e os rApps prontos. O `reparar` faz quatro coisas:
  - recria os tipos pelo E2Mgr, a partir da fonte única `src/interfaces/a1_rmr.py`;
  - reinicia o pod AD/QP, que registra o 20008 ao subir;
  - espera o A1-PMS sincronizar;
  - reinicia os rApps parados.
- **rApps** (`rapps/governance_rapp.py`, `rapps/resource_optimizer_gr.py`): em serviço, RIC indisponível (423),
  tipo ausente (503) e RDL fora do ar passam a ser transitórios. A política fica pendente e é republicada no ciclo
  seguinte. Com `--once`, o erro continua sendo devolvido (`tests/unit/test_rapps_resiliencia.py`).
- **Nome:** o rApp do GreenRAN passou a se chamar **Resource_Optimizer_GR**:
  - arquivo `rapps/resource_optimizer_gr.py`;
  - deployment `rapp-resource-optimizer-gr`;
  - serviço `Resource_Optimizer_GR` no A1-PMS.

  As instâncias (`greenran-*`) não mudaram, porque o mapa de donos dos campos A1 (`RDL_A1_FIELD_OWNERS`) usa o ID
  da instância.

#### A.6.4 Verificação de ponta a ponta (3/12/2026, commit `e04c4b18`)

| Elo | Evidência |
| :-- | :-- |
| rApp → A1-PMS | Resource_Optimizer_GR publica 20001/`greenran-rdl`, 21000/`greenran-ranslicer` e 21001/`greenran-energysaver` com HTTP 201; a governança publica 20000/`rdl-governance` com HTTP 200 |
| A1-PMS → A1 Mediator | `ric1` AVAILABLE, `policytype_ids` = 20000, 20001, 20002, 20008, 21000, 21001; 5 políticas (`ts-limiar`, `rdl-governance`, `greenran-rdl`, `greenran-energysaver`, `greenran-ranslicer`) |
| A1 Mediator → RDL | eventos `a1_policy` na kpm-probe com `status: OK` e `applied: true`; a política efetiva muda `energy_weight`, `sla_weight` e `allow_neighbor_sleep` |

Ao trocar o serviço antigo pelo novo, a RDL registrou `DELETED` para `greenran-rdl` e, 4 s depois, a mesma instância
de novo. É o comportamento esperado: remover todas as políticas restaura a configuração de base, e a nova
publicação a substitui.

#### A.6.5 O que levar para o testbed

- O DBaaS sem persistência é uma escolha do chart do RIC. Desde 3/12 o `deploy_ric.sh` dá persistência ao DBaaS
  por padrão (§A.6.6); no testbed, o mesmo script sobe o mesmo DBaaS. Sem isso, qualquer reinício do Redis abre o laço
  Non-RT, sem aviso nos rApps.
- Um rApp de produção deve tratar 423 e 503 como transitórios e expor seu estado (política pendente ou publicada)
  ao SMO, em vez de sair.
- O `bancada_ordem.sh verificar` (passos 1–6) é o critério de "bancada em ordem" para a malha completa: E2 (passos
  1–5) e A1 (passo 6).

#### A.6.6 DBaaS persistente (achado 85; critério 5 do gate GA1)

O chart `dbaas` do ric-dep não tem opção de persistência no modo autônomo. Ele monta o ConfigMap, só leitura, no
próprio `/data`, que é o `dir` do Redis. O chart oficial não foi alterado. O pós-renderizador do Helm
(`deploy/ric/helm-postrenderer/ric_helm_post_renderer.py`) muda o manifesto do DBaaS:

- o ConfigMap passa a ser montado em `/conf`, e o Redis lê `/conf/redis.conf`;
- `/data` vira um PVC `data` (`volumeClaimTemplates`, `ReadWriteOnce`, StorageClass padrão do cluster);
- o `redis.conf` ganha `appendonly yes` e `appendfsync everysec`; o RDB continua desligado (`save ""`).

O `scripts/deploy_ric.sh` faz isso por padrão:

```bash
bash scripts/deploy_ric.sh                                  # RIC_DBAAS_PERSIST=1, PVC de 1Gi
RIC_DBAAS_STORAGECLASS=<classe> bash scripts/deploy_ric.sh  # testbed: classe com reclaimPolicy Retain
RIC_DBAAS_PERSIST=0 bash scripts/deploy_ric.sh              # chart oficial, Redis sem disco
```

O `volumeClaimTemplates` de um StatefulSet não muda por `helm upgrade`. Quando a persistência muda, o script apaga e
recria o StatefulSet do DBaaS, o que reinicia o DBaaS e apaga o estado antigo. Depois disso, rode
`bash scripts/bancada_ordem.sh reparar`. O script também reinstala o plugin quando o instalado difere do repositório.

Na migração da bancada (3/12/2026), o `reparar` reiniciou o E2Term, e o pod novo caiu com "Failed to init inotify
(inotify_init1) Too many open files": o pod antigo ainda estava vivo, e o WSL tem
`fs.inotify.max_user_instances=128`. O `reparar` agora recria o E2Term (escala 0 e 1).

**Verificação na bancada (3/12/2026).** Com a bancada em ordem, o pod `statefulset-ricplt-dbaas-server-0` foi
apagado e recriado (novo `uid`, PVC `data-statefulset-ricplt-dbaas-server-0` em `local-path`):

| | Antes | Depois |
| :-- | :-- | :-- |
| chaves no Redis (`dbsize`) | 23 | 23, mesma lista |
| tipos A1 | 20000, 20001, 20002, 20008, 21000, 21001 | os mesmos |
| políticas | `rdl-governance`, `greenran-rdl`, `greenran-ranslicer`, `greenran-energysaver`, `ts-limiar` | as mesmas |
| E2T no E2Mgr (`/v1/e2t/list`) | `10.109.97.25:38000` | o mesmo |
| `bancada_ordem.sh verificar` | bancada em ordem | bancada em ordem, sem `reparar` |

Como as políticas persistem no A1 Mediator, ele não as reenvia. A RDL continua com a política efetiva da última
entrega (`a1_policy`, `applied: true`).

**No testbed.** Use o mesmo `deploy_ric.sh` e uma StorageClass com `reclaimPolicy: Retain`, para o volume
sobreviver a um `helm uninstall`. Repita o teste acima: apague o pod do DBaaS e rode o `verificar` sem `reparar`.
Com isso, o critério 5 do GA1 fica fechado também no testbed.
