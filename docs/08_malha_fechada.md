# 08 — Malha fechada: xApps originais e detecção de anomalias

Este documento reúne: [Parte A — Detecção de anomalias no projeto](#parte-a--detecção-de-anomalias-no-projeto).

> **Situação em 2026-12-15.**
>
> - **Em uso:** a malha fechada roda pelo orquestrador (`scripts/closed_loop/orchestrator.py --xapps completo`) nos cenários nativos, com o SDL do RIC real. A campanha do pré-registro 11 (fora do repositório) foi interrompida em 2026-12-15 (§7 dele), e a próxima terá pré-registro próprio; o S8 roda na bancada NORI com E2 real.
> - **Sem resultados anteriores às correções** (decisão do autor, 2026-12-15): as execuções do orquestrador feitas antes da correção da porta do TS e do rApp (achados 87 e 88) não valem como resultado e saíram deste documento. Os registros ficam em `experiments/runs/`, para auditoria e treino. Aqui ficam o desenho, as decisões e os defeitos corrigidos.
> - **xApps:** uma só xApp original de terceiros, o Traffic Steering do O-RAN SC (`ric-app-ts`), com o AD e o QP originais treinados no aquecimento do ns-3 (§10.18 e §10.24). As demais são próprias ou derivadas.
> - **Pendente:** trocar o orquestrador por um nó E2 por gNB no NORI ([01 §B.4](01_componentes_e_fluxos.md)).
> - **Texto resumido em 2026-12-15.** Os números de seção não mudaram. O diário completo está no histórico do git (`docs/08_malha_fechada.md`, commit `9b153425`).

## 1. Decisão

Decisão do autor (2026-11-12): toda campanha e toda simulação de cenário executa os processos das xApps, que leem o KPM do ns-3 e propõem. Um adaptador faz o papel do RIC: entrega o KPM e converte o controle que sai em proposta para a RDL. O código original não tem a lógica de decisão alterada. Os derivados em Python ficam no repositório para o controle pareado e para o testbed.

## 2. Ponto de partida: malha aberta

Antes, `run_conflict_experiment.py` tirava as propostas do `catalog.json` e decidia tudo **antes** de o ns-3 rodar. Nenhum KPM voltava para quem decide e nenhuma xApp rodava. Esse modo continua, para reproduzir as campanhas 01 a 10.

## 3. Arquitetura: co-simulação por janela

```
 ns-3 (5G-LENA)                     orquestrador (Python, WSL)                  processos das xApps
 ─────────────                      ──────────────────────────                  ───────────────────
 a cada 200 ms simulados:
   RdlKpmExporter ──KPM(JSON)──►  recebe KPM da janela k
   (pausa o ns-3, bloqueante)         │
                                      ├─► adaptador FlexRIC (shim e42) ──► xSlice / ES Orange (C original)
                                      ├─► adaptador O-RAN SC (RMR, gRPC)  ──► ric-app-ts (C++ original)
                                      ├─► xApps próprias (GreenRAN, Rogue) via RMR
                                      │        ◄── RC Control / gRPC RC ──┘
                                      │   adaptadores → RMR 30000 (RDL_ACTION_PROPOSAL)
                                      ▼
                                   barreira da janela (todas as xApps responderam ou esgotou o prazo)
                                   baseline B0 | B1 | B2 | B3 (RDL-N1 real, RMR 30000/30001)
   RdlActuation ◄──ações(JSON)──   ações da janela k
   aplica e retoma o ns-3
```

### 3.1 Interface ns-3 ↔ orquestrador

- **Ligação:** socket Unix em passo travado, ligado pela variável `RDL_CONTROL_SOCKET` (`simulations/ns3/rdl-nr-common.h`). A cada 0,2 s simulados, o ns-3 envia o KPM, **bloqueia** até receber as ações e as aplica no mesmo instante simulado. O tempo de parede das xApps não afeta o tempo simulado.
- **KPM por janela:**
  - por célula: vazão, atraso, pacotes, uso de PRB, UEs, estado e potência;
  - por UE: célula servidora, SINR, RSRP das vizinhas, vazão, atraso e fatia (`sst`; UE sem fatia declarada reporta 1).
- **Registro:** o KPM e as ações vão para `raw/` e entram nos hashes. A decisão pode ser refeita sem rodar as xApps de novo.

### 3.2 Tempo

As xApps recebem o tempo simulado. As originais do FlexRIC rodam com a pré-carga `librdl_simclock.so`, em que um `sleep(5)` espera o tempo simulado avançar 5 s.

### 3.3 Barreira por janela e determinismo

A janela fecha quando todas as xApps responderam ou quando vence o prazo de parede de cada uma (2 s; registrado como `xapp_timeout`).

A repetição com a mesma semente é conferida byte a byte em KPM, propostas, decisão e ações por `scripts/closed_loop/comparar_determinismo.py`. A variância vem só das sementes.

## 4. Adaptador de cada original

### 4.1 xSlice (peihaoY/xslice-oran, commit `87db3bd`)

**Não integrado.** O `xapp_xslice.c` só **aplica** a decisão; quem decide é um agente PPO com GCN (`GNNRL/`). Faltam estatísticas de MAC por UE no ns-3 (MCS, TBS, RBs, BLER), o SQLite no esquema do FlexRIC e o modelo pré-treinado (D4). O papel dele é feito pela qSlice (§4.4). O repositório também não compila como publicado: falta `src/util/e.h`, copiado do FlexRIC da Orange.

### 4.2 Energy Saving Orange (FlexRIC, commit `f56d448`)

**Fora das campanhas, por defeito do original.** Ele só desliga célula com no máximo 1 UE registrado, mas `numOfConnectedUEs` soma 1 a cada indicação, e não a cada UE novo (`add_UE`, linha 177 de `xapp_es_with_cell_util.c`). A condição nunca é atendida, e a xApp não emite controle. O teste `tests/integration/test_shim_es_orange.py` demonstra o defeito. O papel de energia é da EnergySaver-GreenRAN.

### 4.3 Traffic Steering (o-ran-sc/ric-app-ts, commit `beb44e0`)

- **Fluxo do original:**
  1. o AD informa a anomalia de um UE (30003);
  2. o TS pede previsões ao QP (30000) e responde ao AD (30004);
  3. o QP devolve a vazão prevista por célula (30002);
  4. se uma vizinha supera a servidora acima do limiar da A1 20008, o TS pede o handover.
- **Adaptador** (`scripts/closed_loop/ts_driver.py`):
  - **controle:** usa o caminho REST do próprio TS. O `HandOff` vira proposta `HANDOVER` do UE (`xapp_id` `traffic_steering`, `xapp_impl: original`);
  - **AD:** original desde 2026-11-22 (`anomaly_mode: ad_original`). O emulado, para o controle pareado, marca o UE cuja vazão média em 1 s fica abaixo de 50 % da taxa oferecida;
  - **QP:** por UE desde 2026-11-24 (`qp_mode: ue`, §A.6). O original e o emulado continuam disponíveis;
  - **A1:** o 20010 (tipo 20008, limiar em %) vai no início da execução;
  - **RMR:** `librmr_si` do O-RAN SC, com tabelas de rotas estáticas por processo.
- **Build** (`xapps-originais/ts/build.sh`): só o código gerado do protobuf é regenerado. O sha256 do `ts_xapp.cpp` é conferido.
- **Colisão do RMR 30000:** o TS usa 30000 para a lista de UEs, e a RDL, para as propostas. A tabela do TS só tem rota do 30000 para o adaptador. No testbed, cada processo precisa da própria tabela, e a RDL valida o esquema e o registro da xApp.
- **O TS não trata recusa:** no RIC ele não recebe resposta da RDL e repete o pedido. É comportamento do original.
- **Teste:** `tests/integration/test_ts_original.py`.

### 4.4 xApps próprias

- **RANSlicer-GreenRAN e EnergySaver-GreenRAN** (`src/greenran/`), e a **Rogue** (`reference-xapps/rogue-xapp/`).
- **qSlice** (`src/xapps/proprias.py`, `QSlice`): papel `xslice` do catálogo. É própria, e não derivada, porque não reproduz o agente PPO do xSlice (§10.16 e §10.19).
- **Load Balancer, Beamformer, ISAC Radar, eMBB Throughput** (D2); **CCO, escalonador por UE e MRO** (§10.17).
- **A3Probe** não é xApp de cenário: é a de teste do [pré-registro 24](preregistros/24_margem_a3.md), que baixa a margem do A3 em instantes sorteados. Roda sozinha, em `S5x00` e `S6Ex00`.

> **IMPORTANTE (2026-12-31, achado 124).** A Beamformer precisa atuar nos feixes de fato, e o cenário tem de permitir isso. Até esta data ela só ajustava a potência. A mudança está no ramo `feat/beamformer-feixes`, para não afetar as campanhas em andamento. O controle e as medidas de feixe foram validados no RIC real em 2026-12-31, uma execução por cenário.

O cenário decide o que ela ajusta: a largura do feixe da célula (S6F) ou o feixe de cada UE (S6G).

**Largura do feixe, por célula:**
- **O que ela muda:** a largura do feixe de cada célula, pelo número de colunas da antena que transmitem (`BEAM_COLUMNS`). A potência total não muda. Dobrar as colunas estreita o feixe na horizontal e dá 3 dB de ganho.
- **Regra:** SINR médio dos UEs já medidos abaixo de 10 dB, dobra as colunas, até o total da antena. Acima de 20 dB, volta à largura inicial. Espera 1 s entre dois pedidos da mesma célula, porque os feixes são refeitos a cada 100 ms.
- **Sem feixe ajustável no cenário, ela não propõe.** Isso vale para o S6, o S6E e a malha nativa: neles a antena tem um elemento só.
- **Conflito com a CCO e a EnergySaver:** deixa de ser direto (mesmo parâmetro) e passa a ser indireto. As três mudam a SINR, por parâmetros diferentes.
- **Cenário:** S6F ([03](03_cenarios_e_conflitos.md#s6f-o-s6-com-feixes)).

**O que o simulador e o RIC permitem controlar:**

| Item | Situação |
| :-- | :-- |
| Direção do feixe | sem grade, o 5G-LENA aponta um feixe para cada UE e o refaz a cada 100 ms. Com a grade (patch 0013), a RDL escolhe o feixe de cada UE |
| Largura do feixe | ajustável pelo RIC com o patch 0012 do NORI |
| Handover | a nova gNB usa o feixe certo para o UE que chega (achado 125, corrigido no 0012) |
| Feixes ao mesmo tempo | um por vez em cada portadora; MU-MIMO e mais de um feixe simultâneo não são simulados. UEs de feixes diferentes recebem símbolos diferentes |
| Teto de PRB por fatia | vale dentro dos símbolos de cada feixe, e não na célula inteira |
| Norma | o E2SM-RC v03.01 do NORI não tem controle de feixe; as ações 65004 e 65005 (estilo 2) são extensões do projeto, como a da margem do A3 |

- **Nome do mecanismo na norma:** ligar e desligar elementos da antena é a adaptação no domínio espacial do 3GPP Release 18 (economia de energia da rede). Aqui a potência total é mantida, e o objetivo é a cobertura.

**Feixe de cada UE, numa grade (`BEAM_INDEX`):**
- **Grade:** feixes fixos (DFT) sobre a antena de 4 por 8 elementos, 4 na vertical e 8 na horizontal. O índice é `linha × 8 + coluna`.
- **Início:** no acesso e no handover, a gNB dá ao UE o melhor feixe da grade. Depois disso, o feixe só muda por pedido.
- **Medida:** o KPM de cada UE traz o feixe em uso (`RF.serving.BeamIndex`) e a potência recebida nos 4 melhores e no em uso (`RF.L1RSRP.beam.<índice>`). Com o patch 0015, é calculada pelo canal simulado, com os caminhos refletidos, sem ruído nem interferência. Sem ele, só pelo caminho direto, e erra para UE sem visada ([achado 129](07_certificacao_e_achados.md)).
- **Regra da xApp:** pede a troca quando outro feixe chega ao UE com pelo menos 3 dB a mais por 0,4 s. Espera 1 s entre dois pedidos do mesmo UE.
- **Controle:** vai para um UE, pelo IMSI, como o handover. A gNB recusa feixe fora da grade e UE de outra célula.
- **Conflitos:** com a CCO e a EnergySaver, pela SINR, e com o handover do mesmo UE, pela vazão. Pedidos para UEs diferentes não disputam entre si.
- **Cenário:** S6G ([03](03_cenarios_e_conflitos.md#s6g-o-s6-com-grade-de-feixes)).

**Testes do simulador sem o RIC (2026-12-31):**

| Teste | Resultado |
| :-- | :-- |
| S6E, 2,4 s, programa em uso contra o novo | os cinco arquivos de saída são idênticos |
| S6F e S6G, 2,4 s | terminam sem erro |
| Dois UEs trocam de célula, feixe do 5G-LENA | um deles fica em cerca de 0,5 Mb/s na nova célula |
| O mesmo, com a largura de 8 colunas ou com a grade | os dois chegam aos 14 Mb/s oferecidos na nova célula |

**Validação no RIC real (2026-12-31):** uma execução de 15 s simulados por cenário, semente 34000, RDL-N1 e RDL-N2 (N12), seis xApps, commit `424e5ff2`. Fica fora de qualquer comparação.

| Medida | S6F | S6G |
| :-- | --: | --: |
| Execução válida, na primeira tentativa | sim | sim |
| Janelas decididas | 74 | 74 |
| Controles de feixe pedidos, aceitos e confirmados pela gNB | 8 | 10 |
| Controles de feixe aplicados pelo simulador | 8 | 10 |
| Feixe pedido visto no KPM em até 0,4 s | não se aplica | 10 |
| Comandos de ação no PCAP iguais ao registro da RDL | 41 de 41 | 44 de 44 |
| Conflitos indiretos com pedido de feixe, decididos na RDL-N1 | 39 | 20 |
| Tempo de decisão, mediana | 2,4 ms | 2,6 ms |

- **S6F:** os 8 pedidos vieram de um defeito da Beamformer, e não de cobertura ruim (achado 126). O controle funciona, mas depois da primeira medida o SINR médio por célula ficou entre 10,6 e 35,2 dB, acima do limite de 10 dB.
- **S6F repetido com a correção** (mesma semente, commit `c829334e`): válido, com 74 janelas e 33 de 33 comandos iguais no PCAP. A Beamformer não pediu nenhuma mudança, porque o SINR médio dos UEs medidos nunca ficou abaixo de 12,2 dB em nenhuma célula. **Do jeito que está, o S6F não gera conflito de feixe.**
- **S6G:** os 10 pedidos são de UEs que andam, e em todos o feixe novo chegava pelo menos 3 dB mais forte. Mesmo assim, o SINR 0,4 s depois caiu em 6 das 9 trocas que tinham medida antes. É uma execução só e não mostra a causa; a campanha do [pré-registro 35](preregistros/35_s6g_troca_de_feixe.md) mediu o efeito, com e sem a troca.
- **Campanha do S6G (2027-01-01):** com a troca, o SINR dos UEs que andam caiu 4,6 dB na média de cinco sementes. A causa é o cenário: o canal não acompanha o UE, mas a medida de feixe sim ([achado 128](07_certificacao_e_achados.md)). **Os dados do S6F e do S6G anteriores à correção não servem para avaliar feixe com UEs que andam.**
- **Correção do canal e da medida:** patches 0014 e 0015, com a validação e o teste abaixo.
- **Decisão mais lenta:** a da primeira janela, com 5,5 s no S6F e 6,1 s no S6G. A simulação espera a RDL, então isso não atrasa a rede simulada.

**Validação do canal e da medida corrigidos no RIC real (2027-01-01):** uma execução do S6G, 15 s simulados, semente 34100, RDL-N1 e RDL-N2 (N12), seis xApps, commit `24f812c1`. Fica fora de qualquer comparação entre regras.

| Medida | Canal parado (2026-12-31, semente 34000) | Canal corrigido (semente 34100) |
| :-- | --: | --: |
| Execução válida, na primeira tentativa | sim | sim |
| Janelas decididas | 74 | 74 |
| Trocas de feixe pedidas, aceitas e confirmadas pela gNB | 10 | 8 |
| Feixe pedido visto no KPM em até 0,4 s | 10 | 8 |
| Comandos de ação no PCAP iguais ao registro da RDL | 44 de 44 | 38 de 38 |
| Trocas com SINR medido antes e depois | 9 | 8 |
| Trocas em que o SINR subiu | 2 | 7 |
| Mudança do SINR, média | −3,9 dB | +6,5 dB |
| Mudança do SINR, mediana | −7,1 dB | +5,2 dB |
| Tempo de decisão, mediana | 2,6 ms | 3,5 ms |

Descrição: a mudança do SINR é a média do segundo seguinte à troca menos a média das três leituras anteriores, no mesmo UE e na mesma célula.

- **O canal e a medida funcionam com o RIC:** o feixe que a Beamformer pede agora chega mais forte ao UE.
- **Limite:** é uma execução por versão, com sementes diferentes e sem braço sem a troca. O SINR também muda porque o UE anda. O efeito da troca foi medido na campanha abaixo.
- **Primeira janela:** levou 10,0 s para decidir, com a simulação parada à espera. As 74 janelas foram completas.

**Campanha do S6G com o canal corrigido (2027-01-02, [pré-registro 36](preregistros/36_s6g_troca_canal_corrigido.md)):** 10 execuções de 30 s no RIC real, cinco sementes, RDL-N1 e RDL-N2 nos dois braços. Todas foram válidas na primeira tentativa.

| Troca menos fixo, média das sementes | Canal parado (pré-registro 35) | Canal corrigido (pré-registro 36) |
| :-- | --: | --: |
| SINR dos UEs que andam | −4,6 dB | +4,1 dB |
| Ganho prometido pela medida, com feixes diferentes | +16,7 dB | +9,9 dB |
| Ganho obtido no SINR, com feixes diferentes | −10,0 dB | +8,0 dB |
| Trocas que pioraram o SINR no segundo seguinte | 57 de 81 | 21 de 76 |
| Satisfação | −0,008 | +0,007 |

Descrição: cada coluna compara os dois braços da própria campanha. As duas campanhas têm canal e sementes diferentes, e por isso uma não se compara com a outra execução a execução. Nenhuma das duas diferenças de satisfação conta como melhora ou piora pelas margens registradas.

**Teste do canal e da medida de feixe, sem o RIC (2027-01-01):** só os 6 UEs que andam, com tráfego leve, 10 s simulados e sementes 1 a 5 (1 a 3 no S6F), 61 simulações. A regra da Beamformer roda dentro do simulador. As amostras são de 200 em 200 ms, a partir do segundo 2. Com a mesma semente, todos os braços têm o mesmo canal. É um teste do simulador, e não evidência da RDL.

O feixe que a medida aponta é o melhor no canal? (S6G, sem troca de feixe)

| Canal e medida | Canal refeito pelo UE | Com visada: acerto | Com visada: perda média | Sem visada: acerto | Sem visada: perda média |
| :-- | --: | --: | --: | --: | --: |
| Canal parado (como no pré-registro 35) | 0 % | 44,0 % | 4,1 dB | 21,3 % | 6,5 dB |
| Só o atributo do ns-3 | 30,0 % | 70,3 % | 7,5 dB | 9,4 % | 9,6 dB |
| Patch 0014 | 0 % | 97,7 % | 0,02 dB | 7,7 % | 9,0 dB |
| Patches 0014 e 0015 | 0 % | 100 % | 0 dB | 100 % | 0 dB |

Com o 0015, o acerto é de 100 % por construção: a medida e a conferência usam o mesmo canal. O que mostra se ela serve é o SINR.

Trocar o feixe ajuda? Diferença entre trocar e não trocar, no mesmo UE, célula e instante, quando os feixes diferem:

| Canal e medida | UEs | Amostras | Ganho prometido pela medida | Ganho no canal | SINR | SINR por semente (1 a 5) |
| :-- | :-- | --: | --: | --: | --: | :-- |
| Canal parado | os do S6G | 523 | +12,6 dB | −6,4 dB | −4,9 dB | −10,6, −2,1, +2,9, −11,8, −8,8 |
| Patch 0014 | os do S6G | 462 | +13,4 dB | +10,3 dB | +10,4 dB | +8,3, +13,3, +11,8, +5,5, +10,0 |
| Patches 0014 e 0015 | os do S6G | 553 | +10,1 dB | +10,1 dB | +10,2 dB | +11,2, +15,3, +8,9, +0,9, +13,8 |
| Patch 0014 | todos sem visada | 507 | +12,4 dB | −3,7 dB | −2,3 dB | −10,0, +4,7, −9,2, −1,2, −1,3 |
| Patches 0014 e 0015 | todos sem visada | 344 | +5,7 dB | +5,7 dB | +5,1 dB | +2,2, +6,3, +5,5, +5,7, +3,9 |

- **Sem visada, a medida nova resolve:** a troca passa de −2,3 para +5,1 dB, e melhora o SINR nas cinco sementes. No S6G normal, as amostras sem visada vão de −2,1 dB (21 amostras) para +7,1 dB (104).
- **Com visada, nada muda na média:** +11,0 dB com a medida antiga e +10,9 dB com a nova.
- **Medida nova contra a antiga, as duas com a troca:** com todos os UEs sem visada, a nova dá +6,8 dB de SINR, de +4,1 a +8,4 dB por semente.
- **Limite da medida:** é ideal, sem ruído nem interferência. Numa rede real, o ganho seria menor.
- **S6F:** o feixe é apontado para a posição do UE, e o 0015 não muda isso. Com visada, deveria dar 9,0 dB; dava 6,3 dB com o canal parado e dá 8,7 dB com o 0014. Sem visada, dá 3,1 dB.
- **Outros cenários:** sem o campo `atualizacaoCanalMs`, o 0014 não muda nada. O 0015 só vale com `gradeFeixes`: a saída do S6F reduzido foi idêntica com e sem ele.
- **Primeira versão do teste, substituída:** ela dava +5,3 dB para a troca com o 0014 (−3,2 dB sem visada). Os braços com e sem troca tinham canais diferentes depois da primeira troca, porque o 0014 deixava o ns-3 sortear de novo o canal entre UEs que andavam mais de 1 m. O patch e a sonda foram corrigidos no mesmo dia.
- **Como repetir:** `simulations/nori/teste_canal/rodar.sh`, dentro do pod do NORI.

- **Limite:** o RSRP que decide o handover não inclui o ganho do feixe ([09](09_bancada_nori.md)). Estreitar o feixe muda a SINR e a vazão, e não a escolha da célula.

## 5. Mapeamento dos `xapp_id` do catálogo

| `xapp_id` | Cenários | Quem faz o papel na malha fechada | Parâmetro |
| :-- | :-- | :-- | :-- |
| `xslice` | S0, S1, S2, S3, S6, S7, S8, S12, S14 | qSlice (própria) | `PRB_QUOTA` |
| `traffic_steering` | S2, S4, S5, S9, S10, S11, S13, S15, G2 | `ric-app-ts` original | `HANDOVER` |
| `energy_saving` e `_ru0`/`_ru1` | S0, S1, S3, S4, S6, S9, S10, S12, S13, S15, G1, G2 | EnergySaver-GreenRAN | `HANDOVER`, `CELL_STATE`, `TX_POWER` |
| `ranslicer` | G1 | RANSlicer-GreenRAN | `PRB_QUOTA` |
| `rogue_xapp` | S7, S15 | Rogue (teste de segurança) | vários, fora dos limites |
| `fault_injector` | S13 | evento do cenário, não é xApp | `CELL_STATE` |
| `load_balancer` | S5, S6, S11 | própria | `HANDOVER` |
| `beamformer` | S6, S6F, S6G | própria | `BEAM_COLUMNS` no S6F; `BEAM_INDEX` no S6G; `TX_POWER` nas execuções até 2026-12-31 (§4.4) |
| `isac_radar` | S6, S14 | própria | `PRB_QUOTA` |
| `embb_throughput` | S8 | própria | `PRB_QUOTA` |
| `cco` (só malha fechada) | S4, S6 | própria | `TX_POWER` |
| `ue_scheduler` (só malha fechada) | S1 | própria | `SCHEDULER_WEIGHT` |
| `mro` (só malha fechada) | S5 | própria | `A3_OFFSET` |

O conflito deixa de ser montado à mão: aparece ou não conforme o que as xApps propõem diante do KPM. O catálogo fixa topologia, tráfego, xApps presentes e parâmetros delas.

## 6. Dependências

As fontes originais ficam em `~/xapps-originais/` no WSL, fora do repositório, nos commits citados acima. O sha256 de cada arquivo está no `SOURCE.md`. Instalação no [04](04_instalacao_e_operacao.md).

## 7. Decisões do autor (2026-11-12)

| # | Decisão |
| :-- | :-- |
| D1 | Energia no G1 e no G2 com a EnergySaver-GreenRAN. Desde 2026-11-13, também nos cenários S, pelo defeito do ES Orange (§4.2) |
| D2 | `load_balancer`, `beamformer`, `isac_radar` e `embb_throughput` são **xApps próprias** que leem o KPM |
| D3 | AD e QP **emulados no adaptador**. Substituída em 2026-11-22 pelos originais treinados (§10.18); a emulação ficou para o controle pareado |
| D4 | O PPO do xSlice parte de um modelo pré-treinado em aquecimento, congelado nas campanhas |
| D5 | Cenários que perdem o conflito com os originais mudam de parâmetro. Os derivados em Python ficam no repositório |
| Ordem | Os pré-registros 12 (energia, doc 10, Parte A) e 13 (calibração, doc 02, Parte C) rodam já em malha fechada |
| Derivados | **Controle pareado** só para o Traffic Steering, com `xapp_impl: derivado` no manifesto; nunca conta como execução com o original. **Ponte para o testbed** com OSC RIC, onde as xApps do FlexRIC não rodam |

### 7.1 xApps do FlexRIC no RIC Near-RT do O-RAN SC (decisão de 2026-11-13)

O xSlice e o ES Orange usam a API E42 do FlexRIC e não rodam no OSC como estão. A solução é a biblioteca `libe42_shim`, com a mesma API e dois backends, sem mudar as xApps:

- **ns-3 (simulação):** usa o KPM do orquestrador e converte o controle em proposta.
- **OSC (testbed srsRAN):** subscrição pelo Subscription Manager, indicações por RMR 12050 e controle por RMR 12040, interceptado pela RDL.

**O que cada original exige no testbed com OSC:**

| xApp | Precisa de | Limite conhecido |
| :-- | :-- | :-- |
| Traffic Steering | xApps QP, AD e RC; KPM numa base de séries temporais; A1 20008; rotas RMR separando os dois usos do 30000 | nenhum |
| xSlice | backend OSC do shim, agente `GNNRL/` e SQLite do FlexRIC; E2SM-KPM e E2SM-RC no srsRAN | o testbed **não terá fatiamento**: só funciona com o teto de PRB da célula (P3) ou com fatias (P4) |
| ES Orange | backend OSC do shim; E2SM-KPM e E2SM-RC no srsRAN | o **desligamento de célula não tem canal** no srsRAN nem no OAI: volta `UNSUPPORTED` |
| Todas | RDL e governança (chart `ric-governance`) | — |

## 8. Implementação

O orquestrador, o shim, o adaptador do TS e as xApps próprias entraram em novembro de 2026. O teste de integração da cadeia previsto no plano (`test_cadeia_malha_fechada.py`) não foi escrito; quem confere a cadeia, em cada execução, é o `scripts/closed_loop/verificar_cadeia.py` (§10.1). No gate da E1, o S9 em passo travado com as propostas do catálogo ficou idêntico byte a byte à execução `nr_S9_B3_seed11001`.

**ES Orange × xApps próprias de energia:**

| Aspecto | ES Orange (original) | EnergySaver-GreenRAN |
| :-- | :-- | :-- |
| Critério | no máximo 1 UE já visto na célula; o registro nunca diminui | carga atual e esperada na próxima hora abaixo do limiar, com vizinha capaz de absorver |
| Ações | `HANDOVER` por UE e `CELL_STATE` 0 | `HANDOVER`, `CELL_STATE` 0 e 1, `TX_POWER` |
| Religa a célula | não | sim |
| Trata recusa da RDL | não | sim |
| Limites | 20 UEs por célula, 10 células | nenhum |

A derivada em Python (`reference-xapps/energy-saving`) só propõe `TX_POWER` pela carga da célula: 30 dBm abaixo de 10 % e 43 dBm acima de 40 %.

### 8.1 Piloto exploratório (sementes 16901 e 16902, 2026-11-13/14)

Nove cenários (G1, G2, S9–S15) × B0/B3. Resultados retirados (ver a situação no início). O que ficou em uso:

- **Sem ajuste para forçar conflito:** cenário em que os braços coincidem é relatado assim.
- **RANSlicer:** banda morta, intervalo mínimo e histerese, porque oscilava.
- **Regra do AD emulado** (decisão do autor, 14/11): taxa oferecida, 50 % em 1 s. O limiar absoluto marcava todos os UEs do S9 em toda janela.

## 9. Rascunho do pré-registro 11

Substituído pelo pré-registro 11 (fora do repositório) de 2026-12-14, que é o que vale. O rascunho nunca foi registrado. O item 5 dele (determinismo) está no §3.3. Três pontos dele seguem em uso no código e no relato:

- **B3S:** B3 com `enforce_slew_rate` (no máximo 3 dB em `TX_POWER` e 30 pontos em `PRB_QUOTA` por mudança), para ablação.
- **Declarações:** uma só xApp original (o `ric-app-ts`); prioridades fixadas pelo projeto (TS 80, RANSlicer 90, eMBB Throughput 60); hora fixa da EnergySaver (`hour: 2`), que favorece a ação de energia; ISAC Radar como gerador periódico (teto de 40 % a cada 5 s, prioridade 85).
- **Contagem de conflitos:** resoluções com a Rogue ou com o `fault_injector` ficam fora da contagem entre xApps legítimas.

## 10. Ciclo da cadeia igual ao NORI S8 (decisão do autor de 2026-11-14: híbrido A + C)

O ciclo de referência é o da bancada NORI: E2 Setup → subscrição → KPM_t0 → proposta → decisão → RIC Control → ACK → KPM_t1 → efeito. A cadeia E2 real só existe no NORI, com um gNB e só cota de PRB. Os cenários nativos têm de 2 a 4 gNBs. Por isso há duas formas: **A** no ns-3.48 e **C** no NORI.

### 10.1 A: mesmo ciclo no ns-3.48 multicelular

| Etapa NORI S8 | Na malha fechada (A) | Evidência por execução |
| :-- | :-- | :-- |
| E2 Setup | o HELLO do ns-3 vira um `E2SetupRequest`/`Response` por gNB (nó `gnb_<i>`), com as RAN Functions KPM (2) e RC (3) e os parâmetros RC atuáveis | `raw/e2_chain.jsonl` (`e2_setup`) |
| Subscrição KPM | cada xApp do cenário assina o KPM de cada nó (período = janela de decisão), com `RICrequestID` próprio | `subscription` |
| KPM_t0 (Indication) | a cada janela, uma Indication por nó, numerada, entregue às xApps assinantes | `indication` / `kpm_t0` |
| Proposta | a proposta da xApp no esquema do RMR 30000 | `proposal` |
| Decisão | `RDLDecision` com identificador de correlação gravado **antes** do despacho | `decision` |
| RIC Control Request | uma por ação, com `RICrequestID`, RAN Function 3 e cabeçalho e mensagem E2SM-RC codificados pelo codec da RDL (`src/e2/rc_encoder.py`, `src/e2/e2ap/control.py`); grava o hex e o sha256 dos bytes e decodifica de volta antes de entregar ao ns-3 | `control_request` |
| ACK / Failure | o ns-3 devolve o resultado de cada controle na Indication seguinte: `APPLIED` e `NO_EFFECT` → `RICcontrolAcknowledge`; `REJECTED_*` e `UNSUPPORTED` → `RICcontrolFailure` com a causa; sem resultado em 5 s simulados → `timeout`. `RICrequestID` duplicado com controle pendente é recusado | `control_ack` / `control_failure` / `control_timeout` |
| KPM_t1 | a primeira Indication do nó depois do ACK, com a verificação do estado aplicado: `PRB_QUOTA` → utilização de PRB e vazão da célula; `TX_POWER` → `tx_power_dbm`; `CELL_STATE` → `sleeping`; `HANDOVER` → célula servidora do UE | `kpm_t1` |
| Encerramento | contagem dos papéis `e2_setup`, `subscription`, `kpm_t0`, `control_request`, `control_ack`, `kpm_t1` (os mesmos do `scripts/certification/e2_pcap_dissect.py`), conferência de hashes e veredito da cadeia | `scripts/closed_loop/verificar_cadeia.py` |

- **Limite declarado:** sem SCTP, RIC e RMR; o transporte continua sendo o socket Unix em passo travado. Os bytes E2AP/E2SM-RC são do codec local, que, como no NORI, ainda não foi validado contra o ASN.1 oficial: provam autoconsistência, não interoperabilidade.
- **Critério da cadeia (fail-closed):** toda execução precisa de `e2_setup` para cada gNB, `subscription` para cada xApp × nó, Indication em toda janela, e todo `control_request` com `control_ack`, `control_failure` ou `control_timeout`; todo ACK de ação com efeito esperado precisa de `kpm_t1` com o estado aplicado.

### 10.2 C: malha fechada na bancada NORI com E2 real (S8)

As xApps rodam como pods, assinam o KPM pelo SubMgr e propõem pelo RMR 30000. A `kpm-probe` com `RC_DECISION=xapps` junta as propostas entre duas Indications (período de 1 s), decide com o baseline da execução e envia o E2SM-RC pelo RMR 12040.

**Limites:** na época, o KPM do NORI trazia `DRB.UEThpDl` sempre 0, corrigido depois pelo patch 0002 ([09 §2](09_bancada_nori.md)). O WSL não comporta o NORI e o ns-3.48 ao mesmo tempo.

### 10.3 Ordem

A primeiro, depois C. As duas estão concluídas (§10.5 e §10.6).

### 10.4 Painel de fim de campanha

`scripts/closed_loop/resumo_campanha.py` lê só os artefatos de cada execução e grava `painel.md` e `painel.json` em `reports/avaliacao/painel_<campanha>_<semente>/`. Campo não registrado aparece como "não registrado", nunca como zero.

| Bloco | O que mostra | Fonte |
| :-- | :-- | :-- |
| Execuções | cenário × baseline × semente, status, duração, commits | manifesto |
| Rede | gNBs, UEs registrados (conectados), handovers observados no KPM, ping-pong (volta à célula em ≤ 5 s), janelas com célula dormindo, mudanças de potência | `closed_loop_log.jsonl` (KPM) |
| Mensagens | Indications KPM, propostas das xApps (RMR 30000) por xApp e parâmetro, recusas devolvidas, políticas A1 por tipo e caminho (rApp RO → A1 → RDL, RANSlicer, EnergySaver, TS) | `closed_loop_log.jsonl` |
| Cadeia E2 | E2 Setup, subscrições, KPM_t0, decisões, RIC Control Request, ACK, Failure (por causa), timeout, KPM_t1 e veredito | `e2_chain.jsonl` + `verificar_cadeia.py` |
| Conflitos | mesma janela e em sequência, pares e recursos, resoluções da RDL por estratégia (TVS/EEVS) e por tipo (direto, indireto, entre células), oscilações (inversões em TX_POWER e PRB_QUOTA) | log de janelas e de atuação |
| Controle da RAN | ações por parâmetro e status, ajustes por gNB | `rdl_actuation_log.csv` |
| Regras e grafo | janelas decididas por regra do baseline, consultas e escritas no grafo de conhecimento | decisão por janela (o grafo passa a contar consultas depois da 2ª rodada do piloto) |
| xApps originais | TS: anomalias (30003), predições (30002), HandOff REST, mantidos na servidora, A1 20008 | `logs/xapp_traffic_steering.log` |
| KPIs | vazão e atraso médios por execução | `rdl_kpi_timeseries.csv` |

### 10.5 Estado em 2026-11-14

- **Ação que o codec não codifica não é despachada:** volta à xApp como recusa (`control_failure`, causa `codec`). É o caso das propostas da Rogue a 45 dBm, porque o perfil RC vai até 43 dBm.
- **Grafo de conhecimento:** nas decisões por janela, a RDL-N1 grava no grafo, mas só o caminho sob demanda o consulta.

### 10.6 C executado: S8 na bancada NORI com xApps reais e E2 real (2026-11-18)

Execuções `nori_S8_B0_xapps_seed9205` e `nori_S8_B3_xapps_seed9206` (commit `0a0bdb2`), repetidas depois da correção do ACK como `9207` e `9208`.

- **Cadeia E2 completa** no PCAP, confirmada pelo tshark.
- **B0:** os 3 pedidos foram à RAN, na ordem (eMBB em 35, 80 e 90 %).
- **B3:** a RDL-N1 detectou o conflito direto (RANSlicer × `embb_throughput`) e escolheu o RANSlicer (90 %) pelo TVS. Um Control, com ACK em 1,9 ms; a outra xApp recebeu `NOT_SELECTED`.
- **Efeito no B3:** a vazão da URLLC caiu de 129,5 para 37,5 Mb/s (−71 %). O RANSlicer pediu o máximo porque o KPM trazia vazão por UE igual a 0, e nenhuma xApp defendeu a URLLC. A arbitragem foi correta diante do que foi proposto; o dano veio da entrada degenerada.
- **ACKs perdidos:** com duas xApps, o RtMgr da Release I gera uma rota −1 de ACK por xApp, e o E2Term entrega cada ACK a uma delas. Na época, as proponentes repassavam o ACK à `kpm-probe` (commit `6409530`). A solução atual é o RtMgr corrigido ([01 §B.6](01_componentes_e_fluxos.md)).
- **Certificador:** avalia só o primeiro Control, e dá `INCONSISTENT` quando um segundo Control muda as cotas na janela medida.
- **Operação:** a subscrição das proponentes precisa diferir da subscrição da `kpm-probe`. Fundidas, as Indications chegam só a uma delas. Depois de reiniciar o WSL, reinicie o RtMgr e as xApps.

### 10.7 S0–S7 em malha fechada: o que mudou para rodar (2026-11-18)

- **Taxa oferecida** por UE no HELLO do ns-3 (`ue_offered_mbps`), somada dos `UdpClient` de cada UE.
- **B3S** no orquestrador (`--baseline B3S`, §9).

### 10.8 Tráfego e canal de S1, S2, S4 e S5 para a malha fechada (2026-11-18)

**Por que as xApps não propunham:** no canal padrão do 5G-LENA, todo UE mede a mesma RSRP em todas as células (−34,06 dBm). Também não havia sobrecarga, classe URLLC nem vizinhas declaradas.

O ajuste vale só na malha fechada (`ns3_args` e `topology` no `closed_loop.json`); a malha aberta não muda:

| Cenário | Programa | Opções na malha fechada | Para quê |
|---|---|---|---|
| S1 | `scenario_rdl_direct_prb_conflict.cc` | `--channel=UMa --urllcUes=6`; `ue_sst_counts [[6,2],[14,1]]` | 6 UEs URLLC (128 B a cada 1 ms) dão à xApp do papel `xslice` (hoje a qSlice) uma fatia a proteger |
| S2 | `scenario_rdl_tvs_conflict.cc` | `--channel=UMa`; vizinhas gNB0↔gNB1 | RSRP diferentes por célula para o TS |
| S4 | `scenario_rdl_ts_vs_energy.cc` | `--channel=UMa --heavyIntervalMs=1 --ueRhoMax=170 --simTime=60`; vizinhas | macro sobrecarregada (30 UEs a 1024 B/1 ms), UEs ao alcance da small cell (a 200 m) e tempo para a permanência mínima da EnergySaver |
| S5 | `scenario_rdl_temporal_pingpong.cc` | `--channel=UMa --udpIntervalMs=1 --ueBoxXmin=20 --ueBoxXmax=90`; vizinhas | 24 UEs a 512 B/1 ms concentrados perto da gNB0 (gNBs em x = 0 e 150 m), para haver desequilíbrio de carga |

O S5 mudou depois: UEs entre x = 10 e 60 m (§10.9), metade andando a 5 m/s e `--handoverAlgo=mro` (§10.15 e §10.17).

### 10.9 Alvo por UE no handover e segundo ajuste do S5 (2026-11-19)

- **Problema:** o TS pede um handover por UE, e a RDL arbitrava por (nó, parâmetro). Só um pedido por célula passava, e a histerese barrava os seguintes. O B1 e o B2 já usavam o UE no alvo.
- **Correção:** o handover de um UE identificado tem alvo próprio (`HANDOVER#ue<i>`), da Percepção ao Refinement. Sem UE, o alvo é o parâmetro. O catálogo não traz UE, então a malha aberta decide como antes.
- **Arbitragem do S5:** o EEVS ponderava só a prioridade e deixava o TS (80) desfazer o handover do Load Balancer (70). O §10.10 trata isso.

### 10.10 Proteção da ação recente no ping-pong (2026-11-19)

- **Regra:** a volta de um handover confirmado há menos de 5 s é recusada, salvo se a prioridade dela superar a do confirmado em pelo menos 20 pontos (`pingpong_override_margin`). A recusa entra no log como `PINGPONG_GUARD`.
- **Handover confirmado é evento, não estado:** não forma mais conflito indireto com propostas posteriores do mesmo nó.
- **Malha aberta:** os 36 cronogramas do B3 e do B3A ficaram idênticos.
- **Limite encontrado:** a proteção também segura a ação de uma xApp mal calibrada, como o Load Balancer antes do §10.11.

### 10.11 Load Balancer transfere só parte dos UEs (2026-11-19)

Com mais de 30 pontos de diferença de carga, ele escolhe os UEs de menor diferença de RSRP, move metade da diferença de carga (de 1 a 4 UEs) e faz um pedido por UE.

### 10.12 Rodada S1, S2, S4 e S5 com B0 e B3 (semente 16907, 2026-11-20)

Resultados retirados. A rodada mostrou que o Load Balancer aceitava vizinha até 10 dB mais fraca, corrigido no §10.13.

### 10.13 Load Balancer não transfere UE para vizinha muito mais fraca (2026-11-20)

O limite `lb_max_rsrp_gap_db` passou de 10 para 3 dB, na ordem do offset usual do evento A3; é escolha do projeto, não de norma.

### 10.14 S5 com as duas células carregadas: varredura da faixa dos UEs (2026-11-20)

**Critério de conflito legítimo** (`avaliar_pingpong.py`): ao menos uma volta do mesmo UE em até 5 s em que as duas ações eram justificadas pela regra de quem as pediu, e nenhuma perda de conexão em até 3 s.

A varredura da faixa de posição dos UEs (10–70 a 10–85 m) levou à escolha de 10–85 m. Os resultados foram retirados.

**Defeito encontrado e corrigido:** a regra `HANDOVER_PING_PONG` comparava só o par de células, e recusava a transferência de um UE por causa do handover de outro. Agora exige o mesmo UE quando os dois handovers trazem o UE (`src/core/inter_cell.py`, `pair_conflict`). A malha aberta não muda.

### 10.15 S5 com UEs em movimento e primeira rodada com RDL-N1 e RDL-N2 juntas (2026-11-21)

**Mobilidade** (`scenario_rdl_temporal_pingpong.cc`): `--ueSpeed`, `--ueMovingFraction`, `--ueMoveXmin` e `--ueMoveXmax`. Com velocidade 0, a saída é idêntica byte a byte à anterior. O cenário contorna um defeito do ns-3.48, em que chamar `GetPosition` antes de inserir os pontos desloca o início da trajetória.

Os resultados da rodada (semente 16907) foram retirados.

### 10.16 Campanha `cl_n12` abortada e correções das xApps (2026-11-21)

A `cl_n12` foi interrompida a pedido do autor e descartada. Correções feitas depois da comparação entre xApps originais e próprias:

| xApp ou componente | Problema | Correção |
| :-- | :-- | :-- |
| xSlice derivado → **qSlice** | o teto oscilava entre 25 e 80 % a cada ~1,4 s, e a xApp parava de propor depois de uma recusa | xApp própria; relaxa só com o atraso abaixo de 0,7 × limite por 5 janelas (até 40, se relaxar recriar o risco); a recusa devolve o estado anterior |
| Fatia de cada UE | vinha do `closed_loop.json` | o ns-3 a reporta no KPM (`sst`) |
| EnergySaver-GreenRAN | a "redução" fixa para 30 dBm era um aumento: o 5G-LENA transmite a 4 dBm | alvo ao menos 3 dB abaixo da potência medida; a restauração volta à potência medida antes |
| Beamformer | nominal e máximo iguais: nunca propunha | nominal medido no KPM; máximo = nominal + 6 dB, até 43 dBm |
| RANSlicer-GreenRAN | vazão 0 no NORI parecia risco permanente | vazão 0 com PRB em uso é medida ausente: a célula não é decidida |
| Load Balancer | sem critério reconhecível | condição A3 com CIO de 3 dB mantida por 640 ms; ramo de teto de PRB desligado |
| Painel | Rogue e `fault_injector` inflavam a contagem | contagens separadas |

**Regras do autor para as rodadas seguintes:** só como projeto multinível, com todos os componentes; 5 sementes; saída pelo painel do §10.4.

### 10.17 Pendências resolvidas e xApps novas: CCO, escalonador por UE e MRO (2026-11-21)

**Pendências:**
- **Cronogramas antigos do S15 no `test_schedule_replay.py`:** a regra do §10.10 mudou a decisão. O teste aceita, nessas execuções, só cotas de PRB a mais.
- **`repo_dirty` falso:** vinha do CRLF do Windows; a consulta usa `core.autocrlf=true`.
- **Recusa sem conflito:** agora vai ao log (`rejections`, com motivo e detalhe).

**xApps novas** (próprias, sem código público de referência):

| xApp | Parâmetro | Regra | Cenários | Conflito que cria |
| :-- | :-- | :-- | :-- | :-- |
| CCO (`cco`, prioridade 75) | `TX_POWER` | mais de 20 % dos UEs na borda (SINR < 0 dB ou RSRP < −115 dBm): sobe 3 dB, até 6 dB acima da inicial; com cobertura folgada, volta um passo. Uma proposta a cada 2 s | S4 e S6 | direto com a EnergySaver e o Beamformer |
| Escalonador por UE (`ue_scheduler`, prioridade 65) | `SCHEDULER_WEIGHT` | índice de Jain abaixo de 0,6: peso 20; acima de 0,9 com carga acima de 80 %: peso 100 | S1, com `--scheduler=pf` | indireto com a qSlice e a EnergySaver |
| MRO (`mro`, prioridade 70) | `A3_OFFSET` | em 10 s, conta handovers prematuros e tardios por célula; a cada 5 s, ajusta a margem 1 dB (0 a 10) | S5, com `--handoverAlgo=mro` | indireto com o Load Balancer e o TS |

**No ns-3:**
- `SCHEDULER_WEIGHT` vira o índice de justiça do PF (`RdlSchedulerOfdmaPF`); com Round Robin, volta `UNSUPPORTED`.
- `A3_OFFSET` usa `RdlMroHandoverAlgorithm`: a gNB só pede o handover se a vizinha superar a servidora pela margem da célula. O A3 do 5G-LENA não serve, porque fixa a histerese no início.
- Num nó real, o `A3_OFFSET` só é despachado se o nó anunciar o parâmetro.

**Originais baixadas** em `~/xapps-originais/`: `ric-app-ad` (`350a975`) e `ric-app-qp` (`9c6dfa7`), integrados no §10.18; `usnistgov/ns3-oran` (`5e60f2d`), só LTE e para o ns-3.42, não usado; xSlice com `GNNRL/` (`87db3bd`), não integrado (§4.1).

### 10.18 AD e QP originais treinados com aquecimento do ns-3 (decisão do autor, 2026-11-22)

O AD e o QP originais fazem os papéis antes emulados. São treinados com o próprio código, sobre execuções de aquecimento que nunca entram em campanha, e ficam congelados.

- **Aquecimento `aq_adqp`:** S2, S4 e S5 × N12 × sementes 16801–16805, 15 execuções. Treino com 16801–16804 e validação com 16805.
- **Dados** (`adqp_dados.py`, no papel do InfluxDB): AD, uma linha por UE e janela, com os nomes de coluna do conjunto da Viavi; QP, uma linha por célula e janela, com os bytes de descida e de subida.
- **Rótulo de validação do AD:** a regra D3 (vazão média em 1 s abaixo de 50 % da oferecida), porque o ns-3 não tinha rótulo. O §10.24 acrescentou rótulo real.

**Treino** (`scripts/closed_loop/treinar_ad_qp.py`; sha256 de tudo em `experiments/training/ad_qp/manifest.json`):

| Item | Valor |
| :-- | :-- |
| Execuções de aquecimento | 15 de 15 com `SUCCESS` (S2, S4 e S5 × N12 × 16801–16805) |
| AD, linhas de treino (16801–16804) | 62.630 |
| AD, linhas de validação (16805) | 15.741 |
| AD, variáveis escolhidas pelo pré-processamento original | `du-id`, `RRU.PrbUsedDl`, `DRB.UEThpDl`, `x`, `y`, `RF.serving.RSRP`, `RF.serving.RSRQ`, `RF.serving.RSSINR` |
| AD, modelo escolhido pela busca original (50 sorteios) | Isolation Forest com `contamination` 0,27, `n_estimators` 700, `max_samples` 0,005 |
| AD, F1 macro na validação | 0,569 |
| AD, linhas anômalas na validação (regra D3) | 12,4 % |
| AD, linhas que o modelo marca como anômalas na validação | 20,7 % |
| QP, modelos por célula | nenhum: `c1` e `c2` falham com `ValueError: Invalid input, x is constant` |

- **AD:** marca mais linhas que a regra D3, e é com ele, sem ajuste, que o TS roda. O script fixa a semente da busca (16800), que o original não fixa.
- **QP sem modelo:** o teste de estacionariedade do original rejeita a subida constante. Ele repete o último valor da célula.
- **Ordem dos valores:** o QP responde `[UL, DL]`, e o TS lê o primeiro como descida. O adaptador entrega `[DL, UL]`; é código de ligação, declarado.
- **Consequência:** o TS compara o tráfego da célula, e não a vazão que o UE teria nela, e tende a escolher a célula mais carregada. O §A.6 trata isso.
- **Execução:** `ad_qp_server.py`, no venv `~/.venvs/oransc-aiml` (Python 3.11 e as versões da época dos originais). O cabeçalho do log registra o modo e os sha256 (`driver_provenance`).
- **Fora do git:** o modelo do AD (~11 MB) e os dados (~12 MB). O manifesto está no git, e o treino é reprodutível.

### 10.19 URLLC Slice Guard passa a se chamar qSlice (2026-11-22)

Só o nome mudou: `UrllcSliceGuard`, `urllc_slice_guard` e `usg_*` viraram `QSlice`, `qslice` e `qs_*`. As execuções de 21 e 22/11 registram o nome anterior.

### 10.20 Handover pendente por UE: aborto do 5G-LENA no B0 da `cl_s9s15` (2026-11-24)

- **Falha:** 8 das 105 execuções, todas do B0 (S9: 16915; S11: 16911 e 16913; S13: 16911 a 16915), abortaram com `method unexpected in state HANDOVER_PREPARATION`.
- **Causa:** o B0 aplica dois handovers do mesmo UE na mesma janela, e o 5G-LENA não trata o segundo. Com a RDL isso não ocorre, porque ela junta os dois num conflito.
- **Correção** (`RdlActuation`): o UE com handover pendente recusa outro pedido com `REJECTED_BY_RAN`, como um gNB real. As execuções que não abortaram não mudam.
- **Reexecução:** só as 8 rodaram de novo, e os painéis as marcam.

### 10.21 Campanha `cl_s9s15`: S9–S15 × N12, B3 e B0 × 5 sementes (2026-11-22 a 2026-11-24)

Resultados retirados. Os registros servem ao treino e à auditoria. Os anteriores a 2026-11-21 saíram do repositório no commit `8763d71f` e ficam no histórico do git.

### 10.22 Traffic Steering com o QP por UE (2026-11-24)

O QP por UE é o padrão do `closed_loop.json` desde 2026-11-24 (`qp_mode: ue`). Motivo, treino e avaliação no §A.6.

### 10.23 KPM da janela para a RDL-N2 e braço de exploração `N12X` (2026-11-25)

- **KPM para a RDL-N2:** antes de cada decisão, o orquestrador entrega o KPM e a taxa oferecida por UE ao raciocínio que os aceita (`CARDLReasoning.observe_kpm`). O B3 não muda.
- **Proveniência:** o cabeçalho do log registra as políticas de família carregadas e o ε da exploração.
- **`N12X`:** igual ao N12, mas sorteia uma ação admissível com ε = 0,5 nas famílias B, C, D, E e M, e registra a ação e a probabilidade. Se um lado do conflito já está em vigor, sorteia só entre deixar passar e segurar o lado novo, 50% cada (docs/07 §12 da Fase 2). Só coleta dados para o treino; nunca entra em comparação de braços.
- **No RIC real (2026-12-16):** a kpm-probe faz a mesma entrega na decisão por janela e aceita o `N12X` e as políticas de família ([09](09_bancada_nori.md#decisão-da-rdl-a-cada-janela)).
- **Marca do AD:** a proposta do TS leva a degradação apontada pelo AD até a observação das famílias com handover.

### 10.24 Aquecimento do AD e do QP com subida, rótulo real e os cenários do TS (2026-11-25)

Pedido do autor (§A.5). Ligado por `orchestrator.py --aquecimento` ou `RDL_AQUECIMENTO=1`; desligado nas campanhas:

| Parâmetro | O que faz |
| :-- | :-- |
| `--RdlUlIntervalMs=20 --RdlUlPacketSize=512` | UDP de subida de cada UE até o host remoto (cerca de 0,18 Mb/s por UE medidos); o KPM ganha `thp_ul_mbps` por UE e por célula, e as linhas de célula do QP, `pdcpBytesUl` |
| `--RdlDegradeEvents=6 --RdlDegradeDurS=3 --RdlDegradeDistM=…` | seis episódios por execução, com UE e início sorteados pela semente: o UE se afasta do gNB mais próximo em 0,5 s, fica 3 s e volta; o KPM marca `gt_degraded` enquanto dura |
| rótulo do `fault_injector` | UEs da célula desligada pelo `fault_injector` (S13) ficam com rótulo real até a célula voltar |

O treino do AD valida com o rótulo real quando há pelo menos 300 linhas com ele; senão, com a regra D3 (`valid_label` no manifesto). As células são identificadas com o cenário (`c1/S13`).

**Calibração** (semente 16999, N12, uma execução por linha):

<table>
<thead>
<tr><th rowspan="2">Execução</th><th rowspan="2">Deslocamento</th><th colspan="3">UEs marcados como degradados</th><th colspan="3">Demais UEs</th><th rowspan="2">Leitura</th></tr>
<tr><th>satisfação mediana</th><th>RSRP (dBm)</th><th>nota</th><th>satisfação mediana</th><th>RSRP (dBm)</th><th>nota</th></tr>
</thead>
<tbody>
<tr><td>S0 (canal padrão)</td><td>250 m</td><td align="right">1,00</td><td align="right">−37,1</td><td></td><td align="right">1,00</td><td align="right">−37,1</td><td></td><td>no canal padrão o RSRP não depende da distância (2 valores numa execução): sem degradação nesses cenários</td></tr>
<tr><td>S11 (RMa)</td><td>250 m</td><td align="right">1,00</td><td align="right">−91,6</td><td></td><td align="right">1,00</td><td align="right">−81,5</td><td></td><td>só o rádio cai; o rótulo sairia falso</td></tr>
<tr><td>S11 (RMa)</td><td>1.500 m</td><td align="right">0,90</td><td align="right">−102,7</td><td>33 % das janelas com satisfação abaixo de 0,5</td><td align="right">1,00</td><td align="right">−80,8</td><td>13 % das janelas abaixo de 0,5</td><td>serviço degradado: adotado no RMa</td></tr>
<tr><td>S5 (UMa), com subida</td><td>400 m</td><td colspan="6" align="center">sem dados: o 5G-LENA aborta aos 7,26 s</td><td>"gNB transmission overlaps in time with UE transmission", com salto ou deslocamento gradual</td></tr>
<tr><td>S5 (UMa), sem subida</td><td>400 m, gradual</td><td align="right">0,63</td><td align="right">−127,6</td><td>7 de 90 janelas desconectadas</td><td align="right">0,97</td><td align="right">−116,2</td><td>13 de 490 janelas desconectadas</td><td>serviço degradado: adotado no UMa</td></tr>
</tbody>
</table>

**Regras que saíram daí** (`warmup_args`):
- **Degradação:** só em canal 3GPP terrestre (UMa 400 m, RMa 1.500 m), com deslocamento gradual.
- **Subida:** em todos os cenários, menos S4 e S5, pelo aborto do 5G-LENA.
- **S1, S2 e S3:** sem subida e sem degradação; ficam com a regra D3.

**Limite:** só a degradação de cobertura está representada, e não interferência nem congestionamento súbito.

---

## Parte A — Detecção de anomalias no projeto

A única detecção com machine learning é o **AD original do O-RAN SC**. Ela não age sozinha: alimenta o Traffic Steering. As outras duas são regras fixas:

| Detecção | Técnica | Onde | O que faz com o achado |
| :-- | :-- | :-- | :-- |
| AD original (`ric-app-ad`) | Isolation Forest (ML) + análise de causa por regra | processo auxiliar do driver do TS (`scripts/closed_loop/ad_qp_server.py`) | manda as anomalias ao Traffic Steering (RMR 30003) |
| AD emulado | regra (três modos) | driver do TS (`scripts/closed_loop/ts_driver.py`) | o mesmo, no lugar do AD original (controle pareado) |
| Conflito implícito | regra com tolerância e persistência | RDL, nível 3 da governança (`src/core/implicit_conflict.py`) | conflito `IMPLICIT` para a governança (quarentena e teto de prioridade) |

### A.1 AD original (`ric-app-ad`): Isolation Forest

Modelo não supervisionado, treinado com o próprio código original (commit `350a975`). Treino, variáveis e métricas no §10.18 (F1 macro de 0,569 na validação).

**Análise de causa** (sem ML): compara cada UE marcado com o máximo dele nos últimos 20 s. A vazão está degradada abaixo de 30 % desse máximo; o RSRP, com queda acima de 15 dB; o RSRQ, acima de 10 dB. Quando vazão e rádio caem juntos, o caso vira classe 2, e o original só manda ao TS a classe 1.

### A.2 Como o AD se liga às outras xApps

1. o KPM do ns-3 chega ao processo auxiliar (`ad_qp_server.py`), que roda o AD;
2. o AD manda as anomalias ao TS (30003), que confirma (30004);
3. o TS pede previsões ao QP (30000), que responde (30002);
4. o TS decide pelo limiar da A1 20008, e o pedido vira proposta de `HANDOVER` para a RDL, com prioridade 80;
5. a RDL arbitra a proposta com as das outras xApps.

#### A.2.1 AD emulado (controle pareado)

Modos do `anomaly_mode`: `oferta` (vazão abaixo de uma fração da taxa oferecida), `absoluto` (limiar fixo), `relativo` (queda contra a média móvel do UE) e `ad_original`, o padrão desde 2026-11-22.

### A.3 Detecção por regra dentro da RDL: conflito implícito

O KPM contradiz a ação que a RDL confirmou (`src/core/implicit_conflict.py`, [doc 02 §B.4](02_modelo_de_decisao_h_rdl.md)): célula desligada que ainda tem tráfego, ou fatia que usa mais PRB que a cota. Isso indica alguém agindo por fora da RDL, como a Rogue. A regra começa 2 s depois do ACK e exige 3 relatórios seguidos. O achado vai à governança: quarentena e teto de prioridade.

### A.4 Limites

- O F1 de 0,569 mede concordância com a regra D3, não com anomalia real.
- O QP original não tem modelo nos cenários só de descida (§10.18).
- Nenhuma detecção usa ML dentro da RDL.

### A.5 O que pode melhorar, e o papel do MAPPO (2026-11-24)

- **Melhorias aplicadas** (§10.24): subida no aquecimento, rótulo real e aquecimento nos cenários do TS.
- **MAPPO no lugar do AD: não.** Detectar anomalia é classificação; o MAPPO resolve decisão sequencial.
- **MAPPO usando o AD: sim.** A marca do AD entra na observação das famílias com `HANDOVER` (docs/07 §8 da Fase 2), e o `N12X` mede o que acontece quando o handover é segurado.
- **Limite:** a RDL-N2 só vê o handover que entra em conflito de alta complexidade.

### A.6 QP por UE: melhoria sugerida pelo autor (2026-11-24)

**Discrepâncias entre a documentação e o código oficiais:**

| # | Ponto | O que a documentação oficial diz | O que o código faz | Discrepância |
| --: | :-- | :-- | :-- | :-- |
| 1 | O que o QP prevê | Overview do QP: "a prediction for both downlink and uplink throughput", por UE e por célula ([overview][qp-doc]). Guia do TS: o QP "outputs Throughput predictions on the Serving and any Neighbor cells" para o UE pedido ([guia do TS][ts-doc]) | VAR sobre os bytes PDCP da célula inteira (`CellReports`, `pdcpBytesUl`/`pdcpBytesDl`), o mesmo valor para qualquer UE (`main.py`, `prediction.py`, `qp_config.ini`) | a previsão é da célula, não do UE |
| 2 | Ordem dos dois valores | Guia do TS: cada célula traz "two elements: DL Throughput and UL Throughput predictions"; o TS lê o primeiro como descida (`PredictionHandler`) | `thptparam = [thptUL, thptDL]` (`database.py:123`): o QP responde `[UL, DL]` | contrato invertido entre as duas xApps do mesmo caso de uso; sem o adaptador, o TS compara a subida |
| 3 | Entradas por UE | A variante `ric-app-qp-aimlfw` recebe, por célula, RSRP, RSRQ e SINR do UE, além da carga ([overview][qp-aimlfw]) | o QP base não usa nenhuma medida de rádio do UE | a direção existe numa variante, sem modelo publicado |
| 4 | Decisão do TS | Guia do TS: handover quando a descida da servidora está 5 % abaixo da de alguma vizinha (A1 20008); a primeira célula da mensagem é a servidora | igual (`ts_xapp.cpp`); o QP põe a servidora primeiro (`cells()`: `srvc + nbc`) | sem discrepância; o erro vem dos pontos 1 e 2 |
| 5 | Maturidade do modelo | Notas de versão do QP, 0.0.4 (2021-07-07): "Add actual protoype ML prediction code" | VAR por célula, treinado sob demanda na primeira previsão | a própria release chama o modelo de protótipo |

Nenhuma página oficial lida registra os pontos 1 e 2 como limitação conhecida. Por isso a troca da ordem e o QP por UE são **melhorias sugeridas pelo autor**, não comportamento do original.

**Versões usadas:** QP `9c6dfa7` (imagem publicada 0.0.5), AD `350a975` (imagem 1.0.0) e TS `beb44e0` (posterior à imagem 1.2.5). O projeto usa o código dos commits, não as imagens.

[qp-doc]: https://docs.o-ran-sc.org/projects/o-ran-sc-ric-app-qp/en/latest/overview.html
[qp-aimlfw]: https://docs.o-ran-sc.org/projects/o-ran-sc-ric-app-qp-aimlfw/en/latest/overview.html
[ts-doc]: https://docs.o-ran-sc.org/projects/o-ran-sc-ric-app-ts/en/latest/user-guide.html

**Melhoria** (`scripts/closed_loop/qp_ue.py`): regressão da vazão que o UE teria em cada célula, a partir do RSRP e do RSRQ dele, da carga, do número de UEs e da oferta (`HistGradientBoostingRegressor` com restrições monotônicas). Entra no mesmo caminho do QP original (30002), com o TS e o AD sem alteração.

**Treino** (`aq_adqp`, validação na 16805): 63.625 amostras de treino e 15.932 de validação na servidora (erro médio 0,63 Mb/s, R² 0,85); 85 handovers de treino e 13 de validação (erro médio 1,78 Mb/s).

**Limites:** o treino é por observação, e o que teria acontecido com os handovers segurados não foi medido. A prova é a comparação pareada em malha fechada (`qp_mode` `original` × `ue`). Há só 98 handovers no aquecimento.

### A.7 Previsão com margem e previsão na RDL-N2 (2026-11-26)

**Alternativa 1: limite inferior conformal** (`qp_margem: conformal`). O adaptador entrega ao TS, nas vizinhas, o limite inferior da previsão, calibrado em execuções fora do treino (split conformal unilateral de nível α). O TS só pede o handover quando até esse limite supera a servidora. Calibração por `qp_ue.py calibrar`, gravada no manifesto do modelo.

Os resultados do teste com dados gravados foram retirados; a decisão depende da execução pareada.

**Alternativa 2: a previsão do QP vai à RDL-N2.** Cada proposta do TS leva o campo `qp` (vazão prevista na origem e no destino, limite inferior e oferta), que entra na observação das famílias. Para execuções gravadas antes, `qp_ue.py anotar` recalcula a previsão.

**Execução pareada:** `orchestrator.py --arg-xapp PAPEL.CHAVE=VALOR` (ou `RDL_ARG_XAPP`) sobrepõe argumentos do driver e fica no cabeçalho do log.

**Próximos passos:** um modelo de efeito do handover com correção pelas propensões do `N12X`, e a calibração do limiar da A1 20008 pelo rApp GO (governança).
