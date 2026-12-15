# 17 — RIC real em todas as simulações e demonstrações

## 1. Decisão do autor (2026-11-27)

Toda simulação e toda demonstração precisa conversar o tempo todo com o Near-RT RIC real do O-RAN SC. Isso vale para todos os elos:

- o nó E2 fala com o E2Term por SCTP;
- as mensagens passam pelo RMR;
- as xApps rodam como pods no namespace `ricxapp`, sejam originais (`third_party`) ou derivadas (autoria própria), e a RDL também é uma xApp;
- a A1 é real: rApp → A1-PMS do Non-RT RIC → A1 Mediator → RMR;
- a cadeia E2 é real e tem PCAP, para validação.

O orquestrador em processo (`scripts/closed_loop/orchestrator.py`) não deve mais ser usado. Ele liga o ns-3 a um processo Python por socket Unix e roda xApps e A1 dentro do mesmo processo. Será removido junto com os scripts e os testes que dependem dele, assim que o E2 real com várias células estiver pronto (§4).

Os números das execuções feitas pelo orquestrador (`cl_*`, `aq_ex_*` e os painéis S9–S15) não são evidência da cadeia real. A `aq_ex` foi cancelada na 34ª de 35 execuções.

> **Situação em 2026-12-15.** As etapas 6 e 7 do §8 não foram concluídas: o exemplo multicélula do NORI (`nori-rdl-multicell`) foi compilado, mas nunca rodou pelo RIC ([22](22_avaliacao_nori_s0_s15_oran.md)). Por isso a campanha do [pré-registro 11](preregistros/11_campanha_malha_fechada_s0_s15.md) ainda usa o orquestrador nos 17 cenários nativos, agora com o SDL do RIC real (namespace `cl-<run_id>` no DBaaS). Nesses cenários, o E2 continua fora do laço: as xApps e a RDL rodam no processo do orquestrador. A cadeia E2 real, com PCAP, só existe no S8, na bancada NORI. Os resultados nativos dessa campanha medem a decisão da RDL e o efeito na RAN simulada, não a cadeia E2.

## 2. Plataforma no Release J

| Componente | Release I (antes) | Release J (agora) | Fonte |
| :-- | :-- | :-- | :-- |
| E2Term | 6.0.4 | 6.0.6 | ric-dep j-release `505e5ef`, `RECIPE_EXAMPLE/example_recipe_oran_j_release.yaml` |
| E2Mgr | 6.0.4 | 6.0.6 | idem |
| SubMgr | 0.10.1 | 0.10.2 | idem |
| AppMgr | 0.5.7 | 0.5.8 | idem |
| RtMgr | 0.9.6 | 0.9.6 | idem (mesma imagem) |
| A1 Mediator | 3.2.2 | 3.2.2 | idem (mesma imagem) |
| dbaas | 0.6.4 | 0.6.4 | idem (mesma imagem) |
| A1-PMS (Non-RT RIC) | 2.8.0 | 2.8.1 | `nonrtric-plt-a1policymanagementservice`, ramo j-release, `.releases/container-release.yaml` |

Descrição: cada linha é um componente da plataforma, com a versão antes e depois da troca e o arquivo oficial de onde a versão do J foi lida.

- **Implantação:** `bash scripts/deploy_ric.sh` (Release J por padrão; `RIC_RELEASE=i` volta ao I) e `bash scripts/smo/deploy_a1pms.sh`.
- **Charts:** os charts do ric-dep no commit do J diferem dos do I só no Ingress do E2Mgr e no modo de arquivo de um script de limpeza do E2Term. O pós-renderizador `ric-k8s122` continua necessário.
- **RtMgr:** o J usa a mesma imagem do I (0.9.6). O defeito de rotas duplicadas com várias xApps (docs/12 §10.6) continua e é tratado no §6.
- **Verificado em 27/11:**
  - os 7 pods do `ricplt` estão prontos com as imagens da tabela;
  - o NORI fez E2 Setup e as duas subscrições KPM pelo E2Term 6.0.6 e recebeu RIC Control (execução `nori_S8_B0_relj_seed9301`).
  - O plugin `ric-k8s122` do Helm apontava para um caminho antigo do repositório e foi reinstalado do caminho atual.

## 3. A1: adaptador oficial no lugar do `a1_osc_adapter`

- **O problema (achado 56):** o A1 Mediator do O-RAN SC (3.2.2 no I e no J; 3.2.3 no master) expõe os caminhos do A1AP v2 (`/A1-P/v2/...`). Só que ele descreve o tipo de política no formato OSC, com `create_schema` (`pkg/models/policy_type_schema.go`). O cliente A1AP v2 padrão do A1-PMS procura `policySchema` e marca o RIC como `UNAVAILABLE`.
- **A solução oficial:** o próprio A1-PMS traz a classe `A1MediatorAdapterI`, criada para isso (commit `8f3c66f`, "A1-PMS Add A1-Mediator Custom Adapter (Release I)", presente desde a 2.8.0). Ela usa os caminhos do A1AP v2 e lê `create_schema`, e é escolhida por RIC com `customAdapterClass`.
- **O que mudou no projeto:** `deploy/helm/a1pms/values.yaml` aponta o RIC direto para o A1 Mediator, com `customAdapterClass: org.onap.ccsdk.oran.a1policymanagementservice.clients.A1MediatorAdapterI$Factory`. O `a1_osc_adapter.py` e o template dele saíram do chart.
- **Verificado em 27/11, no J:**
  - o A1-PMS 2.8.1 vê o `ric1` como `AVAILABLE`, com os tipos 20000, 20001, 20002, 21000 e 21001;
  - uma política 20001 publicada no A1-PMS chegou ao A1 Mediator (`enforceStatus: ENFORCED`);
  - a `kpm-probe` recebeu a política pelo RMR 20010 e a aplicou (evento `a1_policy`, `applied: true`);
  - o pod do adaptador antigo não existe mais.

## 4. Alternativa ao orquestrador: cenários multicelulares no NORI, um nó E2 por gNB

O NORI (`contrib/nori`, no chart `nori-ns3`) é o módulo E2 do ns-3 para o 5G-LENA usado na bancada. O `E2TermHelper::InstallE2Term(gnbNetDev)` instala um `E2Interface` em cada gNB do contêiner. Cada gNB vira um nó E2 próprio, com E2 Setup, subscrição KPM e RIC Control pelo E2Term. O exemplo `nori-benchmark-scenario.cc` já faz isso com vários gNBs.

