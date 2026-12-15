# 03 — Cenários e conflitos

## 1. Tipos de conflito

| Tipo | Definição | Exemplo | Tratamento na RDL-N1 |
| :-- | :-- | :-- | :-- |
| Direto | Duas xApps pedem valores diferentes para o mesmo parâmetro do mesmo nó | xSlice pede 75 % de PRB, Energy Saving pede 30 % | detectado; TVS escolhe um vencedor |
| Indireto | Parâmetros diferentes do mesmo nó que afetam os mesmos KPIs | redução de potência junto com reserva de PRB | detectado pelo grafo de KPIs; EEVS escolhe o subconjunto |
| Temporal | Alternância de valores no mesmo alvo ao longo do tempo | ping-pong de handover | histerese de 1 s por alvo; entre células, ping-pong de handover detectado (`HANDOVER_PING_PONG`, desde 2026-11-10) |
| Entre células | Ações em nós diferentes que interferem entre si | handover para uma célula que outra xApp desliga | detectado desde 2026-11-10 (`INTER_CELL`: handover × célula desligada/reduzida, ping-pong, vizinhas dormindo); EEVS escolhe o subconjunto compatível ([02 §4.1](02_modelo_de_decisao_h_rdl.md#41-percepção-conflitos-agrupados-por-alvo)) |
| Ação insegura | Valor fora dos limites físicos ou inválido | 60 dBm, PRB 150 % | descartada pelo Safety Guard antes da arbitragem |
| Tempestade | Muitas propostas concorrentes na mesma janela | várias xApps em vários nós | eventos agrupados por alvo (custo limitado por O(P²) por nó) |
| Implícito | O KPM contradiz uma ação já confirmada pelo nó | célula desligada (`CELL_STATE = 0`) ainda com vazão, ou fatia usando mais PRBs que o teto confirmado + 10 % | detectado pela governança (nível 3), não pela arbitragem ([10 §4](10_governanca_hierarquica_xapps.md)) |

## 2. Cenários

Os cenários estão em [`simulations/ns3/`](../simulations/ns3/README.md). Todos usam 5G-LENA na banda de 3,5 GHz e tráfego UDP downlink de um host remoto para os UEs.

Topologias (tema claro, geradas da configuração por [`scripts/figuras_topologia_cenarios.py`](../scripts/figuras_topologia_cenarios.py); detalhes em [`figures/README.md`](figures/README.md#topologias-de-cenários)):

![Topologias S0–S8](figures/02_cenarios_e_topologias/topologias_s0_s8_claro.png)

S9–S15, G1 e G2 (seção 2.3) ficaram fora da campanha S0–S8 da bancada NORI; foram pensados como cenários de generalização para a Fase 2 (RDL-N2) e entram, com os demais, na campanha em malha fechada do pré-registro 11:

![Topologias da Fase 2](figures/02_cenarios_e_topologias/topologias_fase2_s9_s15_g1_g2_claro.png)

### 2.1 Cenários de conflito com atuação na RAN (S0–S7)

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
- **Como o S6 injeta a tempestade (malha aberta):** o catálogo tem oito fluxos de proposta, defasados em 20 ms e repetidos a cada 0,5 s de 10 s a 15 s; `expand_proposals` (`scripts/certification/run_conflict_experiment.py`) desdobra cada fluxo em 10 eventos, num total de 80 propostas. As oito de cada rodada cabem em 0,14 s e caem na mesma janela de decisão de 200 ms, com quatro conflitos simultâneos:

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

  O baseline decide janela a janela e o resultado vira `raw/action_schedule.csv`, aplicado pelo ns-3: no B0 as 80 propostas chegam à RAN (57 oscilações por execução); no B3 a RDL escolhe um vencedor por alvo e o intervalo mínimo de 1000 ms barra a repetição seguinte (25 ações, nenhuma oscilação). No NORI (modo catalog) a `kpm-probe` usa só a primeira ocorrência de cada xApp/gNB/parâmetro numa única decisão.
- **S6 só com xApps (malha fechada, decisão do autor de 2026-11-18):** daqui em diante o S6 de referência é o da malha fechada, sem nenhuma proposta do catálogo: qSlice (papel `xslice`; até 2026-11-21, a derivada do xSlice), EnergySaver-GreenRAN, Load Balancer, Beamformer e ISAC Radar leem o KPM do ns-3 e propõem por conta própria (`scripts/closed_loop/orchestrator.py --scenario S6 --xapps completo`); do catálogo ficam só a topologia, o tráfego e quais xApps participam. A tempestade passa a ser a que as xApps de fato geram, e, se não ocorrer, isso é o resultado. A versão por catálogo fica como evidência histórica da malha aberta.
- A rede de base do S7 é limitada por interferência entre as duas células (atraso de 75–150 ms antes do conflito); restringir PRB numa célula reduz o atraso das duas.
- No S4 e no S5 os conflitos ocorrem entre células. Até 2026-11-10 a RDL-N1 não os detectava, e as campanhas registradas até essa data (nativa de 2026-11-08 e NORI de 2026-11-09) refletem isso. Desde então o B3 detecta os dois: no S4 a redução de potência da gNB1 perde para o handover (`HANDOVER_INTO_REDUCED_CELL`, prioridade 80 > 65); no S5 o handover de volta do Load Balancer perde para o do Traffic Steering (`HANDOVER_PING_PONG`, 80 > 70). Execuções novas desses cenários não são comparáveis às anteriores sem declarar a mudança.

### 2.2 Cenário S8 e o porte para a bancada NORI

O S8 é o closed loop da bancada NORI: xslice pede cota de PRB 25 % (prioridade 90) e embb_throughput pede 80 % (prioridade 60) no mesmo alvo. Os cenários S0–S7 também rodam na bancada NORI, com E2 real. O que cada um atua lá está na [seção 4](#4-cenários-na-bancada-nori-porte-de-s0s8-com-e2-real).

### 2.3 Cenários S9–S15 e GreenRAN (G1, G2)

Os esboços S9–S15 antigos foram removidos em 2026-11-09 (achado 45). A avaliação de 2026-11-10, no repositório da Fase 2, mostrou que eles ligavam satélites, UAVs e veículos aos UEs por cabo ponto a ponto, sem rádio NR nem handover ([relatório de adequação, seção 7.2](../reports/avaliacao/adequacao_f1_f2_greenran_ufpa_20261110.md)).

Desde 2026-11-10 eles foram **reconstruídos** sobre o harness dos S0–S7, num único cenário paramétrico, `simulations/ns3/scenario_rdl_multicell.cc` (NR em todos os casos, EPC, X2, handover, atuação). Cada entrada do catálogo fixa a topologia, o canal 3GPP do 5G-LENA, o tráfego, as propostas e a vizinhança (`topology`) usada pelas regras entre células.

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

Situação: teste curto de cada cenário em 2026-11-10 (seção 2.4); campanha pareada em malha aberta com o [pré-registro 10](preregistros/10_campanha_s9_s15_g1_g2.md) (160 execuções, sementes 11001–11005); em malha fechada, na campanha do [pré-registro 11](preregistros/11_campanha_malha_fechada_s0_s15.md), em execução.

### 2.4 Teste curto de S9–S15, G1 e G2 (2026-11-10, exploratório)

Uma semente (9101), B0 e B3, 18 execuções em `experiments/runs/nr_{S9..S15,G1,G2}_{B0,B3}_seed9101`, commit `48fab8eb`. Não há pré-registro nem réplicas: os números servem para verificar que os cenários rodam e indicar onde vale uma campanha.

Vazão em Mb/s (maior é melhor) e atraso em ms (menor é melhor), ambos na janela de conflito.

<table>
<thead>
<tr><th rowspan="2">Cenário</th><th colspan="2">B0 (sem coordenação)</th><th colspan="2">B3 (RDL-N1)</th><th rowspan="2">Observação</th></tr>
<tr><th>vazão</th><th>atraso</th><th>vazão</th><th>atraso</th></tr>
</thead>
<tbody>
<tr><td>G2</td><td align="right">0,04</td><td align="right">14</td><td align="right"><b>1,80</b></td><td align="right"><b>5,1</b></td><td>o B0 desliga as duas RUs vizinhas e derruba o serviço; o B3 mantém a RU 1</td></tr>
<tr><td>G1</td><td align="right">23,3</td><td align="right">22,8</td><td align="right"><b>30,3</b></td><td align="right"><b>5,5</b></td><td>o B3 protege a fatia de câmeras (teto de 80 %)</td></tr>
<tr><td>S13</td><td align="right">23,7</td><td align="right">7,8</td><td align="right">26,0</td><td align="right"><b>6,3</b></td><td>o B3 não evacua os UEs da célula em falha (achado 55), mas evita desligar a vizinha</td></tr>
<tr><td>S11</td><td align="right">19,6</td><td align="right">22,4</td><td align="right">20,0</td><td align="right"><b>11,1</b></td><td>ping-pong suprimido; 2 dos 4 handovers do B3 sem efeito (UEs já movidos)</td></tr>
<tr><td>S9</td><td align="right">0,51</td><td align="right"><b>6,2</b></td><td align="right"><b>0,61</b></td><td align="right">15,5</td><td>no B0, os sensores do feixe desligado entram em RLF e se reconectam ao outro feixe</td></tr>
<tr><td>S10</td><td align="right">31,0</td><td align="right"><b>7,9</b></td><td align="right">31,5</td><td align="right">36,7</td><td>o B3 mantém o UAV em potência plena com os UEs recebidos e ele congestiona</td></tr>
<tr><td>S15</td><td align="right">0,64</td><td align="right"><b>6,9</b></td><td align="right">0,61</td><td align="right">15,5</td><td>o B0 aplica 90 dBm no satélite e tenta handover para a célula 7 (rejeitado pela RAN); o B3 barra os dois</td></tr>
<tr><td>S12</td><td align="right">20,5</td><td align="right">5,4</td><td colspan="2" align="center">iguais ao B0</td><td rowspan="2">a carga oferecida não chega ao teto de PRB: o conflito não restringe (achado 57)</td></tr>
<tr><td>S14</td><td align="right">49,2</td><td align="right">5,4</td><td colspan="2" align="center">iguais ao B0</td></tr>
</tbody>
</table>

Em negrito: o melhor dos dois em cada medida, quando a diferença passa de 10 %.


**Desde 2026-11-11:**

- **S12 e S14:** portadora reduzida (S12 10 MHz, S14 50 MHz; `load_note` no catálogo), para o teto de PRB restringir. Validação por rodada curta com a semente 9102 antes da campanha pareada ([pré-registro 10](preregistros/10_campanha_s9_s15_g1_g2.md)).
- **Baselines depois da troca do EEVS (achado 66):** `B3` = RDL-N1 atual (EEVS aditivo); `B3A` = apelido do B3, nome das execuções do pré-registro 09; `B3M` = RDL-N1 com EEVS por média, para reproduzir as campanhas até a 10. As execuções `B3` gravadas até a campanha 10 usaram média; o campo `eevs_aggregation` do `decision_log.json` registra a agregação de cada execução.
- **Baseline `B3A` (histórico):** o mesmo RDL-N1 do B3 com o EEVS aditivo ([pré-registro 09](preregistros/09_eevs_aditivo.md)). Muda a decisão só em S2, S13 (admite o handover de evacuação, achado 55) e S15.
- **Análise:** o analisador passou a incluir G1, G2 e o B3A. Antes, o padrão de nome de execução os descartava (achado 61); por isso o relatório de análise de 2026-11-11 não tem G1 nem G2.

## 3. xApps que geram as propostas

As propostas do catálogo representam os papéis das xApps (xSlice/RANSlicer, Energy Saving, Traffic Steering, Load Balancer, ISAC, injetor de falhas e uma xApp maliciosa de teste). Em [`reference-xapps/`](../reference-xapps/README.md) restam qSlice (papel do xSlice; até 2026-11-21, `qos-xslice`), Energy Saving, Traffic Steering e Rogue; Beamformer, ISAC Radar, Load Balancer e Bouncer saíram em 2026-11-10 (achado 58). Em malha aberta, as propostas vêm do catálogo, não dos processos das xApps; isso torna a carga de conflito idêntica entre baselines e sementes. Em malha fechada (desde 2026-11-18), as propostas vêm das xApps em execução, que leem o KPM do ns-3; as xApps usadas e a sua origem estão no [docs/12](12_xapps_originais_malha_fechada.md). A avaliação das xApps (origem, parâmetros aceitos pela RDL, entrega das propostas) está na [seção 7.1 do relatório de adequação](../reports/avaliacao/adequacao_f1_f2_greenran_ufpa_20261110.md): as xApps próprias propõem parâmetros fora do catálogo da RDL e nenhuma xApp de referência entrega propostas à RDL implantada.

## 4. Cenários na bancada NORI (porte de S0–S8 com E2 real)

| Pilha | Cenários | E2 | Gates que o certificador pode avaliar |
| :-- | :-- | :-- | :-- |
| Nativa (ns-3.48 + 5G-LENA v5.1) | S0–S7 (`simulations/ns3/scenario_s*.cc`) | não | G0 |
| NORI (ns-3.42 + 5G-LENA + E2 real) | S0–S8 (variante `nori-rc-slicing-flowmon`) | sim | G0–G4 |

A pilha nativa aplica um cronograma de ações dentro do ns-3, sem E2. Por isso a cadeia KPM_t0 → RDL-N1 → E2SM-RC → ACK → KPM_t1 só pode ser certificada na bancada NORI, o único lugar onde o nó E2 fala com o RIC.

Na bancada NORI, cada cenário do catálogo (`simulations/ns3/conflicts/catalog.json`) roda assim:

1. O cenário é escrito em `/data/rdl_scenario`, no volume da xApp kpm-probe.
2. A xApp, em modo `catalog`, assina o KPM do nó.
3. Na 12.ª Indication, o RDL-N1 real (`src/closed_loop/catalog_loop.py`) arbitra as propostas das xApps do cenário. O estado de entrada é o KPM decodificado: PRBs do nó, UEs e fatias.
4. Se houver o que atuar, a xApp envia o RIC Control E2SM-RC (função 300). O ACK e o efeito na vazão por fatia são medidos.

O que o NORI consegue atuar:

| Proposta do catálogo | Atuação no NORI |
| :-- | :-- |
| `PRB_QUOTA` no gNB 0 | RIC Control de cota de PRB por fatia: eMBB (SST 1) recebe o teto `v`, URLLC (SST 2) recebe `100 − v` |
| `TX_POWER`, `HANDOVER` | Decidida e registrada como **não atuável**: potência de transmissão não existe no E2SM-RC do NORI, e o handover ele só registra em log (há um único gNB) |
| Qualquer proposta nos gNBs 1–3 | Não atuável: o NORI tem um único gNB |

As propostas não atuáveis aparecem na decisão (`not_actuated`, com o motivo). Nenhum Control é enviado por elas.

Cada execução faz uma única decisão. Ela usa a primeira ocorrência de cada proposta (xApp, gNB, parâmetro) e mantém o gNB de origem no alvo (`<meid>#g<gnb>`). Assim, propostas para gNBs diferentes não viram conflito falso.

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

Nos cenários com `topology` no catálogo (S9–S15, G1, G2), `decide_catalog` entrega ao RDL-N1 a mesma vizinhança da pilha nativa, com os nós renomeados para `<meid>#g<gnb>` (desde 2026-12-14). Antes, o Safety Guard não sabia que a célula 7 do S15 não existe e o `HANDOVER` da `rogue_xapp` vencia o do Traffic Steering. Hoje, o S15 no NORI decide como o B3 nativo: o Traffic Steering faz o handover para a gNB 1 e o Energy Saving aplica a cota de 50 % (Control 50/50). Os demais cenários não mudaram.

### 4.1 S8: o closed loop do NORI

O S8 antigo (`scenario_rdl_closed_loop_nori.cc`) não alterava a RAN e só imprimia um handshake E2 fixo (achados 14 e 15 da auditoria). Ele foi removido.

No catálogo, o S8 passou a ser o cenário de closed loop da bancada NORI:

- `"ns3": null`;
- `"backend": "NORI_NS3"`;
- `"nori_scenario": "nori-rc-slicing-flowmon"`.

Com isso, o S8 só roda pelo `scripts/run_nori_scenario.sh`. A campanha nativa recusa o S8 com a mensagem "cenário(s) só da bancada NORI".

### 4.2 Critério "disparado pelo KPM_t0"

O NORI envia o KPM de cada período em par: formato 1 (nó) e formato 3 (UEs), com menos de 1 ms entre os dois. O E2Term pode entregar esse par à xApp em ordem trocada.

A decisão usa as duas mensagens do par. Os sha256 de ambas ficam registrados em `decision.kpm_node_sha256` e `decision.kpm_ues_sha256`. Por isso, o dissector considera o Control disparado pelo KPM_t0 (o último KPM antes do Control, no PCAP) quando esse KPM é uma das entradas da decisão.

Na execução `nori_S1_B3_seed1001`, o gatilho registrado era a mensagem de formato 1 do par. No fio, porém, a última mensagem antes do Control era a de formato 3, que também entrou na decisão.

A xApp também só decide quando a Indication recebida completa o par do período (nó e UEs chegados a no máximo 0,5 s um do outro), em qualquer ordem de entrega, para que uma decisão rápida não use os UEs do período anterior (achado 48). Além disso, a xApp aquece o RDL-N1 antes do primeiro KPM (evento `decision_warm_up`). Isso evita que a importação das bibliotecas atrase o Control na hora da decisão.
