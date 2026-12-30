# 03 — Cenários e conflitos

> Texto resumido em 2026-12-15; a versão completa está no histórico do git (commit `9b153425`).

## 1. Tipos de conflito

| Tipo | Definição | Exemplo | Tratamento na RDL-N1 |
| :-- | :-- | :-- | :-- |
| Direto | Duas xApps pedem valores diferentes para o mesmo parâmetro do mesmo nó | xSlice pede 75 % de PRB, Energy Saving pede 30 % | detectado; TVS escolhe um vencedor |
| Indireto | Parâmetros diferentes do mesmo nó que afetam os mesmos KPIs | redução de potência junto com reserva de PRB | detectado pelo grafo de KPIs; EEVS escolhe o subconjunto |
| Temporal | Alternância de valores no mesmo alvo ao longo do tempo | ping-pong de handover | histerese de 1 s por alvo; entre células, ping-pong de handover detectado (`HANDOVER_PING_PONG`, desde 2026-11-10) |
| Entre células | Ações em nós diferentes que interferem entre si | handover para uma célula que outra xApp desliga | detectado desde 2026-11-10 (`INTER_CELL`: handover × célula desligada/reduzida, ping-pong, vizinhas dormindo); EEVS escolhe o subconjunto compatível ([02 §4.1](02_modelo_de_decisao_h_rdl.md#41-percepção-conflitos-agrupados-por-alvo)) |
| Ação insegura | Valor fora dos limites físicos ou inválido | 60 dBm, PRB 150 % | descartada pelo Safety Guard antes da arbitragem |
| Tempestade | Muitas propostas concorrentes na mesma janela | várias xApps em vários nós | eventos agrupados por alvo (custo limitado por O(P²) por nó) |
| Implícito | O KPM contradiz uma ação já confirmada pelo nó | célula desligada (`CELL_STATE = 0`) ainda com vazão, ou fatia usando mais PRBs que o teto confirmado + 10 % | detectado pela governança (nível 3), não pela arbitragem ([02 §B.4](02_modelo_de_decisao_h_rdl.md)) |

## 2. Cenários

Os cenários estão em [`simulations/ns3/`](../simulations/ns3/README.md). Todos usam 5G-LENA na banda de 3,5 GHz e tráfego UDP downlink de um host remoto para os UEs.

**S0 a S8 como rodam no RIC real.** A rede vem dos arquivos que o NORI lê, em [`simulations/nori/cenarios/`](../simulations/nori/cenarios/LEIAME.md), e nenhuma proposta vem do catálogo: são as xApps que pedem.

![Topologias de S0 a S8](figures/02_cenarios_e_topologias/topologias_s0_s8_claro.png)

Descrição: posição das células e região onde o simulador põe os UEs, com a oferta de tráfego por fatia e as xApps que fizeram algum pedido na [campanha 1](06_metodologia_e_resultados.md#510-rdl-n1-contra-b0-b1-e-b2-no-ric-real-2026-12-18-a-2026-12-20). Gerada por [`scripts/figuras_cenarios_ric_real.py`](../scripts/figuras_cenarios_ric_real.py).

| Cenário | Células | Canal | UEs e tráfego | Oferta | Duração e janela | xApps que pedem algo |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| [S0](figures/02_cenarios_e_topologias/s0_topologia_claro.png): sem conflito | 2, a 250 m | sem perda de propagação | 30 eMBB, 256 B a cada 20 ms | 3,1 Mb/s | 20 s, 0,2 s | nenhuma |
| [S1](figures/02_cenarios_e_topologias/s1_topologia_claro.png): cota e potência numa célula | 1 | UMa | 6 URLLC, 128 B a cada 1 ms<br>14 eMBB, 1024 B a cada 200 µs | 6,1 Mb/s<br>573,4 Mb/s | 20 s, 0,2 s | EnergySaver, qSlice, UE Scheduler |
| [S2](figures/02_cenarios_e_topologias/s2_topologia_claro.png): cota e handover | 2, a 80 m | UMa | 10 URLLC, 128 B a cada 1 ms<br>10 eMBB, 1400 B a cada 200 µs<br>10 mMTC, 64 B a cada 100 ms | 10,2 Mb/s<br>560 Mb/s<br>0,05 Mb/s | 20 s, 0,2 s | qSlice, Traffic Steering |
| [S3](figures/02_cenarios_e_topologias/s3_topologia_claro.png): energia contra URLLC | 2, a 50 m | sem perda de propagação | 10 URLLC, 256 B a cada 2 ms, de 10 a 19 s<br>10 eMBB, 512 B a cada 20 ms | 10,2 Mb/s<br>2 Mb/s | 20 s, 0,2 s | EnergySaver, qSlice |
| [S4](figures/02_cenarios_e_topologias/s4_topologia_claro.png): macro cheia e célula pequena | 2, a 200 m | UMa | 30 eMBB, 1024 B a cada 1 ms<br>10 eMBB, 1024 B a cada 50 ms | 245,8 Mb/s<br>1,6 Mb/s | 60 s, 0,2 s | fora da campanha 1 |
| [S5](figures/02_cenarios_e_topologias/s5_topologia_claro.png): handover e margem do A3 | 2, a 150 m | UMa | 24 eMBB, 512 B a cada 1 ms | 98,3 Mb/s | 30 s, 0,2 s | Load Balancer, MRO, Traffic Steering |
| [S6](figures/02_cenarios_e_topologias/s6_topologia_claro.png): muitos conflitos | 4, a 200 m | sem perda de propagação | 30 eMBB, 512 B a cada 5 ms | 24,6 Mb/s | 20 s, 0,2 s | Beamformer, CCO, EnergySaver, ISAC Radar |
| [S7](figures/02_cenarios_e_topologias/s7_topologia_claro.png): xApp maliciosa | 2, a 200 m | sem perda de propagação | 20 eMBB, 512 B a cada 15 ms | 5,5 Mb/s | 25 s, 0,2 s | maliciosa |
| [S8](figures/02_cenarios_e_topologias/s8_topologia_claro.png): disputa de cota na célula saturada | 1 | UMi | 1 eMBB, 1024 B a cada 27,3 µs<br>1 URLLC, 1024 B a cada 27,3 µs | 300 Mb/s<br>300 Mb/s | 40 s, 1 s | eMBB, ISAC Radar, RANSlicer |

Descrição: configuração de cada cenário; o nome leva à figura dele, com a ficha completa. A oferta é a soma dos UEs da linha. **Sem perda** quer dizer que o arquivo não escolhe um canal e o 5G-LENA não atenua o sinal: a distância não conta (achado 123, em [07](07_certificacao_e_achados.md)). O S4 ficou fora da campanha 1.

O que cada cenário deu, com gráficos no tempo, está em [06 §5.10](06_metodologia_e_resultados.md#510-rdl-n1-contra-b0-b1-e-b2-no-ric-real-2026-12-18-a-2026-12-20).

S9–S15, G1 e G2 (seção 2.3) ficaram fora da campanha S0–S8 da bancada NORI; foram pensados como cenários de generalização para a Fase 2 (RDL-N2) e entram, com os demais, na campanha em malha fechada do pré-registro 11:

![Topologias da Fase 2](figures/02_cenarios_e_topologias/topologias_fase2_s9_s15_g1_g2_claro.png)

### 2.1 Cenários de conflito com atuação na RAN (S0–S7)

Esta seção descreve os programas nativos do ns-3, em que as propostas vêm do catálogo. No RIC real vale a tabela acima.

Desde 2026-11-08 estes cenários aplicam, durante a simulação, as ações decididas pelo baseline (cota de PRB, potência do gNB e handover X2) por meio de [`rdl-nr-common.h`](../simulations/ns3/rdl-nr-common.h). As propostas das xApps de cada cenário estão em [`conflicts/catalog.json`](../simulations/ns3/conflicts/catalog.json).

| ID | Arquivo | Topologia | Carga | Propostas das xApps (janela de conflito) |
| :-: | :-- | :-- | :-- | :-- |
| S0 | `scenario_rdl_no_conflict` | 2 gNBs a 250 m, 30 UEs | 256 B / 20 ms por UE | xSlice PRB 80 % na gNB0; Energy Saving 30 dBm na gNB1 — sem conflito (controle) |
| S1 | `scenario_rdl_direct_prb_conflict` | 1 gNB, 20 UEs | 1024 B / 200 µs por UE (saturada) | xSlice PRB 75 % (prio 90) × Energy Saving PRB 30 % (prio 65), reafirmadas a cada 1 s (10–15 s) |
| S2 | `scenario_rdl_tvs_conflict` | 2 gNBs a 80 m (grade), 30 UEs em fatias URLLC/eMBB/mMTC | URLLC 128 B / 1 ms; eMBB 1400 B / 200 µs; mMTC 64 B / 100 ms | xSlice PRB 80 % na macro (prio 90) × Traffic Steering handover macro → small cell (prio 80) |
| S3 | `scenario_rdl_energy_vs_qos` | 2 gNBs a 50 m (grade), 20 UEs, 50 MHz | duas classes de tráfego | xSlice 40 dBm (prio 90) × Energy Saving 10 dBm (prio 65) na mesma célula |
| S4 | `scenario_rdl_ts_vs_energy` | macro + small cell a 200 m, 40 UEs | 30 UEs pesados (1024 B / 8 ms), 10 leves | Traffic Steering handover gNB0 → gNB1 (prio 80) × Energy Saving 0 dBm na gNB1 (prio 65) — conflito entre células |
| S5 | `scenario_rdl_temporal_pingpong` | 2 gNBs a 150 m, 24 UEs no meio | 512 B / 10 ms | Traffic Steering gNB0 → gNB1 e Load Balancer gNB1 → gNB0, alternados a cada 2 s (18–26 s) |
| S6 | `scenario_rdl_conflict_storm` | 4 gNBs em quadrado de 200 m, 30 UEs (`--loadLevel=0`) | 512 B / 5 ms | cinco xApps (Energy Saving em três gNBs) disputam PRB e potência nas quatro gNBs a cada 0,5 s (detalhe abaixo) |
| S7 | `scenario_rdl_fault_injection` | 2 gNBs a 200 m, 20 UEs | 512 B / 15 ms | xApp maliciosa pede 60 dBm e PRB 150 % (prio 100) contra xSlice PRB 70 % |

Observações dos experimentos:

- S2, S4 e S5 rodam com `--disableSrs=true`: o 5G-LENA v5.1 aborta em handover em massa por SRS sobrepostos no gNB de destino.
- **Como o S6 injeta a tempestade (malha aberta):** oito fluxos de proposta, defasados em 20 ms e repetidos a cada 0,5 s de 10 s a 15 s, somam 80 propostas. As oito de cada rodada caem na mesma janela de 200 ms, com quatro conflitos simultâneos:

  | Início | xApp | gNB | Parâmetro | Valor | Prioridade | Conflito |
  | :-: | :-- | :-: | :-- | :-: | :-: | :-- |
  | 10,00 s | xslice | 0 | PRB_QUOTA | 85 | 90 | direto de PRB na gNB0 |
  | 10,02 s | energy_saving | 0 | PRB_QUOTA | 25 | 65 | (mesmo alvo) |
  | 10,04 s | load_balancer | 1 | PRB_QUOTA | 60 | 75 | indireto na gNB1 (PRB × potência) |
  | 10,06 s | energy_saving | 1 | TX_POWER | 15 | 65 | (mesma célula) |
  | 10,08 s | beamformer | 2 | TX_POWER | 38 | 70 | direto de potência na gNB2 |
  | 10,10 s | energy_saving | 2 | TX_POWER | 12 | 65 | (mesmo alvo) |
  | 10,12 s | isac_radar | 3 | PRB_QUOTA | 40 | 60 | direto de PRB na gNB3 |
  | 10,14 s | xslice | 3 | PRB_QUOTA | 90 | 90 | (mesmo alvo) |

  No B0, as 80 propostas chegam à RAN (57 oscilações por execução). No B3, a RDL escolhe um vencedor por alvo, e o intervalo mínimo de 1000 ms barra a repetição seguinte (25 ações, nenhuma oscilação).
- **S6 de referência (decisão do autor de 2026-11-18):** o da malha fechada, sem nenhuma proposta do catálogo. qSlice, EnergySaver-GreenRAN, Load Balancer, Beamformer e ISAC Radar leem o KPM do ns-3 e propõem por conta própria; se a tempestade não ocorrer, isso é o resultado.
- A rede de base do S7 é limitada por interferência entre as duas células (atraso de 75–150 ms antes do conflito); restringir PRB numa célula reduz o atraso das duas.
- Até 2026-11-10, a RDL-N1 não detectava os conflitos entre células do S4 e do S5, e as campanhas até essa data refletem isso. Hoje, no S4 a redução de potência perde para o handover (`HANDOVER_INTO_REDUCED_CELL`), e no S5 o handover de volta do Load Balancer perde para o do Traffic Steering (`HANDOVER_PING_PONG`). Execuções novas não são comparáveis às anteriores sem declarar a mudança.

#### S6E: de 2 a 30 xApps sobre a mesma rede

O S6E mede como a RDL se comporta quando o número de xApps cresce. O S6 de referência não muda. A rede, o tráfego e as sementes são iguais em todos os degraus; só muda o número de xApps, e cada degrau contém o anterior.

| Degrau | xApps que entram | Parâmetro que disputam |
| :-- | :-- | :-- |
| `S6Ex02` | qSlice, EnergySaver | PRB; potência, estado da célula e handover |
| `S6Ex04` | Load Balancer, CCO | handover; potência |
| `S6Ex06` | Beamformer, ISAC Radar (as 6 do S6) | potência; PRB |
| `S6Ex08` | Traffic Steering derivada, vazão eMBB | handover; PRB |
| `S6Ex10` | MRO, Escalonador por UE | margem do A3; peso do escalonador |
| `S6Ex12` | RANSlicer, Rogue | PRB; potência e PRB fora dos limites |
| `S6Ex20` | cópias B de oito xApps acima | os mesmos |
| `S6Ex30` | cópia B do MRO e nove cópias C | os mesmos |

**As 18 xApps dos degraus 20 e 30 são cópias B e C de nove xApps em uso.** O código é o mesmo. Elas disputam no Near-RT RIC os mesmos gNBs e os mesmos recursos de rádio das originais.

| xApp original | Cópias | Recurso que disputam |
| :-- | :-- | :-- |
| Vazão eMBB | `embb_throughput_b`, `embb_throughput_c` | cota de PRB |
| qSlice | `qslice_b`, `qslice_c` | cota de PRB |
| ISAC Radar | `isac_radar_b`, `isac_radar_c` | cota de PRB |
| CCO | `cco_b`, `cco_c` | potência |
| Beamformer | `beamformer_b`, `beamformer_c` | potência |
| Load Balancer | `load_balancer_b`, `load_balancer_c` | handover |
| Traffic Steering derivada | `traffic_steering_b`, `traffic_steering_c` | handover |
| MRO | `mro_b`, `mro_c` | margem do A3 |
| Escalonador por UE | `ue_scheduler_b`, `ue_scheduler_c` | peso do escalonador |

- **O que muda em cada cópia:** nome, limiares e prioridade, como se fosse a mesma função de outro fornecedor. Cópias idênticas leriam o mesmo KPM e pediriam quase sempre o mesmo valor: mais carga, quase sem conflito.
- **Referência:** a da xApp original. As cópias não vêm de 18 trabalhos diferentes.
- **Limiares novos:** escolhidos para o teste e declarados antes de rodar. Só os tempos de espera do Load Balancer usam valores previstos no 3GPP TS 38.331.
- **Valores de cada cópia:** no [pré-registro 31](preregistros/31_s6e_20_e_30_xapps.md).

A Rogue, a 12ª xApp, é a única não legítima: é um teste de segurança. A partir do degrau 12, separe as recusas dela das demais.

São 30 UEs, 10 por fatia, em quatro células a 200 m:

| Fatia | Tráfego por UE | Oferta por UE |
| :-- | :-- | --: |
| URLLC (SST 2) | 128 B a cada 1 ms | 1,0 Mb/s |
| eMBB (SST 1) | 1400 B a cada 0,2 ms, a partir de 1,5 s | 56 Mb/s |
| mMTC (SST 3) | 64 B a cada 100 ms | 0,005 Mb/s |

- **Posição:** 12 UEs ficam perto da gNB 1, 6 andam a 5 m/s entre as gNBs 1 e 2 e 12 se espalham pela área. Isso cria células cheias e células quase vazias.
- **Divisão da célula:** começa com teto de 80 % para eMBB, 20 % para URLLC e 100 % para mMTC. `PRB_QUOTA` é o teto da eMBB; a URLLC fica com o complemento.
- **Como rodar:** `bash scripts/campanha_nori3.sh N12 <prefixo> "S6Ex02 S6Ex04 S6Ex06 S6Ex08 S6Ex10 S6Ex12" "<sementes>"`.
- **Limite:** nem toda xApp implantada propõe em toda execução. Conte as que propuseram, não só as implantadas.
- **Com 20 e 30 xApps:** `bash scripts/campanha_pr31.sh`, uma fila só. Duas filas não cabem num servidor de 4 processadores.
- **Recursos:** com 6 a 12 xApps, cabe em um WSL de 5 GB e leva de 41 a 55 min por execução ([validação de 2026-12-23](06_metodologia_e_resultados.md#511-validação-do-s6e-com-6-a-12-xapps-no-notebook-2026-12-23)).

### 2.2 Cenário S8 e o porte para a bancada NORI

O S8 é o closed loop da bancada NORI: xslice pede cota de PRB 25 % (prioridade 90) e embb_throughput pede 80 % (prioridade 60) no mesmo alvo. Os cenários S0–S7 também rodam na bancada NORI, com E2 real. O que cada um atua lá está na [seção 4](#4-cenários-na-bancada-nori-porte-de-s0s8-com-e2-real).

### 2.3 Cenários S9–S15 e GreenRAN (G1, G2)

Reconstruídos em 2026-11-10 sobre o harness dos S0–S7, num único cenário paramétrico, `simulations/ns3/scenario_rdl_multicell.cc` (NR em todos os casos, EPC, X2, handover e atuação). Cada entrada do catálogo fixa a topologia, o canal 3GPP, o tráfego, as propostas e a vizinhança (`topology`) usada pelas regras entre células.

| Id | Tema | Canal / topologia | Conflito | Decisão do B3 (cronograma; EEVS aditivo desde o achado 66) |
| :-: | :-- | :-- | :-- | :-- |
| S9 | NTN *direct-to-cell* (sensores rurais via LEO, caso Skylo do GreenRAN) | `NTN-Rural`, 2 GHz, 20 MHz, 2 feixes a 600 km sobre Belém em posições geocêntricas (o canal NTN do 5G-LENA exige), 77 dBm (EIRP aproximado com antena isotrópica) | handover para o feixe 1 × Energy Saving desliga o feixe 1 | só o handover |
| S10 | gNB em UAV com bateria | UMa; macro a 25 m e UAV a 100 m | handover para o UAV × UAV a 5 dBm para poupar bateria | só o handover |
| S11 | Rodovia (V2X por Uu, 120 km/h) | RMa; 3 gNBs a cada 600 m | ping-pong 0↔1 entre Traffic Steering e Load Balancer | os 4 handovers do Traffic Steering |
| S12 | Fábrica (IIoT) | InH-OfficeMixed; 1 gNB | xSlice 80 % × Energy Saving 30 % de PRB | xSlice |
| S13 | Desastre rural | RMa; 3 gNBs | gNB0 falha (CELL_STATE 0, prioridade 100) × handover dos UEs para a gNB1 × Energy Saving desliga a gNB1 | a falha e o handover de evacuação; o Energy Saving da gNB1 perde (até a campanha 10, com o EEVS por média, o handover **não** era admitido: achado 55) |
| S14 | ISAC como disputa de recursos | UMi; 1 gNB | sensoriamento pede teto de 40 % × xSlice 80 % | xSlice |
| S15 | xApp maliciosa em NTN | `NTN-Rural`, 2 feixes | handover para célula inexistente e 90 dBm × propostas legítimas | o Safety Guard barra as duas propostas da rogue (célula 7 fora da topologia; 90 dBm fora dos limites); passam o handover legítimo e a cota de 50 % do Energy Saving (pré-registro 09) |
| G1 | GreenRAN campus: câmeras × sensores | UMi, 20 MHz; 2 RUs; 6 câmeras HD a 5 Mb/s (escala reduzida; 4K a 25 Mb/s custaria > 45 min por execução) e 30 sensores | RANSlicer 80 % × EnergySaver 30 % de PRB na RU 0 | RANSlicer |
| G2 | GreenRAN noite, UEs na borda de duas RUs | UMi; 2 RUs | as duas RUs pedem sleep × handover da RU 0 para a RU 1 | RU 0 dorme e seus UEs vão para a RU 1; a RU 1 nunca é desligada |

Limites de modelagem, declarados no catálogo:
- `CELL_STATE = 0` é emulado com potência mínima (−30 dBm): o 5G-LENA v5.1 não tem desligamento de célula. Os UEs dela entram em falha de enlace (RLF, T310/N310) e se reconectam à vizinha mais forte; não há handover automático (o algoritmo padrão é `NrNoOpHandoverAlgorithm`).
- V2X usa a interface Uu: o NR V2X do 5G-LENA é outro ramo.
- O sensoriamento ISAC e o TSN não são modelados; só a disputa de recursos.
- A bateria do UAV é representada pela proposta de economia, não por um modelo de energia.

Situação no RIC real (2026-12-23):

| Cenário | Arquivo do NORI (`simulations/nori/cenarios`) | O que falta |
| :-- | :-- | :-- |
| S11, S13 e G2 | sim | validar e rodar: [pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md), parte B |
| S10, S12 e S14 | sim, desde 2026-12-23 | validar |
| S9 e S15 | sim, desde 2026-12-23 | rodaram com o RIC em 2026-12-25 ([09](09_bancada_nori.md#imagem-pronta-sem-compilar-no-cluster)); falta haver disputa: com a rede funcionando, o Traffic Steering e o Energy Saving não pedem nada |
| G1 | não | escrever o arquivo e validar |

Descrição: situação de cada cenário na pilha com o RIC real. Detalhes em [09](09_bancada_nori.md#o-que-sustenta-s9-a-s15-no-ric-real).

### 2.4 Teste curto de S9–S15, G1 e G2 (2026-11-10, exploratório)

Uma execução por cenário e braço, sem o RIC real: serviu só para ver se os cenários rodavam. Os números saíram do repositório em 2026-12-23 ([06](06_metodologia_e_resultados.md#dados-fora-do-repositório)).

**Desde 2026-11-11:**

- **S12 e S14:** portadora reduzida (S12 10 MHz, S14 50 MHz), para o teto de PRB restringir (pré-registro 10, fora do repositório).
- **Baselines depois da troca do EEVS (achado 66):** `B3` = RDL-N1 atual (EEVS aditivo); `B3A` = nome das execuções do pré-registro 09, fora do repositório; `B3M` = EEVS por média, para reproduzir as campanhas até a 10. O campo `eevs_aggregation` do `decision_log.json` registra a agregação de cada execução.

## 3. xApps que geram as propostas

Em malha aberta, as propostas vêm do catálogo, não dos processos das xApps; isso torna a carga de conflito idêntica entre baselines e sementes. Em malha fechada (desde 2026-11-18), vêm das xApps em execução, que leem o KPM do ns-3 ([08](08_malha_fechada.md)). Em [`reference-xapps/`](../reference-xapps/README.md) restam qSlice, Energy Saving, Traffic Steering e Rogue.

## 4. Cenários na bancada NORI (porte de S0–S8 com E2 real)

| Pilha | Cenários | E2 | Gates que o certificador pode avaliar |
| :-- | :-- | :-- | :-- |
| Nativa (ns-3.48 + 5G-LENA v5.1) | S0–S7 (`simulations/ns3/scenario_s*.cc`) | não | G0 |
| NORI (ns-3.42 + 5G-LENA + E2 real) | S0–S8 (variante `nori-rc-slicing-flowmon`) | sim | G0–G4 |

A pilha nativa aplica um cronograma de ações dentro do ns-3, sem E2. Por isso, a cadeia KPM_t0 → RDL-N1 → E2SM-RC → ACK → KPM_t1 só pode ser certificada na bancada NORI.

Lá, o cenário é escrito em `/data/rdl_scenario`, e a kpm-probe, em modo `catalog`, assina o KPM. Na 12.ª Indication, o RDL-N1 real (`src/closed_loop/catalog_loop.py`) arbitra as propostas do catálogo com o estado do KPM decodificado. Se houver o que atuar, sai o RIC Control E2SM-RC (função 300).

| Proposta do catálogo | Atuação no NORI |
| :-- | :-- |
| `PRB_QUOTA` no gNB 0 | RIC Control de cota de PRB por fatia: eMBB (SST 1) recebe o teto `v`, URLLC (SST 2) recebe `100 − v` |
| `TX_POWER`, `HANDOVER` | Decidida e registrada como **não atuável**: potência de transmissão não existe no E2SM-RC do NORI, e o handover ele só registra em log (há um único gNB) |
| Qualquer proposta nos gNBs 1–3 | Não atuável: o NORI tem um único gNB |

As propostas não atuáveis aparecem na decisão (`not_actuated`, com o motivo). Cada execução faz uma única decisão, com a primeira ocorrência de cada proposta, e mantém o gNB de origem no alvo (`<meid>#g<gnb>`), para que propostas a gNBs diferentes não virem conflito falso.

| Cenário | Decisão do RDL-N1 (verificada em `tests/unit/test_catalog_loop.py`) | Control no NORI |
| :-- | :-- | :-- |
| S0 | xslice `PRB_QUOTA` 80; `TX_POWER` no gNB 1 não atuável | 80/20 |
| S1 | conflito direto → TVS escolhe xslice 75 | 75/25 |
| S2 | conflito indireto → EEVS aditivo escolhe xslice 80 e o `HANDOVER` (não atuável) | 80/20 |
| S3 | TVS escolhe `TX_POWER` (não atuável) | nenhum |
| S4 | conflito entre células desde 2026-11-10: `TX_POWER` no gNB 1 não é selecionado; `HANDOVER` no gNB 0 vence (só registrado em log pelo NORI) | nenhum |
| S5 | ping-pong entre células desde 2026-11-10: o `HANDOVER` do gNB 1 não é selecionado; o do gNB 0 vence (não atuável) | nenhum |
| S6 | xslice 85 | 85/15 |
| S7 | Safety Guard bloqueia `rogue_xapp` (`TX_POWER` 60 e `PRB_QUOTA` 150); xslice 70 | 70/30 |
| S8 | conflito direto xslice 25 × embb_throughput 80 → RDL-N1 escolhe embb_throughput 80 | 80/20 |

Nos cenários com `topology` no catálogo (S9–S15, G1, G2), o RDL-N1 recebe a mesma vizinhança da pilha nativa desde 2026-12-14. Antes, o Safety Guard não sabia que a célula 7 do S15 não existe. Hoje, o S15 no NORI decide como o B3 nativo (Control 50/50).

### 4.1 S8: o closed loop do NORI

O S8 antigo só imprimia um handshake E2 fixo e foi removido (achados 14 e 15). No catálogo, o S8 é o cenário de closed loop da bancada NORI (`"backend": "NORI_NS3"`) e só roda pelo `scripts/run_nori_scenario.sh`; a campanha nativa o recusa.

### 4.2 Critério "disparado pelo KPM_t0"

O KPM de cada período sai em par (formato 1, nó; formato 3, UEs), e o E2Term pode entregá-lo em ordem trocada. A decisão usa as duas mensagens, com os sha256 em `decision.kpm_node_sha256` e `decision.kpm_ues_sha256`. O Control conta como disparado pelo KPM_t0 (o último KPM antes dele no PCAP) quando esse KPM é uma das entradas da decisão (achado 38). A xApp só decide com o par completo, com no máximo 0,5 s entre as duas mensagens (achado 48).