**Arquitetura alvo:**

```
ns-3 + 5G-LENA + NORI (pod nori-ns3)          Near-RT RIC J (ricplt)               xApps (ricxapp)
  gNB_0 --E2Interface--SCTP-->  E2Term --RMR 12050 (Indication)-->  RDL (N1+N2), TS, AD, QP, RANSlicer,
  gNB_1 --E2Interface--SCTP-->  E2Mgr / SubMgr / RtMgr               EnergySaver, xSlice, ES Orange, derivadas
  gNB_2 --E2Interface--SCTP-->  E2Term <--RMR 12040 (Control)---  só a RDL envia Control (governança, doc 10)
                                 A1 Mediator <--A1-- A1-PMS (nonrtric) <-- rApps
```

**O que muda no NORI** (patches no chart, como o `0001-rc-control-ack` que já existe):

| Ação da RDL | Hoje no socket (`rdl-nr-common.h`) | No NORI | Modelo de serviço |
| :-- | :-- | :-- | :-- |
| `PRB_QUOTA` | sim | já existe (`ApplySlicingControl`) | E2SM-RC, estilo 2 (fatiamento) |
| `HANDOVER` | sim | novo tipo de controle | E2SM-RC, estilo 3 (mobilidade em modo conectado, Handover Control) |
| `TX_POWER` | sim | novo | E2SM-CCC (configuração da célula DU), caminho `ApplyCellDuControl` |
| `CELL_STATE` | sim | novo | E2SM-CCC (estado administrativo da célula) |
| `A3_OFFSET` | sim | novo | E2SM-RC, estilo 3 (parâmetros de mobilidade) |
| `SCHEDULER_WEIGHT` | sim | novo | E2SM-RC, estilo 2 |

Descrição: cada linha é uma ação que a RDL decide, onde ela é aplicada hoje (socket do orquestrador) e onde passa a ser aplicada (NORI, pela E2 real). Os identificadores exatos de estilo, ação e parâmetro de cada linha nova são conferidos contra o ASN.1 do E2SM-RC v3.01 e do E2SM-CCC que o NORI compila, antes de codificar.

**KPM do NORI:** o `DRB.UEThpDl` vem sempre 0 (docs/01).
- Desde a correção de 21/11 (docs/12 §10.16), a RANSlicer-GreenRAN trata isso como medida ausente e não propõe.
- No S8 com o código atual, só a `embb_throughput` propõe (80 %), e não há conflito para a RDL arbitrar. É o que mostram `nori_S8_B0_relj_ack_seed9303` e `nori_S8_B3_demo_seed9304`, as duas com um único Control.
- O patch do NORI precisa preencher a vazão por UE no relatório E2 (`E2-report`). Sem isso, as xApps de fatiamento não têm entrada real.

**O que também precisa mudar:**

- **Os cenários.** `scenario_rdl_multicell` e `rdl-nr-common.h` passam do ns-3.48 para o ns-3.42 com o 5G-LENA fixados pelo NORI, como exemplos do NORI. A topologia, o tráfego e as falhas de cada cenário (G1, G2, S0–S15) ficam iguais. O que muda é o canal de controle: sai o socket, entra o E2.
- **O resultado de cada controle.** Vira RIC Control Acknowledge ou Failure na própria E2, no lugar do `control_outcomes` na Indication seguinte. O KPM_t1 continua sendo a primeira Indication depois do ACK.
- **A evidência.** É o PCAP do E2Term dissecado pelo `e2_pcap_dissect.py`, como no S8. O `e2_chain.jsonl` do codec local deixa de ser usado.
- **O tempo.** O NORI roda em tempo real (o e2sim é síncrono com a parede). A janela de decisão passa a ser o período E2 (1 s no S8). Nas execuções curtas do catálogo, isso fixa a duração em tempo de parede.

## 5. xApps como pods

Etapas 4 e 5 (§8), implantadas em 27/11 no RIC J. Todos os charts seguem o padrão da `kpm-probe`: imagem Python oficial, dependências instaladas no volume e código de um commit num ConfigMap (`git archive`). Nenhum usa Docker.

| xApp ou rApp | Pod (namespace) | Chart e script | Situação em 27/11 |
| :-- | :-- | :-- | :-- |
| RDL (N1 e N2) | `kpm-probe` (`ricxapp`) | `xapp-kpm-probe` com `values-rdl-pods.yaml`; `RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh` | no ar com N1 e N2 desde 17:16 UTC (§5.4); execução S8 pendente (§5.6) |
| RANSlicer-GreenRAN, EnergySaver-GreenRAN | `xapp-ranslicer`, `xapp-energysaver` | `xapps-proponentes`; `scripts/deploy_xapps.sh` | no ar, A1 21000 e 21001 verificadas (§5.2) |
| derivadas: `embb_throughput`, qSlice, CCO, escalonador por UE, MRO, Load Balancer, Beamformer, ISAC | `xapp-<nome>`, uma por pod | idem | no ar |
| Traffic Steering original (`ric-app-ts` `beb44e0`, C++) | `xapp-ts-original` | `xapp-ts-original`; `scripts/build_ts_pod_bundle.sh` e `scripts/deploy_ts_original.sh` | no ar; A1 20008 chega, mas o TS não lê o limiar (§5.3) |
| AD e QP do TS (papéis da D3) e destino do `HandOff` | `xapp-ts-adqp` | idem | no ar, emulados (§5.3) |
| xSlice, ES Orange (FlexRIC) | — | backend OSC do `libe42_shim` (docs/12 §7.1) | outra sessão |
| rApp Resource_Optimizer_GR | `rapp-resource-optimizer-gr` (`nonrtric`) | `rapps`; `scripts/deploy_rapps.sh` | no ar, publica 20001, 21000 e 21001 (§5.2) |
| rApp de governança | `rapp-governance` (`nonrtric`) | idem | no ar; leu o `/governance` e publicou a 20000, aplicada pela RDL (§5.2) |

Descrição: cada linha é uma xApp ou um rApp, o pod que o roda, o chart e o script de implantação, e o que foi verificado. As derivadas ES-GR (`energy_saving`, pod `xapp-es-gr`), TS-GR (`traffic_steering_derivada`, pod `xapp-ts-gr`) e `rogue_xapp` (pod `xapp-rogue`) estão no chart, desligadas: os papéis delas são do ES Orange, do TS original e do teste de segurança do S7 e do S15. Até 2026-12-01, a ES-GR e a TS-GR se chamavam `energy-saving-derivada` e `ts-derivada` no chart.

**Ordem de implantação** (Ubuntu do WSL, raiz do repositório):

1. `bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml` (com `RDL_LEVEL=N12` para a N2). A `kpm-probe` instala o venv e o RMR no volume que as outras xApps usam.
2. `bash scripts/deploy_xapps.sh`.
3. `bash scripts/build_ts_pod_bundle.sh` (uma vez) e `bash scripts/deploy_ts_original.sh`.
4. `bash scripts/deploy_rapps.sh`. O script registra antes os tipos A1 da RDL e do GreenRAN no A1 Mediator.

Os scripts recusam `src/` com alterações não commitadas. `HEAD_ONLY=1` implanta o HEAD mesmo assim: as alterações do checkout não entram no pod e a lista delas sai na tela.

### 5.1 Uma subscrição por xApp

Cada xApp do chart `xapps-proponentes` (`files/xapp_pod.py`) é a classe do `src/` sem mudança na regra de decisão, com o próprio registro no AppMgr e a própria subscrição KPM no SubMgr.
- **Subscrição própria:** a Action Definition pede as mesmas métricas da RDL numa permutação própria (`measPerm`, de 1 a 13; o TS usa a 14). Com Action Definitions diferentes, o SubMgr não funde as subscrições, e cada xApp recebe as Indications pelo próprio `ricInstanceID` (subid RMR). A RDL usa a ordem original (permutação 0).
- **Entrada e saída:** depois da Indication de UEs, a xApp decide e propõe à RDL pelo RMR 30000. O resultado (30001) volta filtrado pelo `xapp_id`. Um ACK ou Failure que caia nela por rota -1 é repassado à RDL pelo 30000.
- **Estado:** `GET /status` em cada pod mostra as Indications por subid, as propostas, os resultados e a política A1.
- **Volume:** os pods usam o volume da `kpm-probe` e esperam o venv dela. Não instalam nada (o limite de memória de 192 MiB não comporta o pip).

**Tabela de rotas de 27/11 (RtMgr com o patch do §6.2):** o RtMgr gera o 30000 por remetente, `mse|30000,<xApp>|-1|<kpm-probe>`, uma linha por proponente. Só a RDL declara `TS_UE_LIST` (30000) como recebido.

### 5.2 A1 do rApp até a xApp

Verificado em 27/11, 16:31 UTC, com o `rapp-resource-optimizer-gr` em pod no `nonrtric`:
- o rApp publicou 20001, 21000 e 21001 no A1-PMS (`a1pms.nonrtric:8081`), com HTTP 201 (às 16:54, o `rapp-governance` leu o `/governance` da RDL e publicou a 20000, aplicada pela RDL);
- o A1 Mediator entregou pelo RMR 20010: a 20001 à RDL (`kpm-probe`, `applied: true`), a 21000 à `xapp-ranslicer` e a 21001 à `xapp-energysaver` (evento `a1_policy` com `status: OK`);
- cada xApp respondeu 20011.

**Achado: tipos A1 apagados com o dbaas.** O dbaas tinha reiniciado (96 reinícios), e o A1 Mediator guarda os tipos de política nele, num Redis sem persistência. A lista de tipos estava vazia, e o A1-PMS recusava as políticas com `Type: 20001 not supported by RIC: ric1`. Os tipos foram registrados de novo com `scripts/a1/register_policy_types.py`, e o A1-PMS os viu em cerca de 30 s. O `deploy_rapps.sh` passou a fazer esse registro, que é idempotente.

### 5.3 Traffic Steering original em pod

- **Sem Docker e sem download:** `scripts/build_ts_pod_bundle.sh` junta o `ts_xapp` compilado no WSL (docs/12 §4.3), as 84 bibliotecas que ele carrega e o carregador dinâmico do Ubuntu 24.04 (glibc 2.39), em 39 MB, com `MANIFEST.sha256`. O pod monta o pacote por hostPath, confere o manifesto e roda o binário pelo carregador do pacote. O `ts_xapp` tem sha256 `bda317ab2f38…`.
- **Descritor:** o original do repositório, só com o `ts_control_ep` apontando para o pod `xapp-ts-adqp` (`ts_control_api: rest`, o padrão do descritor). O TS nunca envia 12040, porque o executor é só a RDL (§6.2). A RC xApp não é implantada.
- **Rotas que separam o 30000:** o TS roda com tabela estática (`RMR_SEED_RT`, `RMR_RTG_SVC=-1`): 30000 e 30004 vão só ao `xapp-ts-adqp`, e 20011 ao A1 Mediator. O `xapp-ts-adqp` registra o TS no AppMgr sem `TS_UE_LIST` entre as mensagens enviadas e com a política 20008. O RtMgr cria então só `mse|20010|20008|ts`, `mse|30002,adqp|-1|ts` e `mse|30003,adqp|-1|ts`, e o 30000 do TS nunca chega à RDL.
- **Achado: o RtMgr descarta xApp sem porta de rotas.** Na primeira tentativa, o RtMgr não gerou nenhuma rota para o TS. Ao registrar uma xApp, ele abre uma conexão com a porta 4561 dela. Se não consegue, descarta o endpoint inteiro (`pkg/sbi/sbi.go`, `updateEndpoints`, `continue` depois do erro de `AddEndpoint`). Um contêiner `rmr-route-sink` no pod do TS passou a aceitar essa conexão e descartar a tabela recebida. Com ele, as três rotas acima apareceram.
- **AD e QP:** `xapp-ts-adqp` (`files/ts_adqp.py`) faz os papéis da D3 com subscrição KPM própria.
  - **AD emulada:** UE com vazão abaixo de 0,2 Mbit/s vai ao TS pelo 30003.
  - **QP emulada:** vazão medida na servidora e, nas vizinhas, a medida escalada por Shannon.
  - **`HandOff`:** o pedido do TS por REST vira proposta `HANDOVER` (`xapp_impl: original`) à RDL pelo 30000.
  - **Limite no NORI:** o KPM do NORI não traz RSRP das vizinhas e tem uma célula só. Com isso, a QP só tem a servidora, e o TS não pede handover até o NORI multicelular (§4).
  - **AD e QP originais:** os do O-RAN SC treinados no aquecimento (docs/12 §10.18) leem RSRP, RSRQ, SINR e posição, que o KPM do NORI não tem. O autor autorizou em 27/11 o download das bibliotecas deles (pandas 1.5.3, scikit-learn 1.3.2, statsmodels 0.14.0, scipy 1.11.4 e numpy 1.26.4, cerca de 92 MB), mas o modo `original` no pod espera o KPM multicelular.
- **A1 20008 pelo A1-PMS:** o `deploy_ts_original.sh` registra o tipo (pelo pod AD/QP) e publica a instância `ts-limiar` no A1-PMS. O TS recebeu o 20010 (log: `Policy Callback got a message, type=20010`).
- **Achado: o TS original não lê a política do A1 Mediator 3.2.2.** O mediador manda o `payload` como texto JSON (`"payload":"{\"threshold\":5}"`), e o `PolicyHandler` do TS espera um objeto (`"payload": {"threshold": 5}`, comentário em `ts_xapp.cpp`). O TS não acha o `threshold`, fica com o limiar 0 e não responde 20011. A instância fica `NOT_ENFORCED`. São dois componentes do O-RAN SC incompatíveis entre si; o TS fica sem alteração.

### 5.4 RDL no pod

A RDL é a `kpm-probe` no modo `xapps`: o caminho E2 verificado (codec v3, subscrição, Control com o `ricInstanceID` da própria subscrição, ACK) e a decisão pelo pipeline real da `RDLxApp` (`src/rdl_xapp.py`, `process_actions`).
- **Decisor persistente** (`files/rdl_pod.py`): antes, cada decisão criava e fechava uma `RDLxApp`, e nada passava de uma decisão para a outra. Agora o decisor vive o tempo do pod: o registro de xApps, as recusas, o grafo de conhecimento, a histerese e as políticas A1 continuam entre as decisões. `RDL_PERSISTENT=false` volta ao comportamento anterior.
- **Governança:** `GET /governance`, `GET /rejections` e `GET /rdl` na porta 8080 da `kpm-probe` são as mesmas visões da `RDLxApp` (doc 10). O rApp de governança lê o `/governance`.
- **RDL-N2:** com `RDL_LEVEL=N12`, o raciocínio da `RDLxApp` é trocado pelo hierárquico da Fase 2 (`cardl.hierarchy.attach_hierarchical`), como no braço N12 das campanhas.
  - O pacote vem de um commit do XApp-RDL-F2 (`cardl/`, `experiments/training/selection.json` e os três checkpoints), gerado pelo `deploy_kpm_probe.sh`.
  - O PyTorch 2.15.0+cpu, o mesmo do venv das campanhas N12, não tem roda para o Python 3.10. Por isso a RDL com N2 usa a imagem `python:3.12-slim-bookworm` e um venv próprio (`venv-py312`). O venv do Python 3.10, usado pelas proponentes, fica como está.
  - Downloads autorizados pelo autor em 27/11: imagem `python:3.12-slim-bookworm` (45 MB), torch 2.15.0+cpu cp312 (210 MB, download.pytorch.org) e as dependências dele (cerca de 9 MB), fixadas nas versões do venv `xapp-rdl`.
  - A falha ao montar a N2 derruba o pod. A RDL não cai em silêncio para a N1.
  - O pacote leva só o checkpoint selecionado. Com os três, o segredo da release do Helm passava de 1 MiB, porque os pacotes vão nos valores e no manifesto.
- **Verificado em 27/11, 17:16 UTC** (revisão 31 da `kpm-probe`, `src/` de `dc05ad2d`): evento `rdl_ready` com `level: N12`, Fase 2 no commit `4c8263cf`, checkpoint `mappo_seed101` (sha256 `77f883013af0…`, o mesmo da seleção) e raciocínio hierárquico. A carga do PyTorch levou 71,6 s, com o WSL sobrecarregado. As `nori-proponentes` saíram, porque as mesmas xApps rodam agora em pods próprios.
- **Implantação de 27/11:** `HEAD_ONLY=1 RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml`. O `src/` do checkout tinha alterações de outras frentes, fora do pacote.

### 5.5 Memória por pod

Medida com `scripts/observe/pods_memory.sh` (`memory.current` do cgroup de cada pod), em 27/11 às 13:55, sem execução do NORI:

| Pod | Memória | Limite |
| :-- | :-- | :-- |
| `kpm-probe` (RDL-N1) | 83 MB | 1 GiB |
| cada uma das 10 proponentes `xapp-*` | 51 a 62 MB | 192 MiB |
| `xapp-ts-adqp` | 56 MB | 192 MiB |
| `xapp-ts-original` (TS e coletor de rotas) | 13 MB | 128 + 32 MiB |
| `rapp-resource-optimizer-gr` | 23 MB | 128 MiB |

Descrição: memória ocupada por cada pod novo, com o limite posto no chart. As 13 xApps e o rApp somam cerca de 680 MB. Com eles e a plataforma no ar, ficaram 1,7 GB disponíveis no WSL.

### 5.6 Pendências

- **Execução S8 com as xApps em pods e a RDL N1+N2:** espera o NORI livre. Às 14:18 (hora local) o pod `nori-ns3` foi recriado para o NORI multicelular, e o preparo dele levou a carga do WSL a 83. O A1-PMS entrou em CrashLoop, e o host Windows ficou com menos de 100 MB livres: a VM do WSL ocupa os 5 GB dela, e o Windows comprimiu 4,2 GB. Com tudo no ar, a memória do host é o limite, não a do WSL.
- **Volume da `kpm-probe`:** o PVC declara 1 GiB, e o venv do Python 3.12 com o PyTorch passa disso. O `local-path` não impõe o tamanho, mas o valor declarado precisa subir.
- **Resultado das propostas (30001)** com várias proponentes: §6.3.
- **AD e QP originais** no pod: esperam o KPM multicelular (§4).
- **Limiar do TS:** com o A1 Mediator 3.2.2, só alterando o TS ou o mediador (§5.3).

## 6. RtMgr com várias xApps

Com mais de uma xApp registrada, o RtMgr 0.9.6 gera uma linha `mse|<mtype>|<subid>|<endpoint>` por xApp, em vez de uma linha só com os endpoints separados por vírgula. O E2Term entrega a mensagem a só um deles. No J, depois de reiniciar o RtMgr e as xApps, a tabela continua com `mse|12041|-1` e `mse|12042|-1` separados para a `kpm-probe` e para as `nori-proponentes`.

O efeito foi medido na execução `nori_S8_B0_relj_seed9301` (J, subscrições separadas):
- **No PCAP:** 2 RIC Control Requests e 2 ACKs.
- **Entrega dos ACKs:** o 1º chegou direto à `kpm-probe`. O 2º foi entregue às `nori-proponentes` (`control_outcome_misrouted`) e só chegou à `kpm-probe` pelo repasse (`relayed_by`). O E2Term 6.0.6 não muda o comportamento, e o repasse continua necessário.
- **Cadeia e efeito:** completa, com concordância do tshark (168 mensagens) e as 80 Indications da `kpm-probe` casadas por sha256 com o PCAP. O efeito do Control saiu `CONSISTENT`. **Causa do ACK desviado (achado de 27/11).** Não é só o RtMgr:

- **Evidência no PCAP de `nori_S8_B0_relj_seed9301`:**
  - a subscrição da `kpm-probe` tem `ricInstanceID` 1, e a das proponentes, 2;
  - a `kpm-probe` numerava os Controls 1, 2, 3…;
  - o ACK do Control de instância 1 chegou à `kpm-probe` com subid RMR 1;
  - o ACK do Control de instância 2 foi para as proponentes.
- **Mecanismo:** o SubMgr do O-RAN SC usa o `ricInstanceID` como identificador da subscrição. O E2Term devolve o ACK com o subid igual ao `ricInstanceID` do pedido. O RtMgr cria `RIC_CONTROL_ACK` e `RIC_CONTROL_FAILURE` por subid para o dono de cada subscrição (`pkg/rpe/rpe.go`, linhas 255 e 256 do j-release). O ACK vai, portanto, para quem é dono do número.
- **Agravante no RtMgr:** a mesma função cria as duas rotas com subid -1 para todas as xApps, mesmo as que não declaram recebê-las (linhas 176 e 177).
- **Correção na `kpm-probe`:**
  - o Control passa a usar o `ricInstanceID` da subscrição da própria xApp, lido do subid das Indications que ela recebe;
  - o `ricRequestorID` continua 1003, porque o NORI escolhe o tipo de controle por ele;
  - a correlação passa a ser pela ordem de envio, por nó;
  - o repasse pelas proponentes fica como rede de segurança.

**Verificação da correção** (`nori_S8_B0_relj_ack_seed9303`):
- a subscrição da `kpm-probe` recebeu o subid 5, e a das proponentes, o 6;
- o Control saiu com o `ricInstanceID` 5;
- o ACK chegou direto à `kpm-probe` com subid 5 e correlacionado;
- as proponentes não registraram ACK desviado nem repasse;
- cadeia completa com concordância do tshark, efeito `CONSISTENT`.

**Subscrição fundida no J** (`nori_S8_B0_relj_fundida_seed9302`): as duas xApps receberam as 70 Indications da subscrição única. No I, só a `kpm-probe` recebia (docs/12 §10.6). No J, a entrega das Indications com subscrição fundida funciona.

### 6.1 Rotas com subid -1, RMR e a RC xApp (27/11)

**RtMgr.** As linhas 176 e 177 de `pkg/rpe/rpe.go` são iguais nos ramos j-release, l-release e m-release. As rotas de plataforma (`PlatformRoutes`) são geradas antes das rotas das xApps e só aceitam SUBMAN, E2MAN e A1MEDIATOR como destino, então não servem para sobrescrever as rotas com subid -1.

**RMR** (`ric-plt-lib-rmr`, master):
- **Chave repetida:** quando duas linhas `mse` têm o mesmo tipo e o mesmo subid, a segunda substitui a primeira (`uta_add_rte` apaga a entrada antiga). Só uma xApp fica com a rota.
- **Ordem:** o RtMgr percorre as xApps num mapa Go (`Endpoints map[string]*Endpoint`), sem ordem fixa. A xApp que fica com a rota -1 pode mudar a cada regeneração da tabela.
- **Fallback:** no envio, a RMR procura primeiro o par (subid, tipo); se não achar, usa a rota com subid -1 (`uta_get_rte` com `try_alt`, chamado por `mtosend_msg`). Não há variável de ambiente que desligue isso.
- **Consequência:** o ACK de um Control cujo `ricInstanceID` não é número de subscrição vai para uma xApp sorteada, e o de um Control cujo número coincide com a subscrição de outra xApp vai para ela.

**RC xApp original** (`ric-app-rc`, que recebe o handover do TS por gRPC; `control/rcControl.go` igual no master e no m-release, última mudança de lógica em 2023):
- não cria subscrição E2;
- numera o `ricInstanceID` com um contador global que parte de zero (`GetSequenceNumber`), chamado duas vezes por pedido, então os números saem 2, 4, 6…; envia o 12040 com subid RMR -1;
- declara `rxMessages` como uma única string com vírgulas (`"RIC_CONTROL_ACK, RIC_CONTROL_FAILURE, RIC_ERROR_INDICATION"`);
- ao receber 12041 ou 12042, só marca o pedido como respondido e registra no log.

Com a RC xApp em pod, os ACKs dela colidem com os números das subscrições das outras xApps: o ACK do Control *n* vai para o dono da subscrição *n*, ou cai na rota -1. Para a RC xApp, perder o ACK só gera um log de tempo esgotado. O risco está na xApp que recebe o ACK alheio.

| Solução | O que muda | Situação |
| :-- | :-- | :-- |
| 1. Número da própria subscrição | toda xApp nossa que manda Control usa o `ricInstanceID` da sua subscrição no mesmo nó | feita na `kpm-probe` e na RDL (`src/`) |
| 1. ACK alheio não consome a fila | só fecha um Control pendente o ACK com o mesmo requestor, instância e RAN Function; o resto vira evento de ACK alheio | feita na `kpm-probe` e na RDL |
| 1. Alarme na certificação | contar os ACKs entregues com outro subid, por repasse, ou de Control alheio | feito (`ack_routing` no dissecador) |
| 2. Patch no RtMgr 0.9.6 | rotas -1 de ACK e FAILURE só para quem declara recebê-las, separando a string por vírgulas (por causa da RC xApp) | compilado; implantação na seção 6.2 |
| 3. Executor único de Control | só a RDL manda Control ao E2Term; as outras xApps propõem pelo RMR 30000, e o 12040 das originais é interceptado | em vigor na bancada NORI; as originais em pods na seção 6.2 |
| Relato ao O-RAN SC | RtMgr (rotas -1 para todas as xApps) e RC xApp (contador sem subscrição) | relatório técnico e patch em inglês prontos em [`docs/osc`](osc/rtmgr-ack-default-routes-report.md); submissão no Jira e no Gerrit com o autor |

Descrição: cada linha é uma solução para os ACKs desviados, o que ela muda e em que pé está. O número à esquerda é o da solução escolhida pelo autor em 27/11. Só a solução 2 mexe num componente do O-RAN SC.

### 6.2 Soluções aplicadas (27/11)

**Solução 1: número da própria subscrição.**
- **`kpm-probe`:**
  - o Control já usava o `ricInstanceID` da subscrição dela;
  - agora o ACK fecha o Control pendente mais antigo do nó com o mesmo requestor, a mesma instância e a mesma RAN Function;
  - um ACK sem par vira o evento `control_outcome_foreign` e não consome a fila;
  - cada ACK registra o subid RMR com que chegou e se ele é o da própria subscrição (`sub_id_matches_own`);
  - ela deixou de declarar `RIC_CONTROL_ACK` e `RIC_CONTROL_FAILURE`, porque os ACKs dela vêm pela rota da subscrição.
- **RDL (`src/`):**
  - o alocador de RICrequestID usa o `E2EventInstanceId` que o SubMgr devolve na notificação da subscrição;
  - com o SubMgr configurado, um nó sem subscrição própria não recebe Control nem rollback;
  - o despachante correlaciona o RICrequestID repetido em fila (FIFO);
  - os testes estão em `tests/unit/test_ric_instance_own_subscription.py`.
- **Alarme:** o dissecador da certificação (`scripts/certification/e2_pcap_dissect.py`) ganhou o bloco `ack_routing`. O alarme dispara com ACK entregue com outro subid, ACK repassado ou ACK de Control alheio. Execuções anteriores a 27/11 não têm o campo e contam como não verificadas.

**Solução 2: RtMgr com patch.**
- **Patch:** `deploy/ric/rtmgr-rdl/0001-rotas-ack-so-para-quem-declara.patch`, sobre o `pkg/rpe/rpe.go` do j-release (commit `114546b`, container-tag 0.9.6).
- **Compilação:** `deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh` roda sem sudo e sem Docker.
  - Baixa o Go 1.18.10, com sha256 conferido em go.dev/dl, e o go-swagger v0.19.0, a mesma versão do Dockerfile oficial.
  - Compila num pod temporário com a própria imagem `ric-plt-rtmgr:0.9.6`. O motivo é a glibc: a imagem é Ubuntu 20.04 (glibc 2.31), e um binário com cgo compilado no Ubuntu 24.04 do WSL não carregaria nela.
  - O pod usa a RMR 4.9.4 que já vem na imagem e instala só o gcc pelo apt.
  - O binário de 27/11 tem sha256 `4e1527ff602f…`.
- **Implantação:** o pod do RtMgr continua com a imagem oficial.
  - O pós-renderizador monta o binário sobre `/rtmgr` (hostPath, só leitura) quando `RIC_RTMGR_BINARY` está definido. O `scripts/deploy_ric.sh` define essa variável por padrão; `RTMGR_PATCHED=0` volta ao binário da imagem.
  - O sha256 do binário vai numa anotação do pod.
  - O Helm 4 reformata o YAML antes do pós-renderizador, por isso a inserção procura o recuo real das listas.

**Solução 3: executor único de Control.** Na bancada NORI, a `kpm-probe` (com a RDL-N1) é a única que manda 12040 ao E2Term. As proponentes e as GreenRAN só propõem pelo RMR 30000. Com as xApps em pods:
- a RDL continua sendo a única executora;
- a RC xApp original, que recebe o handover do TS, tem o 12040 interceptado pela RDL (`ric-governance`, `routes.intercepted`; `src/governance/interception.py`): a RDL arbitra, envia ao nó com o número da própria subscrição e responde à RC xApp por *return to sender*, sem depender do RtMgr;
- a interceptação ainda não entende o handover E2SM-RC estilo 3, ação 1 da RC xApp, que hoje seria recusado com Failure. Isso entra junto com o handover no NORI (seção 4).

**Verificação no cluster (27/11, 13:44).** O RtMgr com patch está no ar: imagem oficial 0.9.6, binário `4e1527ff602f…` em `/rtmgr`.
- Depois do reinício das xApps, a tabela tem 13 subscrições KPM no nó, uma por xApp.
- Ela tem também uma rota de `RIC_CONTROL_ACK` e uma de `RIC_CONTROL_FAILURE` por subscrição, cada uma para a dona do número (a `kpm-probe` tem o 9).
- Nenhuma rota de ACK ou FAILURE tem subid -1.

**Execução `nori_S8_B3_rtmgrpatch_seed9305`** (27/11; S8, RDL-N1, modo `xapps`; a `kpm-probe` e mais 12 xApps em pods, cada uma com a sua subscrição):

| Medida | Valor |
| :-- | :-- |
| Mensagens E2AP no PCAP | 1104 (13 subscrições, 1022 Indications, 27 Controls, 27 ACKs); concordância do tshark |
| Controls da `kpm-probe` | 27, todos com `ricRequestorID` 1003 e `ricInstanceID` 9 (a subscrição dela) |
| ACKs recebidos pela `kpm-probe` | 27, todos com subid RMR 9, correlacionados, sem repasse |
| ACK alheio recebido / ACK entregue a outra xApp | 0 / 0 |
| Alarme `ack_routing` | não disparou |
| Latência do ACK | mediana 22 ms, máximo 909 ms |
| Cadeia do primeiro Control | KPM_t0 da subscrição da `kpm-probe`, Control, ACK e KPM_t1 |

Descrição: números do dissecador e dos eventos das xApps da execução; o PCAP e os eventos estão em `experiments/e2_dissection/` e `experiments/xapp_logs/` com o mesmo nome.

Dois ajustes saíram dessa execução:
- **Dissecador:** com várias subscrições no nó, ele pegava a primeira subscrição do PCAP (a da EnergySaver, subid 1) e marcava o KPM_t0 errado. Agora a cadeia usa a subscrição cujo `ricInstanceID` é o do Control e volta à primeira quando não há par (`assign_chain_roles`).
- **Efeito na RAN: nenhum Control foi aplicado.** O veredito saiu `NOT_TESTABLE`, e a causa não é a regra.
  - O NORI agenda a aplicação do Control no tempo de parede decorrido desde o início (âncora `apply` do desenho v5), e a simulação em tempo real atrasou.
  - Na 9305, os 40 s simulados levaram 320 s de parede. O primeiro Control caiu em t = 56,6 s, e os 27 ficaram para depois do fim (39,5 s).
  - As duas fatias terminaram em 151,5 Mb/s, sem cota.
  - O ACK sai na recepção (patch `0001-rc-control-ack`), por isso a cadeia E2 parecia completa.

<table>
<thead>
<tr><th rowspan="2">Execução</th><th rowspan="2">xApps assinando</th><th rowspan="2">Atraso no fim</th><th colspan="3">Controls</th><th rowspan="2">Vazão SST 2 no fim</th><th rowspan="2">Efeito</th></tr>
<tr><th>enviados</th><th>aplicados</th><th>instante da aplicação</th></tr>
</thead>
<tbody>
<tr><td><code>nori_S8_B0_relj_ack_seed9303</code></td><td align="right">2</td><td align="right">186 s</td><td align="right">1</td><td align="right">1</td><td align="right">35,0 s</td><td align="right">76,4 Mb/s</td><td><code>CONSISTENT</code></td></tr>
<tr><td><code>nori_S8_B3_demo_seed9304</code></td><td align="right">2</td><td align="right">175 s</td><td align="right">1</td><td align="right">1</td><td align="right">26,9 s</td><td align="right">76,4 Mb/s</td><td><code>CONSISTENT</code></td></tr>
<tr><td><code>nori_S8_B3_rtmgrpatch_seed9305</code></td><td align="right">13</td><td align="right">281 s</td><td align="right">27</td><td align="right">0</td><td align="center">—</td><td align="right">151,5 Mb/s</td><td><code>NOT_TESTABLE</code></td></tr>
</tbody>
</table>

Descrição: cada linha é uma execução do S8. O atraso é o tempo de parede decorrido menos o tempo simulado no fim da série. O instante de aplicação segue a âncora `apply`, e o efeito é a regra v5 (a v6 dá o mesmo).

Mesmo com uma ou duas xApps, a simulação atrasa de 175 a 186 s em 40 s simulados. O Control só chega à RAN porque sai cedo, antes de t = 3 s. O `slice_effect.py` agora informa o atraso e quantos Controls foram aplicados antes do fim, e dá esse motivo explícito. Os veredictos das regras não mudaram; a 9303 e a 9304 continuam `CONSISTENT`.

**Correção no NORI (patch `0004-rdl-control-no-tempo-simulado`, 27/11).** O trabalho que chega pela thread do E2 (SCTP) agora roda no tempo simulado corrente.
- **Fila:** a thread do E2 só põe o trabalho numa fila protegida por mutex (`PostToSimulation`).
- **Escoamento:** um evento da própria simulação, iniciado no construtor do `E2Interface` e reagendado a cada 1 ms simulado, esvazia a fila (`DrainPostedEvents`).
- **O que passa pela fila:**
  - as cotas de PRB do E2SM-RC;
  - os controles RC e CCC do `0002`;
  - o primeiro relatório de cada subscrição, KPM e CCC (os seguintes já eram agendados pela própria simulação).
- **O que não muda:** o ACK das cotas (`0001`) continua saindo na recepção.
- **Lock e entrega:** o patch está no `versions.lock`, junto com o `0002` e o `0003`, e o chart o aplica no início do pod.

Uma regra de efeito para vários Controls (janelas entre aplicações consecutivas) exigiria um pré-registro novo. Ela só faz sentido depois dessa correção.

### 6.3 Mesmo defeito no resultado das propostas (RMR 30001)

A tabela de 27/11 mostra a mesma família de defeito no caminho de volta da RDL para as proponentes. Para o 30001 (`RDL_ACTION_RESULT`, o `NOT_SELECTED` com o motivo), o RtMgr gera 24 linhas com a mesma chave (`generateXappToXappRoutes`), em ordem que varia a cada regeneração:
- 12 linhas `mse|30001,<kpm-probe>|-1|<uma xApp>`, uma por proponente;
- 12 linhas `mse|30001|-1|<as 12 xApps separadas por ponto e vírgula>`.

A RMR da `kpm-probe` guarda só a última. Se a última for a genérica, o resultado vai por difusão a todas as proponentes. Se for uma das específicas, vai a uma proponente só, que pode não ser a autora da proposta. Na tabela de 13:42 a última era a genérica: o resultado chegava a todas.

Com uma única proponente, como nas execuções até a 9304, isso não importa. Com as xApps em pods, o destino do 30001 passa a depender da ordem.

**Solução aplicada (29/11): resposta direta à proponente.** A RDL guarda a origem RMR de cada `xapp_id` quando recebe a proposta (por exemplo `service-ricxapp-xapp-qslice-rmr.ricxapp:4560`). O `NOT_SELECTED` vai para essa origem por *wormhole* (`rmr_wh_open` e `rmr_wh_send_msg` do ricxappframe 3.2.2), sem passar pela tabela de rotas.
- O *wormhole* fica aberto e é reaproveitado. Se o envio falhar, ele é fechado.
- Sem origem conhecida, ou com falha no *wormhole*, o envio cai na tabela de rotas. O evento `action_result` registra o caminho (`delivery`: `wormhole` ou `route_table`) e o destino.
- Vale para a `kpm-probe` (`notify_refusals`) e para a RDL em `src/rdl_xapp.py` (`_send_result`). Os testes estão em `tests/unit/test_kpm_probe_result_direct.py`.
- Não mexe no O-RAN SC. A alternativa, ampliar o patch do RtMgr para juntar numa linha só os destinos de um mesmo remetente e tipo, ficou de fora.

| Execução | Recusa para | Caminho | Quem recebeu |
| :-- | :-- | :-- | :-- |
| `nori_S8_B3_simtime12_seed9310` (antes) | `embb_throughput` | tabela de rotas | as três proponentes: `embb_throughput`, `qslice` e `ranslicer` |
| `nori_S8_B3_res30001_seed9311` (depois) | `embb_throughput` | *wormhole* para `service-ricxapp-xapp-embb-throughput-rmr.ricxapp:4560`, estado RMR 0 | só a `embb_throughput` |

Descrição: dois S8 com as mesmas três proponentes em pods. A coluna "Quem recebeu" vem dos eventos de cada xApp.
- **Implantação:** de início, o `helm upgrade` da `kpm-probe` passava do limite de 1 MB do segredo da release, e o `kpm_probe.py` foi trocado direto no ConfigMap. Ainda em 29/11 a release foi reduzida: os pacotes `src` e da RDL-N2 foram para ConfigMaps próprios, fora da release, e o pod confere o sha256 de cada um (docs/04 §7.4). A `kpm-probe` N12 voltou a ser implantada pelo `scripts/deploy_kpm_probe.sh` (revisão 33).

### 6.4 Ordem de subida dos componentes (29/11)

Na noite de 27 para 28/11, o host ficou sem memória: o Windows chegou a 10 MB livres, e o WSL a carga 92. Somavam-se a RDL N12 com torch, 12 xApps em pods, os rApps em reinício em laço e a recompilação do NORI com o `0004`. O RIC reiniciou por testes de vida estourados: o E2Mgr 22 vezes, o RtMgr 17 e o SubMgr 14. Depois disso, três execuções seguidas saíram sem cadeia E2, cada uma por uma quebra na ordem dos componentes:

| Execução | O que o PCAP e os logs mostram | Causa | Correção |
| :-- | :-- | :-- | :-- |
| `nori_S8_B3_simtime_seed9306` | só o E2 Setup Request, sem resposta; 40 s simulados em cerca de 28 h | host em *thrashing*; o RIC não respondeu | aliviar o host (xApps ociosas e rApps quebrados escalados para zero) |
| `nori_S8_B3_simtime_seed9307` | E2 Setup Failure; o E2Mgr recebeu HTTP 400 do RtMgr ("E2TAddress doesn't exist") | o RtMgr reiniciou depois do E2Term e perdeu o registro do E2T | reiniciar o E2Term depois do RtMgr (ele se registra de novo) |
| `nori_S8_B3_simtime_seed9308` | o E2Term recebeu o E2 Setup e o descartou com `RMR_ERR_NOENDPT` (tipo 12001) | o NORI conectou cerca de 1 min depois do reinício do E2Term, antes de a tabela do RtMgr chegar | esperar a tabela completa com a rota 12001 antes do NORI |

Descrição: cada linha é uma tentativa do S8 de verificação do patch `0004`, com o sintoma, a causa e a correção.

Havia ainda um quarto atraso, que não chegou a derrubar execução. Até sair do AppMgr, cada xApp escalada para zero fazia o RtMgr esperar cerca de 12 s a cada distribuição ("invalid Wormhole ID").

A sequência de implantação, as regras de reinício e a verificação automática (`scripts/bancada_ordem.sh`, chamada pelo `run_nori_scenario.sh` antes de cada execução) estão no docs/04 §7.0.

Com a bancada em ordem, `nori_S8_B3_simtime_seed9309` teve a cadeia completa: 334 mensagens E2AP com concordância do tshark, 2 Controls com o `ricInstanceID` da subscrição da `kpm-probe` e 2 ACKs pela rota dela. Com o `0004`, os dois Controls foram aplicados dentro da simulação, em t = 1,70 s e t = 2,70 s, e a vazão da URLLC caiu de cerca de 100 Mb/s para 44,7 Mb/s com a cota de 12 %. O efeito pela regra pré-registrada saiu `NOT_TESTABLE` só porque a decisão veio na 4.ª Indication: a janela de 4 s antes do Control não existe. Os pré-registros decidem na 12.ª Indication, e a verificação com esse valor é `nori_S8_B3_simtime12_seed9310`:

| Medida | `nori_S8_B3_simtime12_seed9310` |
| :-- | :-- |
| Cadeia E2 | completa; 332 mensagens E2AP; concordância do tshark |
| Control | decisão da RDL na 12.ª Indication; cotas eMBB 90 % e URLLC 10 %; ACK em 2,9 ms, correlacionado, pela subscrição da `kpm-probe` |
| Aplicação | dentro da simulação (patch `0004`) |
| Vazão por fatia | eMBB 151,49 → 151,49 Mb/s; URLLC 151,49 → 37,46 Mb/s (−75,3 %) |
| Efeito, regra v6 | `CONSISTENT`: previsão da curva 37,46 Mb/s, erro 0,0 % |
| Efeito, regra v5 | `NOT_TESTABLE`: o teto de 10 % fica fora da faixa medida na calibração (deixa-um-fora) |

Descrição: números do dissecador e do `slice_effect.py` da execução, com a RDL N12 na `kpm-probe` e as três proponentes do S8 em pods.

Com o `0004` e a bancada em ordem, o Control enviado pelo RIC real muda a RAN dentro da simulação e no tamanho previsto. A regra para vários Controls (janelas entre aplicações) continua dependendo de pré-registro novo.

## 7. Memória do WSL

O WSL tem 4,9 GB.

**Medição de 27/11** (`memory.current` do cgroup de cada pod), com o NORI rodando o S8 no J:

| Pod ou grupo | Memória |
| :-- | :-- |
| NORI (`nori-ns3`, ns-3 com 1 gNB e 2 UEs) | 1153 MB |
| Neo4j (grafo de conhecimento) | 422 MB |
| A1-PMS 2.8.1 | 234 MB |
| Grafana | 137 MB |
| `kpm-probe` | 85 MB |
| `nori-proponentes` | 63 MB |
| os 7 pods do `ricplt` juntos | cerca de 95 MB |

Descrição: memória ocupada por pod durante a execução. Ficaram 2,5 GB disponíveis no WSL.

- **As xApps em Python cabem:** cada uma ocupou de 60 a 90 MB.
- **O que falta medir:** o NORI com 3 a 4 gNBs e mais UEs, e o TS original com a QP e a AD, que carregam bibliotecas de aprendizado de máquina. Essa medição vem antes da primeira rodada (§8, etapa 3). Se não couber, as opções em ordem são:

1. limites de memória por pod;
2. várias xApps derivadas num mesmo pod;
3. aumentar a memória do WSL, o que depende do espaço no C:.

## 8. Etapas

1. Plataforma J e A1 com o adaptador oficial (§2 e §3).
2. Teste do RtMgr no J (§6).
3. Medição da memória com a plataforma e os pods (§7).
4. rApps no Non-RT RIC publicando pelo A1-PMS (§5).
5. RDL com N1 e N2 e as xApps como pods (§5).
6. NORI com um nó E2 por gNB e os novos controles; cenários portados (§4).
7. Remoção do orquestrador e dos scripts e testes que dependem dele.
