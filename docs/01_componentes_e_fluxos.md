# 01 — Componentes e fluxos

Este documento reúne: [Parte A — SMO, Non-RT RIC e rApp: ligação da RDL ao GreenRAN](#parte-a--smo-non-rt-ric-e-rapp-ligação-da-rdl-ao-greenran); [Parte B — RIC real em todas as simulações e demonstrações](#parte-b--ric-real-em-todas-as-simulações-e-demonstrações); [Parte C — Arquitetura em escala: grafos e fluxos para 5G-Advanced e 6G](#parte-c--arquitetura-em-escala-grafos-e-fluxos-para-5g-advanced-e-6g).

Este é o mapa do projeto. Ele mostra:

- cada componente e se é simulado, emulado ou real;
- quem se registra em quem;
- os protocolos, as portas e os tipos de mensagem;
- o que cada ação faz em cada pilha;
- o papel do PCAP e do tshark;
- cada fluxo, da subida da bancada até o certificado.

Os detalhes ficam nos outros documentos:

- o algoritmo de decisão, em [02](02_modelo_de_decisao_h_rdl.md);
- os cenários, em [03](03_cenarios_e_conflitos.md);
- os comandos, em [04](04_instalacao_e_operacao.md) e [05](05_observabilidade_e_campanhas.md);
- os resultados, em [06](06_metodologia_e_resultados.md);
- os gates e os achados, em [07](07_certificacao_e_achados.md).

> **Situação em 2026-12-15.**
>
> - **RIC no Release J** desde 2026-11-27, com A1 real pelo A1-PMS ([Parte B](#parte-b--ric-real-em-todas-as-simulações-e-demonstrações)).
> - **NORI com os patches 0001–0005** do lock ([09, Parte A](09_bancada_nori.md#parte-a--relatório-técnico-dos-patches-do-nori-ns-342--5g-lena--e2sim)).
> - **SDL real obrigatório**, inclusive nos testes ([04](04_instalacao_e_operacao.md)).
> - **Pilha nativa em malha aberta ou fechada** ([08](08_malha_fechada.md)); bancada em k3s ou kubeadm ([04, Parte C](04_instalacao_e_operacao.md#parte-c--bancada-em-k3s-ou-em-kubernetes-kubeadm-duas-modalidades-de-cluster)).
> - **Texto resumido em 2026-12-15.** Os números de seção não mudaram; o texto completo está no histórico do git (commit `9b153425`).

## 1. Visão geral

O projeto tem duas pilhas de simulação e uma xApp de decisão, a RDL-N1.

| Pilha | O que é | E2 | Malha | Para que serve |
| :-- | :-- | :-: | :-: | :-- |
| **Bancada NORI** | ns-3.42 + 5G-LENA + módulo NORI, em tempo real, ligada a um Near-RT RIC O-RAN SC de verdade (Release J; Release I até 2026-11-27) | real (SCTP, E2AP v3.01) | fechada | certificar a cadeia KPM_t0 → RDL-N1 → E2SM-RC → ACK → KPM_t1 (gates G1–G5) |
| **Pilha nativa** | ns-3.48 + 5G-LENA v5.1, sem E2 | não há | aberta ou fechada | aberta: comparar B0–B3 com cronograma de ações fixo (gate G0); fechada: xApps em execução e braços B0, B3, N12 e N12G, com o SDL do RIC real (orquestrador) |

```mermaid
flowchart LR
    subgraph WSL["WSL2 (Ubuntu 24.04) · k3s v1.26.5"]
        subgraph RICSIM["namespace ricsim"]
            NORI["Pod nori-ns3<br/>ns-3.42 + 5G-LENA + NORI<br/>(gNB e UEs simulados,<br/>agente E2 real)"]
            TCP["tcpdump<br/>raw/e2_sctp.pcap"]
        end
        subgraph RICPLT["namespace ricplt · Near-RT RIC Release J"]
            E2T["E2Term"]
            E2M["E2Mgr"]
            SUB["SubMgr"]
            RTM["RtMgr"]
            APP["AppMgr"]
            A1["A1 Mediator"]
            DB[("DBaaS<br/>(Redis / SDL)")]
        end
        subgraph RICXAPP["namespace ricxapp"]
            XA["xApp kpm-probe<br/>+ RDL-N1 embutida"]
        end
        subgraph MON["namespace monitoring"]
            INF[("InfluxDB")]
            GRA["Grafana"]
        end
    end
    subgraph REPO["Repositório (Windows / WSL)"]
        COL["collect_nori_run.sh"]
        DIS["e2_pcap_dissect.py<br/>+ tshark 4.2.2"]
        EFF["slice_effect.py"]
        CER["certify_chain.py<br/>(gates G0–G6)"]
    end

    NORI <-->|"SCTP 36422<br/>E2AP v3.01"| E2T
    TCP -.-|"captura"| NORI
    E2T <-->|RMR| E2M
    E2T <-->|RMR| SUB
    E2T <-->|RMR| XA
    RTM -->|"tabelas de rota RMR"| E2T & SUB & E2M & XA
    XA -->|"REST /ric/v1/register"| APP
    XA -->|"REST /ric/v1/subscriptions"| SUB
    XA -->|"REST /v1/nodeb/states"| E2M
    E2M & SUB & APP --- DB
    RTM --- A1
    NORI -->|"PCAP, FlowMonitor,<br/>manifesto"| COL
    XA -->|"eventos JSONL"| COL
    COL --> DIS --> EFF --> CER
    NORI -.->|"slice_series.csv"| INF
    XA -.->|"eventos"| INF
    INF --> GRA
```

### 1.1 Arquitetura e papel de cada componente

![Arquitetura da RDL no Near-RT RIC real](figures/01_arquitetura_e_modelagem/arquitetura_rdl_ric_real.png)

**Descrição:** as xApps pedem, a RDL decide, e só a RDL envia controle aos nós E2. As políticas descem do Non-RT RIC pela A1. As quatro gNBs são as do S6; os outros cenários de S0 a S8 têm uma ou duas. Versão editável: [`.drawio`](figures/01_arquitetura_e_modelagem/arquitetura_rdl_ric_real.drawio).

| Componente | Papel | Na bancada |
| :-- | :-- | :-- |
| **RMR** | leva as mensagens entre a plataforma e as xApps. Quem envia informa só o tipo da mensagem; o destino sai da tabela de rotas | sim |
| **Routing Manager** (RtMgr) | cria as tabelas de rotas do RMR e as distribui | sim |
| **Application Manager** (AppMgr) | registra as xApps | sim |
| **Subscription Manager** (SubMgr) | recebe o pedido de assinatura da xApp, por REST, e o leva ao nó E2 | sim |
| **E2 Manager** (E2Mgr) | mantém o cadastro e o estado dos nós E2 | sim |
| **E2 Term** | liga o RMR, de dentro do RIC, ao SCTP dos nós E2 | sim |
| **A1 Mediator** | recebe as políticas do Non-RT RIC e as entrega às xApps, por RMR | sim |
| **A1-PMS** | no Non-RT RIC, guarda as políticas dos rApps e as publica no A1 Mediator | sim |
| **Shared Data Layer** (SDL) | API de dados compartilhados sobre o Redis (`dbaas`); guarda os grafos, as decisões e as recusas da RDL | sim |
| **O1 Mediator** | expõe ao SMO métricas e estado dos componentes | não |
| **Alarm Manager** | reúne os alarmes e os envia ao Prometheus Alertmanager | não |

- **Séries temporais:** a camada de séries temporais do RIC (STSL) não é usada. O InfluxDB da bancada fica no namespace `monitoring`, fora do RIC, e só alimenta o Grafana.
- **Neo4j:** guarda o histórico do grafo de conhecimento. Nenhuma decisão depende dele ([02 §B.6](02_modelo_de_decisao_h_rdl.md#b6-onde-ficam-o-estado-e-o-grafo)).
- **Nós E2:** cada gNB simulada é um nó E2 inteiro, sem divisão em O-CU e O-DU.

## 2. O que é simulado, emulado ou real

Três termos, usados sempre no mesmo sentido neste repositório:

- **Simulado:** existe só como modelo dentro do ns-3. Não há rádio, UE ou núcleo de verdade.
- **Emulado:** um componente simulado que expõe uma interface real para fora do simulador, em tempo real. Do lado de fora, ele se comporta como o equipamento de verdade.
- **Real:** o software de produção, sem modificação de comportamento, rodando como processo próprio.

| Componente | Natureza | Onde roda | Papel | Versão |
| :-- | :-- | :-- | :-- | :-- |
| gNB, UEs, canal de rádio, escalonador MAC (5G-LENA) | **simulado** | dentro do ns-3 do pod `nori-ns3` | a RAN 5G NR: um gNB, dois UEs (UE 0 na fatia SST 1 = eMBB, UE 1 na SST 2 = URLLC) | 5G-LENA `78b7179` |
| Núcleo EPC e host remoto (ns-3) | **simulado** | dentro do ns-3 | origem do tráfego UDP downlink para os UEs | ns-3.42 `ab4cce0` |
| Nó E2 do NORI (agente E2 do gNB) | **emulado** | dentro do ns-3, com `RealtimeSimulatorImpl` | o gNB simulado fala E2AP v3.01 real, por SCTP real, com o RIC; o tempo simulado segue o relógio de parede | NORI `8a30867` + patches do lock (0001–0005, [09, Parte A](09_bancada_nori.md#parte-a--relatório-técnico-dos-patches-do-nori-ns-342--5g-lena--e2sim)) |
| Near-RT RIC (E2Term, E2Mgr, SubMgr, RtMgr, AppMgr, A1 Mediator, DBaaS) | **real** | k3s, namespace `ricplt` | plataforma O-RAN SC: termina o E2, roteia RMR, gerencia subscrições e nós | Release J (`ric-dep` j-release `505e5ef`) desde 2026-11-27; Release I (`0a6f18e`) antes |
| xApp `kpm-probe` | **real** | k3s, namespace `ricxapp` | assina KPM, decide com a RDL-N1 e envia o RIC Control | código do `src/` do commit implantado |
| RDL-N1 (núcleo de decisão) | **real** | biblioteca dentro da `kpm-probe` (e dentro do driver da pilha nativa) | Safety Guard → Perception → TVS/EEVS → Refinement | `src/core/`, `src/rdl_xapp.py` |
| xApps que propõem ações (xSlice/qSlice, Energy Saving, Traffic Steering, …) | **real** ou **emuladas por propostas**, conforme o modo | pods no `ricxapp` (modo `xapps` da `kpm-probe`); processo do orquestrador (malha fechada nativa); nenhum processo nos modos `catalog` e `hrdl` | em malha fechada, propõem a partir do KPM; em malha aberta, as propostas vêm do catálogo (`conflicts/catalog.json`) ou de duas políticas de referência (`hrdl_slice_loop.py`), iguais entre baselines e sementes | — |
| Pilha nativa (ns-3.48 + 5G-LENA v5.1) | **simulada** | WSL, fora do k3s | RAN e atuação inteiras dentro do simulador; sem E2 | ns-3.48 `d2add90`, 5G-LENA `cedcead` |
| `tcpdump` | **real** | pod `nori-ns3` | grava o SCTP/E2 do fio em `raw/e2_sctp.pcap` | do Ubuntu 20.04 |
| `tshark` | **real** | WSL (local) | decodificador independente do E2AP, gerado do ASN.1 oficial pelo Wireshark | 4.2.2 |
| InfluxDB e Grafana | **real** | k3s, namespace `monitoring` | séries ao vivo das simulações e vereditos | InfluxDB 2.7.4, Grafana 12.3.1 |

O que o PCAP mostra é tráfego E2 de verdade entre processos de verdade. Só a RAN atrás do nó E2 é modelo. Com o patch 0004, o Control é aplicado no tempo simulado (achado 73), e a janela de medição é ancorada nesse instante (06 §5.4, fora do repositório).

## 3. Componentes do NORI

Tudo abaixo roda dentro de um único pod (`deploy/helm/nori-ns3`), compilado no próprio pod, sem Docker. O detalhe de cada peça está no [README do chart](../deploy/helm/nori-ns3/README.md).

| Peça | O que faz |
| :-- | :-- |
| ns-3.42 + `RealtimeSimulatorImpl` | núcleo de eventos discretos, sincronizado com o relógio de parede |
| 5G-LENA (`nr`) | gNB, UEs, canal, PHY/MAC; escalonador `NrRLMacSchedulerOfdma`, que recebe as cotas de PRB por fatia |
| NORI (`contrib/nori`), classe `E2Interface` | agente E2 do gNB: faz o E2 Setup, responde subscrições, envia KPM a cada `E2Interface::E2Periodicity` e aplica o RIC Control |
| Função RAN 4: E2SM-CCC | configuração em JSON; confirma o Control com ACK (já no NORI original) |
| Função RAN 200: E2SM-KPM v3.00 | relatórios KPM: formato 1 (métricas do nó) e formato 3 (métricas por UE), enviados em par a cada período |
| Função RAN 300: E2SM-RC v3.01 | Control estilo 2, ação 6: cotas de PRB por fatia. O patch do projeto faz esta função responder com ACK |
| `e2sim` (`da6f82f`) + `asn1c` (Nokia `8b8028a`) | pilha E2AP/SCTP usada pelo NORI, com o código ASN.1 v3.01 gerado pelo `asn1c` |
| Exemplo `nori-rc-slicing-demo` | o cenário base: um gNB, dois UEs, duas fatias, tráfego UDP |
| Variante `nori-rc-slicing-flowmon` (gerada em `scratch/`) | o exemplo, mais três saídas: `flowmonitor.xml` no fim, `slice_series.csv` a cada 0,5 s simulado, e linhas `[RDL-UE]` com o registro RRC dos UEs |
| `run.sh` | resolve o IP do E2Term, inicia o `tcpdump`, roda o cenário e grava `execution_manifest.json`, `logs/`, `raw/` e `hashes.sha256` em `/workspace/runs/<run_id>/` |
| `entrypoint.sh` | prepara dependências, compila nos commits fixados, aplica os patches de `files/patches/` e grava `BUILD_INFO.json` |

Parâmetros que a bancada fixa em toda execução:

- `--ns3::E2Interface::E2Periodicity=1`: um par KPM por segundo. O NORI ignora o Event Trigger da subscrição; o padrão (10 ms) gera ~12 mil Indications por minuto.
- `--ipE2TermRic=<IP>`: o NORI só aceita IP; `run.sh` resolve o serviço do E2Term.
- 300 Mb/s oferecidos por UE nos desenhos de efeito (saturação), e 50 MHz na avaliação v7.

O sensor KPM do NORI tem limites conhecidos (06 §5.4, fora do repositório e [09 §2](09_bancada_nori.md)): `RRU.PrbUsedDl` passava dos PRBs disponíveis e `DRB.UEThpDl` saía sempre 0 antes dos patches. Por isso o efeito do Control é medido no FlowMonitor (`slice_series.csv`), não no KPM.

## 4. Quem registra em quem

| # | Quem | Registra-se em / anuncia para | Como | Resultado |
| --: | :-- | :-- | :-- | :-- |
| 1 | E2Term | E2Mgr | RMR 1100 (`E2_TERM_INIT`), depois keepalive RMR 1101/1102 | o E2Mgr conhece a instância do E2Term |
| 2 | E2Mgr | RtMgr | REST `POST /ric/v1/handles/e2t` | o RtMgr cria as rotas de e para o E2Term e as distribui |
| 3 | RtMgr | todos os endpoints RMR (E2Term, E2Mgr, SubMgr, xApps) | tabela de rotas pela porta de rotas do RMR (4561 nas xApps) | cada processo sabe para onde mandar cada tipo de mensagem |
| 4 | xApp `kpm-probe` | AppMgr | REST `POST /ric/v1/register` | o AppMgr avisa o RtMgr, que passa a incluir a xApp nas rotas; a xApp só fica pronta quando recebe a tabela |
| 5 | Nó E2 do NORI | E2Term | SCTP para 36422; E2AP `E2 Setup Request` com as funções 4, 200 e 300 | o E2Term repassa ao E2Mgr (RMR 12001), que responde (12002); o nó fica `CONNECTED` com MEID `gnb_268_341_00000001` |
| 6 | E2Mgr | RtMgr | REST `associate-ran-to-e2t` | o RtMgr passa a rotear mensagens com esse MEID para o E2Term certo |
| 7 | xApp `kpm-probe` | E2Mgr (consulta) | REST `GET /v1/nodeb/states` | a xApp descobre os nós `CONNECTED` |
| 8 | xApp `kpm-probe` | SubMgr | REST `POST /ric/v1/subscriptions` (porta 8088) | o SubMgr pede a rota da subscrição ao RtMgr e faz a subscrição E2 no nó |
| 9 | SubMgr | xApp `kpm-probe` | REST `POST /ric/v1/subscriptions/response` (porta 8080 da xApp) | a xApp recebe o `E2EventInstanceId`; a subscrição está ativa |

Duas condições de operação:

- **A1 Mediator implantado:** o RtMgr o tem fixo entre os componentes de plataforma. Sem ele, cada distribuição de rotas espera um timeout e estoura o prazo do SubMgr ([04 §7.2](04_instalacao_e_operacao.md#72-near-rt-ric-o-ran-sc-release-j)).
- **Ordem depois de reinícios:** RtMgr (até ficar pronto), E2Mgr, E2Term. Fora dessa ordem, a rota 1101 não existe e o E2 Setup fica sem resposta ([04 §9](04_instalacao_e_operacao.md#9-solução-de-problemas), achado 51 de [07](07_certificacao_e_achados.md#4-registro-de-achados-e-correções-novembro-de-2026)).

```mermaid
sequenceDiagram
    autonumber
    participant N as Nó E2 (NORI)
    participant T as E2Term
    participant M as E2Mgr
    participant R as RtMgr
    participant A as AppMgr
    participant X as xApp kpm-probe
    participant S as SubMgr

    rect rgb(245, 247, 250)
        Note over T,R: Subida da plataforma
        T->>M: RMR 1100 E2_TERM_INIT
        M->>R: POST /ric/v1/handles/e2t
        R-->>T: tabela de rotas
        R-->>M: tabela de rotas
        R-->>S: tabela de rotas
        M->>T: RMR 1101 keepalive (periódico)
        T-->>M: RMR 1102
    end
    rect rgb(240, 248, 255)
        Note over X,A: Registro da xApp
        X->>A: POST /ric/v1/register
        A->>R: xApp nova
        R-->>X: tabela de rotas (porta 4561)
        Note over X: rmr_ready, pod pronto
    end
    rect rgb(240, 253, 244)
        Note over N,M: Registro do nó E2
        N->>T: SCTP INIT … COOKIE ACK (porta 36422)
        N->>T: E2 Setup Request (funções 4, 200, 300)
        T->>M: RMR 12001
        M->>R: associate-ran-to-e2t
        M-->>T: RMR 12002
        T-->>N: E2 Setup Response
        Note over M: nó CONNECTED (MEID gnb_268_341_00000001)
    end
```

## 5. Protocolos, portas e mensagens

### 5.1 Protocolos

| Protocolo | Entre | Uso |
| :-- | :-- | :-- |
| **E2AP v3.01** sobre **SCTP** (PPID 70), codificação APER | nó E2 ↔ E2Term | E2 Setup, Subscription, Indication, Control, ACK/Failure |
| **E2SM-KPM v3.00** (dentro do E2AP) | nó → xApp | conteúdo das Indications: métricas do nó (formato 1) e por UE (formato 3) |
| **E2SM-RC v3.01** (dentro do E2AP) | xApp → nó | conteúdo do Control: cotas de PRB por fatia |
| **E2SM-CCC** (dentro do E2AP) | xApp → nó | conteúdo do Control de célula: potência e estado |
| **RMR** (RIC Message Router, TCP) | componentes do RIC ↔ xApps | transporte interno; cada mensagem tem um tipo (`mtype`) e, quando vai para um nó, o MEID |
| **REST/HTTP** | xApp ↔ AppMgr, E2Mgr, SubMgr; E2Mgr ↔ RtMgr | registro, consulta de nós, pedido e notificação de subscrição |
| **Redis (SDL)** | E2Mgr, SubMgr, AppMgr ↔ DBaaS | estado persistente da plataforma |
| **Kubernetes API** | scripts ↔ k3s | implantação (Helm), `exec` no pod do NORI, cópia da evidência |
| **HTTP (line protocol)** | `influx_feeder.py` → InfluxDB | séries para o Grafana |

### 5.2 Portas

| Serviço | Endereço | Porta |
| :-- | :-- | :-- |
| E2Term SCTP | `service-ricplt-e2term-sctp-alpha.ricplt` | 36422 (NodePort 32222) |
| SubMgr REST | `service-ricplt-submgr-http.ricplt` | 8088 (a 8080 só responde ao health check) |
| E2Mgr REST | `service-ricplt-e2mgr-http.ricplt` | 3800 |
| AppMgr REST | `service-ricplt-appmgr-http.ricplt` | 8080 |
| xApp `kpm-probe` | `service-ricxapp-kpm-probe-http` / `-rmr` | 8080 (HTTP), 4560 (RMR dados), 4561 (RMR rotas) |
| InfluxDB | `svc/influxdb2.monitoring` (port-forward local) | 80 → 18086 |
| Grafana | `svc/grafana.monitoring` (port-forward local) | 80 → 3000 |

### 5.3 Tipos de mensagem RMR

| `mtype` | Nome | De → para | Papel na cadeia |
| --: | :-- | :-- | :-- |
| 1100 | `E2_TERM_INIT` | E2Term → E2Mgr | registro do E2Term |
| 1101 / 1102 | `E2_TERM_KEEP_ALIVE_REQ` / `_RESP` | E2Mgr ↔ E2Term | vida do E2Term |
| 12001 / 12002 | `RIC_E2_SETUP_REQ` / `_RESP` | E2Term ↔ E2Mgr | registro do nó E2 |
| 12010 | `RIC_SUB_REQ` | SubMgr → E2Term | pedido de subscrição para o nó |
| 12011 / 12012 | `RIC_SUB_RESP` / `RIC_SUB_FAILURE` | E2Term → SubMgr | resposta do nó |
| 12020 / 12021 | `RIC_SUB_DEL_REQ` / `_RESP` | SubMgr ↔ E2Term | remoção quando o nó cai ou a xApp para |
| 12050 | `RIC_INDICATION` | E2Term → xApp | KPM do nó, roteado pelo subscription id |
| 12040 | `RIC_CONTROL_REQ` | xApp → E2Term | Control para o nó (buffer RMR com o MEID) |
| 12041 / 12042 | `RIC_CONTROL_ACK` / `RIC_CONTROL_FAILURE` | E2Term → xApp | desfecho do Control |
| 20010 / 20011 | `A1_POLICY_REQUEST` / `A1_POLICY_RESPONSE` | A1 Mediator ↔ xApp | política A1 e resposta da xApp |
| 30000 | `RDL_ACTION_PROPOSAL` (do projeto) | xApps → RDL | proposta em JSON; na bancada, quem recebe é a `kpm-probe`, com a RDL dentro |
| 30001 | `RDL_ACTION_RESULT` (do projeto) | RDL → xApps | recusa, com o motivo |

### 5.4 Identificadores E2

| Identificador | Valor na bancada | Origem |
| :-- | :-- | :-- |
| MEID do nó | `gnb_268_341_00000001` | nome que o E2Mgr dá ao nó a partir do Global gNB ID (PLMN e gNB ID) do E2 Setup |
| RAN function KPM | 200 | anunciada no E2 Setup; usada na subscrição |
| RAN function RC | 300 | anunciada no E2 Setup; usada no Control |
| RAN function CCC | 4 | anunciada no E2 Setup; usada no Control de `TX_POWER` e `CELL_STATE`. O item dela traz o OID do KPM, e o dissecador a classifica como KPM |
| RICrequestID da subscrição | requestor 123 (SubMgr), instância = subscription id | atribuído pelo SubMgr |
| RICrequestID do Control | requestor 1003 a 1008, um por parâmetro; instância 1, 2, … | atribuído pela xApp; no B0 cada Control tem instância própria |
| OID do E2SM-RC anunciado | `1.3.6.1.4.1.53148.1.3.2.3` (NORI) | o tshark 4.2 só conhece `…53148.1.1.2.3` e cai no dissector KPM (aviso "Dissector version mismatch") |

## 6. Tabela de ações

### 6.1 Parâmetros e o que cada pilha faz com eles

O catálogo canônico de parâmetros está em `src/e2/rc/control_parameter.py`. Qualquer outro parâmetro é recusado (*default-deny*).

| Parâmetro | Faixa | Pilha nativa (dentro do ns-3) | Bancada NORI (E2SM-RC) |
| :-- | :-- | :-- | :-- |
| `PRB_QUOTA` | 0–100 % | máscara de RBGs do escalonador do gNB alvo | **atuável só no gNB 0:** Control com cotas por fatia; eMBB (SST 1) recebe o teto `v`, URLLC (SST 2) recebe `100 − v` |
| `TX_POWER` | −10 a 43 dBm | `NrGnbPhy::SetTxPower` | não atuável: o E2SM-RC do NORI não tem potência; decidida e registrada em `not_actuated` |
| `HANDOVER` | ID da célula | handover X2, escalonado em 10 ms por UE | não atuável: o NORI tem um único gNB e só registra handover em log |
| `SCHEDULER_WEIGHT` | 1–100 | não usado nos cenários | não atuável |
| qualquer parâmetro nos gNBs 1–3 | — | atuado no gNB correspondente | não atuável (um único gNB) |

Conteúdo do Control E2SM-RC que a xApp envia (o que o NORI decodifica em `model/ric-control-message.cc`):

- Control Header Format 1, estilo 2, ação 6;
- Control Message Format 1, parâmetro 1 (lista de políticas);
- por fatia: 3 = SST, 4 = PRB máximo (o teto), 5 = PRB mínimo, 6 = PRB dedicado.

O codec é [`src/e2/v3/codec.py`](../src/e2/v3/codec.py).

### 6.2 Modos de decisão da xApp `kpm-probe`

| `rc.decision` | Quem decide | Propostas | `decision_source` | Aceito no G4 |
| :-- | :-- | :-- | :-- | :-: |
| `hrdl` | RDL-N1 sobre o KPM_t0 ([`hrdl_slice_loop.py`](../src/closed_loop/hrdl_slice_loop.py)) | duas políticas de referência: `xapp-qos-xslice` (prioridade 90) e `xapp-embb-throughput` (prioridade 60) | `H_RDL` | sim |
| `catalog` + baseline B3 | RDL-N1 ([`catalog_loop.py`](../src/closed_loop/catalog_loop.py)) | as do cenário do catálogo (`/data/rdl_scenario`) | `H_RDL` | sim |
| `catalog` + B0/B1/B2 | `decide_baseline` | as do cenário do catálogo | `BASELINE_B0` / `_B1` / `_B2` | não (são os comparadores do G5) |
| `fixed` | ninguém: cotas de `rc.sliceQuotas` | — | `FIXED_PROBE` | não |

### 6.3 Baselines

| Baseline | Regra | Pilha nativa | Bancada NORI |
| :-: | :-- | :-- | :-- |
| B0 | sem coordenação: cada proposta é aplicada na chegada | ação aplicada na chegada | um Control por proposta atuável, em sequência; cada ACK correlacionado pelo `RICInstanceID` |
| B1 | FIFO por janela e alvo | aplicada no fechamento da janela de 200 ms | um Control com a primeira proposta |
| B2 | prioridade estática por janela e alvo | idem | um Control com a de maior prioridade |
| B2V | o B2 com a checagem de limites da RDL antes da escolha (`check_bounds`); sem trava, arbitragem nem A1 ([pré-registro 30](preregistros/30_prioridade_com_validacao_s7.md)) | só no RIC real, na decisão por janela | um Control com a de maior prioridade entre as que passam |
| B3 | RDL-N1 (Safety Guard, TVS, EEVS, Refinement) | idem | um Control com a ação selecionada pela RDL-N1 |

A decisão de cada cenário (S0–S8) na bancada está em [03 §4](03_cenarios_e_conflitos.md#4-cenários-na-bancada-nori-porte-de-s0s8-com-e2-real).

## 7. PCAP ou tshark?

Os dois. São coisas diferentes e a certificação exige ambos.

| | O que é | Quem produz | Papel |
| :-- | :-- | :-- | :-- |
| **PCAP** (`raw/e2_sctp.pcap`) | os bytes do fio: todo o SCTP entre o nó E2 e o E2Term | `tcpdump -i any "sctp or port 36422"`, dentro do pod do NORI, iniciado pelo `run.sh` | a **evidência**; seu sha256 vai para `hashes.sha256` e o certificador confere |
| **Dissecador próprio** (`e2_pcap_dissect.py`) | leitor de PCAP, remontagem SCTP e cabeçalho APER do E2AP-PDU | o projeto, só com a biblioteca padrão; não usa o codec da xApp | classifica cada mensagem (Setup, Subscription, Indication, Control, ACK) e acha a cadeia KPM_t0 → Control → ACK → KPM_t1 |
| **tshark** (Wireshark 4.2.2) | decodificador gerado do ASN.1 oficial do E2AP | terceiros, independente do projeto | **confirmação independente**: mensagem a mensagem, compara tipo de PDU, código de procedimento, RICrequestID e RANfunctionID |

Regras:

- O R14 só fica `PASS` quando o dissecador e o tshark concordam em todas as mensagens e o hash do PCAP confere.
- Sem tshark, o R14 fica `WARN` e os gates E2 (G1, G3, G4) não são certificados.
- Cada Indication do PCAP é casada por sha256 com a recebida pela xApp (`kpm_probe_events.jsonl`). O Control e o ACK também são casados byte a byte com o registro da xApp.
- O tshark confirma o E2AP do Control. O conteúdo E2SM-RC não, por causa do OID: ele é conferido pelo codec, nos testes de ida e volta, e pelo próprio NORI, que só envia o ACK depois de decodificar ao menos uma cota.
- Ao vivo, o `e2ap_live.sh` canaliza o `tcpdump` do pod direto para o tshark local ([05 §2.2](05_observabilidade_e_campanhas.md#22-protocolo-e2ap-e2ap)). Isso serve só para acompanhar: a evidência é o PCAP gravado.

## 8. Fluxos

### 8.1 Subida e registro

Ver a [seção 4](#4-quem-registra-em-quem). Comandos: [04 §7](04_instalacao_e_operacao.md#7-bancada-e2-real-near-rt-ric-nori-e-xapp).

### 8.2 Subscrição KPM

```mermaid
sequenceDiagram
    autonumber
    participant X as xApp kpm-probe
    participant M as E2Mgr
    participant S as SubMgr
    participant R as RtMgr
    participant T as E2Term
    participant N as Nó E2 (NORI)

    X->>M: GET /v1/nodeb/states
    M-->>X: gnb_268_341_00000001 CONNECTED
    X->>S: POST /ric/v1/subscriptions (MEID, função 200,<br/>Event Trigger formato 1 1000 ms, Action Definition estilo 1)
    S-->>X: 201 + SubscriptionId
    S->>R: POST /ric/v1/handles/xapp-subscription-handle
    R-->>T: rota 12050 com o subscription id → xApp
    S->>T: RMR 12010 (MEID)
    T->>N: RIC Subscription Request (requestor 123)
    N-->>T: RIC Subscription Response
    T-->>S: RMR 12011
    S->>X: POST /ric/v1/subscriptions/response (E2EventInstanceId ≠ 0)
```

O Event Trigger e a Action Definition são codificados em APER com `asn1tools`, a partir do ASN.1 do próprio NORI, baixado no commit fixado e conferido por sha256. Se o nó cai, a xApp apaga a subscrição (RMR 12020/12021, via SubMgr).

### 8.3 Indications KPM e o par do período

1. A cada `E2Periodicity`, o NORI envia duas Indications com menos de 1 ms entre elas: formato 1 (nó) e formato 3 (UEs).
2. O E2Term as entrega à xApp por RMR 12050. A ordem pode vir trocada.
3. A xApp decodifica as duas e registra cada uma no evento `kpm`, com o sha256 do payload.
4. A decisão só dispara quando a Indication recebida **completa o par do período**: nó e UEs, em qualquer ordem, chegados a no máximo 0,5 s um do outro (`kpm_pairing.pair_complete`, achado 48).
5. O gatilho é a N-ésima Indication (`rc.afterIndications`, 12 nas campanhas).
6. A decisão registra o sha256 das duas Indications usadas: `kpm_node_sha256` e `kpm_ues_sha256`.

### 8.4 Decisão, Control e ACK (o closed loop)

```mermaid
sequenceDiagram
    autonumber
    participant N as Nó E2 (NORI)
    participant T as E2Term
    participant X as xApp kpm-probe
    participant H as RDL-N1 (dentro da xApp)

    N->>T: Indication formato 1 (nó)
    T->>X: RMR 12050
    N->>T: Indication formato 3 (UEs)
    T->>X: RMR 12050 → par completo = KPM_t0
    X->>H: estado (PRBs, UEs, fatias) + propostas
    H->>H: Safety Guard → Perception → TVS/EEVS → Refinement
    H-->>X: ação selecionada (ex.: PRB_QUOTA 80 no gNB 0)
    X->>T: RMR 12040 com MEID (E2SM-RC, requestor 1003)
    T->>N: RIC Control Request (função 300)
    N->>N: aplica as cotas no escalonador
    N-->>T: RIC Control Acknowledge (patch do projeto)
    T-->>X: RMR 12041 → control_outcome
    N->>T: Indication seguinte = KPM_t1
    T->>X: RMR 12050
```

Tempos medidos:

| Medida | Valor | Fonte |
| :-- | :-- | :-- |
| Decisão do RDL-N1 (TVS) | 1,3 ms | `nori_hrdl_loop_seed1` |
| Control → ACK, sem decisão (cotas fixas) | 1,9 ms | `nori_rc_control_seed1` |
| Control → ACK, incluindo a decisão | 14,8 ms | `nori_hrdl_loop_seed1` |
| Período KPM | 1 s (um par) | `E2Periodicity=1` |
| Início do efeito na RAN | quando o tempo simulado alcança o relógio de parede do Control (~12 s simulados depois, em 40 s de simulação) | desenho v4/v5 |

Se o nó responder RIC Control Failure (12042), a xApp registra `control_outcome` com a falha. Se não houver nada atuável, a xApp registra `control_decision` e não envia Control.

### 8.5 Medição do efeito na RAN

1. A variante do NORI grava `raw/slice_series.csv` a cada 0,5 s simulado: contadores do FlowMonitor por UE/fatia, com o tempo simulado e o relógio de parede.
2. `slice_effect.py` toma o instante do Control no PCAP, converte para tempo simulado e acha o instante de aplicação.
3. As cotas vêm dos bytes do Control no PCAP, não do log da xApp.
4. A vazão antes e depois é comparada com a previsão. O resultado sai como `CONSISTENT` ou `INCONSISTENT`.
5. Há duas regras:
   - **v5:** curva absoluta de ~3,8 Mb/s por ponto percentual de PRB.
   - **v6:** razão relativa à vazão sem restrição. É a regra adotada no G4 para execuções a partir de 2026-11-09T02:51:46Z.

A regra v7 mostrou que a cota age sobre PRBs absolutos da portadora (06 §5.7, fora do repositório).

### 8.6 Coleta da evidência e certificação

```mermaid
flowchart LR
    A["Pod nori-ns3<br/>/workspace/runs/&lt;run_id&gt;/<br/>manifesto, logs, raw/e2_sctp.pcap,<br/>flowmonitor.xml, slice_series.csv"] -->|"collect_nori_run.sh<br/>(kubectl cp)"| B["experiments/runs/&lt;run_id&gt;/"]
    X["xApp: /data/logs/kpm_probe_events.jsonl"] -->|"recorte pelo intervalo da execução"| C["experiments/xapp_logs/&lt;run_id&gt;/"]
    B --> D["e2_pcap_dissect.py + tshark 4.2.2"]
    C --> D
    D --> E["experiments/e2_dissection/&lt;run_id&gt;/<br/>e2_messages.json, messages.tsv,<br/>tshark_fields.tsv, hashes.sha256"]
    E --> F["slice_effect.py<br/>slice_effect.json (v5) e slice_effect_v6.json"]
    B --> F
    F --> G["certify_chain.py<br/>regras R1–R14, gates G0–G6"]
    E --> G
    C --> G
    G --> H["reports/certification/certificate_&lt;UTC&gt;.md"]
```

| Gate | O que exige | Onde vem a prova |
| :-: | :-- | :-- |
| G0 | manifestos completos, commits iguais ao `versions.lock` | manifesto + `BUILD_INFO.json` |
| G1 | E2 Setup, Subscription e Indication externos | PCAP + tshark (R14) |
| G2 | decisão RDL-N1 funcional | testes (só local) |
| G3 | Control e ACK/Failure correlacionados | PCAP + registro da xApp |
| G4 | cadeia KPM_t0 → decisão RDL-N1 → Control → ACK → KPM_t1, em ordem, com efeito `CONSISTENT` | PCAP + xApp + `slice_effect` |
| G5 | ≥ 30 unidades (cenário, semente) pareadas em B0–B3 com E2 real | campanha do G5 |
| G6 | G4 + G5 + reprodução independente | — |

O estado de cada gate está em [07 §3](07_certificacao_e_achados.md#3-gates-de-evidência).

### 8.7 Observabilidade ao vivo

```mermaid
flowchart LR
    S["slice_series.csv<br/>(pod nori-ns3)"] --> F["influx_feeder.py"]
    E["kpm_probe_events.jsonl<br/>(pod kpm-probe)"] --> F
    V["slice_effect*.json e certificado<br/>(repositório)"] --> F
    F -->|"line protocol<br/>bucket simulacoes, org rdl"| I[("InfluxDB")]
    I --> G["Grafana<br/>http://localhost:3000"]
```

| Measurement | Origem | Conteúdo |
| :-- | :-- | :-- |
| `nori_slice` | `slice_series.csv` | vazão e atraso por fatia, com o tempo simulado |
| `xapp_kpm_node`, `xapp_kpm_ue` | eventos `kpm` | KPM decodificado do nó e por UE |
| `xapp_indication` | eventos `rmr_message` | chegada das Indications |
| `xapp_decision`, `xapp_control`, `xapp_control_outcome` | eventos da decisão, do Control e do desfecho | decisão, cotas enviadas e ACK/Failure |
| `campanha_execucao` | `slice_effect.json` / `slice_effect_v6.json` | veredito de efeito por execução |
| `certificado` | certificado mais recente | estado dos gates |

As abas de terminal (NORI, E2AP pelo tshark, xApp, RIC, Kubernetes, registro de UEs) estão em [05](05_observabilidade_e_campanhas.md).

### 8.8 Pilha nativa (offline, sem E2)
```mermaid
sequenceDiagram
    autonumber
    participant C as catalog.json
    participant D as run_conflict_experiment.py
    participant H as RDLxApp (RDL-N1 real)
    participant S as ns-3.48 + 5G-LENA v5.1<br/>(rdl-nr-common.h)
    participant A as analyze_conflict_runs.py

    C->>D: propostas do cenário (S0–S7)
    loop cada janela de 200 ms
        D->>H: _process_action_group (B3) ou regra B0–B2
        H-->>D: ação decidida (despacho E2 capturado, não enviado)
    end
    D->>S: action_schedule.csv + decision_log.json
    S->>S: aplica PRB, potência e handover no tempo simulado
    S-->>A: rdl_kpi_timeseries.csv, rdl_actuation_log.csv, FlowMonitor
    A-->>A: vazão, atraso, ações inseguras, oscilações por cenário × baseline
```

O relógio do Refinement é trocado pelo relógio simulado. Em malha aberta, o cronograma é calculado antes e não há KPM nem realimentação; a pilha nativa só pode certificar o G0 (06 §2, fora do repositório). Em malha fechada, ver [08](08_malha_fechada.md).

### 8.9 Uma janela da RDL-N1 no RIC real, do KPM ao efeito

O diagrama mostra **uma janela real**: a dos 15,2 s da execução `n1sbrc_S6_B3_seed18301`, do [pré-registro 17](preregistros/17_rdl_n1_b0_b3_ric_real.md), com xApps em pods, NORI v3.00 e Near-RT RIC Release J. A ordem foi conferida com o código da `kpm-probe` (`window_tick`) e com os horários dos registros.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#fff7ed", "primaryBorderColor": "#f97316", "primaryTextColor": "#1f2937", "actorBkg": "#fff7ed", "actorBorder": "#f97316", "actorTextColor": "#1f2937", "actorLineColor": "#64748b", "signalColor": "#334155", "signalTextColor": "#1f2937", "noteBkgColor": "#fef3c7", "noteBorderColor": "#eab308", "noteTextColor": "#1f2937", "labelBoxBkgColor": "#ffffff", "labelBoxBorderColor": "#64748b", "labelTextColor": "#1f2937", "loopTextColor": "#1f2937", "sequenceNumberColor": "#ffffff"}}}%%
sequenceDiagram
    autonumber

    box rgb(250,245,255) Non-RT RIC
    participant A as SMO / rApps<br/>(políticas A1)
    end
    box rgb(255,251,245) Near-RT RIC
    participant X as xApps concorrentes<br/>(ISAC Radar, CCO,<br/>Beamformer, Energy Saver)
    participant R as xApp RDL<br/>(Resource Decision Layer)
    participant P as Plataforma<br/>(E2Term, SubMgr,<br/>A1 Mediator, SDL)
    end
    box rgb(240,253,255) RAN
    participant G as Nó E2<br/>(gNB no NORI / ns-3)
    end

    rect rgb(241,245,249)
    Note over A,G: Fase I: políticas A1, conexão E2 e assinatura do KPM (t < 0)
    A->>R: política A1 (tipos 20000 e 20001), pelo A1 Mediator
    G->>P: E2 Setup Request (SCTP 36422, funções CCC 4, KPM 200 e RC 300)
    P-->>G: E2 Setup Response
    R->>P: pedido de assinatura do KPM (REST do SubMgr)
    P->>G: RIC Subscription Request (12010, período de 200 ms)
    G-->>P: RIC Subscription Response (12011)
    end

    rect rgb(224,242,254)
    Note over A,G: Fase II: KPM em t0 e propostas concorrentes
    G->>X: RIC Indication em t0 = 15,2 s, para as xApps e a RDL (12050): vazão, atraso, PRB
    par propostas pelo RMR 30000
        X->>R: ISAC Radar: cota de PRB = 40 % nas quatro células, prioridade 85
    and
        X->>R: CCO: potência = 7 dBm na gNB 0, prioridade 75
    and
        X->>R: Beamformer: potência = 4 dBm na gNB 3, prioridade 70
    and
        X->>R: Energy Saver: potência = 7 dBm na gNB 3, prioridade 60
    end
    X->>R: aviso de fim da janela, de cada xApp
    Note over X,R: a RDL só decide com o KPM de todas as células e todos os avisos
    end

    rect rgb(220,252,231)
    Note over A,G: Fase III: validação e arbitragem
    R->>R: monta o grafo de estado da rede
    R->>R: Safety Guard: limites físicos, proposta a proposta
    R->>R: percepção: 2 conflitos diretos e 4 indiretos
    R->>R: TVS: o CCO vence na gNB 0, e na gNB 3 fica a potência em vigor
    R->>R: EEVS: cota e potência são compatíveis nas quatro células
    R->>R: refinamento: ao menos 1 s desde o último controle do alvo
    R->>R: liga a decisão ao estado e à política A1, no grafo
    end

    rect rgb(254,249,195)
    Note over A,G: Fase IV: recusas, controle e confirmação
    R-->>X: 2 recusas, ao Beamformer e ao Energy Saver (30001)
    R->>G: 5 RIC Control (12040): potência por E2SM-CCC e quatro cotas por E2SM-RC
    R->>G: fim de decisão, que libera a simulação
    G->>G: aplica a cota no escalonador MAC e a potência no rádio
    R->>P: grafos e registros da decisão no SDL
    G-->>R: 5 RIC Control Acknowledge (12041), entre 9,3 e 15,9 ms
    Note over R,G: pedido e resposta ficam no registro com o SHA-256 da mensagem
    end

    rect rgb(255,228,230)
    Note over A,G: Fase V: efeito e fechamento do laço
    G->>X: RIC Indication em t1 = 15,4 s, que abre a janela seguinte
    Note over R,G: o ACK confirma o recebimento. O efeito, que pode ser nulo, se mede do KPM em t0 ao KPM em t1
    end
```

A mesma figura, com a cor de cada participante, está em [`.png`](figures/01_arquitetura_e_modelagem/sequencia_rdl_n1_janela_real.png) e em [`.drawio`](figures/01_arquitetura_e_modelagem/sequencia_rdl_n1_janela_real.drawio), editável.

**Fase I. Preparação (1 a 6).** *Objetivo: regras definidas, nó conectado e KPM assinado.*

- **1.** Os rApps publicam as políticas A1 antes de a simulação começar. O tipo 20000 é a governança: modo e teto de prioridade por xApp e, se definidos, limite de PRB e intervalo mínimo. O tipo 20001 traz os pesos de SLA e de energia. Uma política nova pode chegar no meio da execução; nesta janela, os pesos eram 0,75 e 0,10.
- **2 e 3.** O nó E2 abre a conexão com o E2Term e declara três funções: célula (E2SM-CCC), medidas (E2SM-KPM) e controle (E2SM-RC).
- **4 a 6.** A RDL e cada xApp assinam o KPM pelo SubMgr, que faz a assinatura no nó, com período de 200 ms.

**Fase II. Percepção (7 a 12).** *Objetivo: reunir o estado da rede e todos os pedidos da janela.*

- **7.** O nó envia o KPM, codificado em ASN.1 APER, às xApps e à RDL.
- **8 a 11.** Cada xApp responde com o que quer. As quatro propostas são concorrentes, e nenhuma vai direto à RAN.
- **12.** A janela não fecha por tempo de relógio: fecha quando a RDL tem o KPM de todas as células e o aviso de fim de cada xApp.

**Fase III. Decisão (13 a 19).** *Objetivo: recusar o que é inseguro e resolver o que conflita.*

- **13 e 14.** A RDL monta o [grafo de estado](02_modelo_de_decisao_h_rdl.md#45-grafo-de-conhecimento) e confere os limites de cada proposta sozinha. Isso vem **antes** da disputa: um pedido inseguro não pode vencer nem derrubar um legítimo.
- **15.** Os conflitos são agrupados por alvo, e entram também os controles já em vigor. Os diretos: a potência da gNB 0 e a da gNB 3. Os indiretos: cota e potência afetam a vazão, em cada uma das quatro células.
- **16.** O TVS escolhe um vencedor por alvo. Na gNB 0, vence o CCO. Na gNB 3, vence o valor em vigor, pedido pelo CCO aos 11,2 s, e nada precisa ser enviado.
- **17.** O EEVS escolhe o maior conjunto compatível pela utilidade. Aqui, cota e potência podem valer juntas.
- **18.** Um alvo só aceita novo controle 1 s depois do anterior, ou 100 ms em ação crítica.
- **19.** A decisão entra no grafo de conhecimento, ligada ao conflito, ao estado e à política A1.

**Fase IV. Controle (20 a 25).** *Objetivo: aplicar a decisão e confirmar o recebimento.*

- **20.** O Beamformer e o Energy Saver recebem a recusa.
- **21 e 22.** Cinco controles saem, seguidos do fim de decisão. A potência usa o E2SM-CCC, e a cota, o E2SM-RC, os dois em ASN.1 APER.
- **23.** O nó aplica a cota no escalonador e a potência no rádio.
- **24.** Só depois do envio os grafos e os registros vão para o SDL, para não atrasar o controle.
- **25.** O nó confirma cada controle. A RDL não espera o ACK para encerrar a janela: nos 459 controles medidos, ela o tratou depois do fim de decisão e da gravação no SDL ([`medir_grafos.py`](../scripts/closed_loop/medir_grafos.py)).

**Fase V. Efeito (26).** *Objetivo: medir o que mudou e recomeçar.*

- **26.** O KPM seguinte mostra a rede depois do controle e abre outra janela. O benefício não é garantido pela decisão: ele se verifica na medida.

| Ponto | Valor | Observação |
| :-- | :-- | :-- |
| E2 | SCTP 36422, E2AP v3.01 | CCC na função 4; KPM v3.00 na 200; RC v3.01 na 300 |
| Janela | 0,2 s; 1 s no S8 | tempo simulado: a simulação espera a decisão |
| Tempo de decisão | 2,3 ms | B3, mediana das medianas de 34 execuções, só com janelas que têm proposta, sem a primeira |
| Control até o ACK | 5,3 ms | B3, mesmas execuções; nos outros braços, 3,1 a 3,2 ms |
| Sem fim de decisão | a simulação para em 30 s | a execução é inválida |

Descrição: valores do diagrama. Os tempos são medianas; os da janela do diagrama foram 7,3 ms de decisão e 9,3 a 15,9 ms de ACK. O fim de decisão (22) existe só na bancada, para sincronizar a simulação; numa RAN real, esse passo não existe.

**Versão do artigo**, da mesma janela, sem portas nem tempos:

![Sequência de uma janela da RDL-N1, versão do artigo](figures/sequencia_rdl_n1_artigo.png)

Fontes: a do artigo em [`.tex`](figures/sequencia_rdl_n1_artigo.tex); a completa em [`.tex`](figures/diagrama_sequencia_compacto_dissertacao.tex), [`.mermaid`](figures/diagrama_sequencia_compacto_dissertacao.mermaid) e [`.puml`](figures/diagrama_sequencia_compacto_dissertacao.puml).

## 9. Onde está cada coisa

| Área | Caminho |
| :-- | :-- |
| RDL-N1 (núcleo) | `src/core/` (Perception, Reasoning TVS/EEVS, Refinement), `src/rdl_xapp.py` |
| Laços da bancada | `src/closed_loop/` (`hrdl_slice_loop.py`, `catalog_loop.py`, `kpm_pairing.py`) |
| Codec E2 v3.01 da bancada | `src/e2/v3/codec.py` |
| Codec E2 local da `RDLxApp` (não normativo) | `src/e2/e2ap/`, `src/e2/kpm*`, `src/e2/rc_encoder.py` |
| Charts Helm | `deploy/helm/nori-ns3`, `deploy/helm/xapp-kpm-probe`, `deploy/helm/observability`, `deploy/ric/` |
| Cenários e catálogo | `simulations/ns3/`, `simulations/ns3/conflicts/catalog.json` |
| Execução e campanhas | `scripts/run_nori_scenario.sh`, `scripts/run_nori_campaign.sh`, `scripts/collect_nori_run.sh` |
| Certificação | `scripts/certification/` (`e2_pcap_dissect.py`, `slice_effect.py`, `certify_chain.py`) |
| Observabilidade | `scripts/observe/` |
| Política e versões | `reproducibility/provenance_policy.yaml`, `reproducibility/versions.lock` |
| Evidência | `experiments/runs/`, `experiments/xapp_logs/`, `experiments/e2_dissection/`, `reports/` |

## 10. xApp RDL completa (`RDLxApp`): projeto sem E2 real

A `RDLxApp` (`src/rdl_xapp.py`, chart `deploy/helm/iqos-xapp-rdl`) recebe propostas por RMR 30000, assina KPM pela REST do SubMgr e despacha o Control pelo `ControlDispatcher`, com timeout e rollback. O pipeline de decisão é o mesmo que a `kpm-probe` chama na bancada. O transporte e o codec dela **nunca foram exercitados contra um nó E2 e um RIC reais** ([02 §6.4](02_modelo_de_decisao_h_rdl.md#64-codecs)). Os tempos abaixo são configuração, não medições.

```mermaid
sequenceDiagram
    autonumber
    participant X as xApps (xSlice, Energy Saving, Traffic Steering)
    participant R as xApp RDL
    participant S as SubMgr
    participant T as E2Term
    participant N as Nó E2

    R->>S: POST /ric/v1/subscriptions (KPM a cada 200 ms)
    S-->>R: SubscriptionId (SUBSCRIBING)
    S->>T: RIC Subscription Request
    T->>N: RIC Subscription Request
    N-->>T: RIC Subscription Response
    S->>R: POST /ric/v1/subscriptions/response → READY
    N->>T: RIC Indication (KPM)
    T->>R: RMR 12050
    par propostas concorrentes (RMR 30000, JSON)
        X->>R: xSlice: PRB_QUOTA 75 %, prioridade 90
    and
        X->>R: Energy Saving: PRB_QUOTA 30 %, prioridade 65
    end
    Note over R: janela de 200 ms (fecha antes se prioridade ≥ 80)<br/>Safety Guard → Perception → TVS → EEVS → Refinement
    R->>T: RMR 12040 com MEID
    T->>N: RIC Control Request
    alt aceito
        N-->>T: ACK → RMR 12041: ação vira estado confirmado
    else recusado
        N-->>T: Failure → RMR 12042: FAILED, sem rollback
    else sem resposta em 5 s
        R->>T: rollback ao último valor confirmado (novo RICrequestID, noAck)
    end
```

| Mensagem | Transporte | Identificador | Origem → destino | Código |
| :-- | :-- | :-- | :-- | :-- |
| Pedido de subscrição | REST | `POST /ric/v1/subscriptions` | xApp → SubMgr | `src/infrastructure/subscription_manager.py` |
| Notificação de subscrição | REST | `POST /ric/v1/subscriptions/response` | SubMgr → xApp | `src/observability/health_server.py`, `RDLxApp._subscription_notification_handler` |
| RIC Indication | RMR | 12050 | E2Term → xApp | `RDLxApp._kpm_indication_handler` |
| Proposta de ação | RMR | 30000 | xApp → xApp RDL | `RDLxApp._action_proposal_handler` |
| RIC Control Request | RMR com MEID | 12040 | xApp RDL → E2Term | `ControlDispatcher.dispatch_control`, `rmr_transport.send_rmr_message` |
| RIC Control Acknowledge | RMR | 12041 | E2Term → xApp RDL | `ControlDispatcher.handle_ack` |
| RIC Control Failure | RMR | 12042 | E2Term → xApp RDL | `ControlDispatcher.handle_failure` |

| Parâmetro de tempo | Valor | Onde |
| :-- | :-- | :-- |
| Janela de decisão | 200 ms | `RDLxApp.WINDOW_DURATION_MS` |
| Histerese por alvo | 1000 ms | `Refinement.config["minimum_control_interval_ms"]` |
| Timeout de controle | 5 s | `ControlDispatcher(default_timeout_s=5.0)` |
| Período KPM pedido | 200 ms | backend (`default_kpm_period_ms`) |
| Retenção de transações finalizadas | 5 min | `ControlDispatcher.prune_finalized` |

O diagrama do artigo e da dissertação é o da [§8.9](#89-uma-janela-da-rdl-n1-no-ric-real-do-kpm-ao-efeito), medido no RIC real.

---

## Parte A — SMO, Non-RT RIC e rApp: ligação da RDL ao GreenRAN

Na bancada, o Non-RT RIC é o **A1-PMS do O-RAN SC** (2.8.1, com o adaptador oficial, §B.3), ligado ao A1 Mediator do Near-RT RIC. O SMO completo (§A.4) é alternativa para o testbed: não cabe nesta máquina (7,7 GB de RAM no host, 5 GB no WSL).

### A.1 Caminho de uma política A1 até a RDL

```mermaid
sequenceDiagram
    participant R as rApp<br/>RO
    participant P as A1-PMS<br/>(Non-RT RIC)
    participant M as A1 Mediator<br/>(Near-RT RIC)
    participant X as xApp RDL / RDL-N2
    R->>P: PUT /a1-policy/v2/policies (tipo 20001, instância "greenran")
    P->>M: A1-P: cria a instância no tipo 20001
    M->>X: RMR 20010 A1_POLICY_REQUEST (CREATE)
    X->>X: A1PolicyManager.put_policy → política efetiva aplicada (doc 02 §7.1)
    X->>M: RMR 20011 A1_POLICY_RESPONSE (OK / ERROR)
    M-->>P: estado da instância
    P-->>R: 200 / estado
```

O que cada política muda na decisão, com os perfis da rApp RO e um exemplo: [doc 02 §7.1](02_modelo_de_decisao_h_rdl.md#71-políticas-a1).

- **Tipos de política:** a xApp declara os tipos no descritor (`configs/xapp_descriptor.json`). `scripts/a1/register_policy_types.py` os registra no A1 Mediator (`PUT /A1-P/v2/policytypes/{id}`), com os esquemas de `src/interfaces/a1_policy_receiver.py`.
- **Recepção:** a `RDLxApp` trata o RMR 20010 e responde 20011 (`src/interfaces/a1_rmr.py`). O servidor HTTP próprio (`A1_RECEIVER_PORT`) continua só para testes locais; não é o caminho O-RAN.

| Tipo | Nome | Quem publica |
| :-: | :-- | :-- |
| 20000 | `ORAN_RDL_Governance_Policy` | operador / rApp |
| 20001 | `GreenRAN_Intent_Policy` | rApp RO |
| 20002 | `CARDL_Model_Policy` (Fase 2) | fluxo de ML no SMO (liga o MAPPO depois de validado) |

### A.2 MAPPO e o SMO (fluxo de AI/ML)

1. **Treino no SMO / Non-RT RIC:** `python -m cardl.marl.train` (Fase 2), com as medições do NORI. Gera checkpoint e manifesto com sha256.
2. **Publicação:** o checkpoint vai para a xApp como volume, com o sha256 esperado (`CARDL_CHECKPOINT`, `CARDL_CHECKPOINT_SHA256`). A xApp recusa sha256 diferente.
3. **Ativação por A1:** a política 20002 liga o MARL (`marl_enabled`) e define a confiança mínima. Sem ela, decide a RDL-N1.
4. **Monitoramento:** cada decisão registra a origem (MAPPO ou RDL-N1) e o motivo da reserva.

### A.3 Implantação na bancada (A1-PMS no k3s)

Pré-requisitos: RIC (Release J; Release I antes de 2026-11-27) no namespace `ricplt` com o A1 Mediator (docs/04 §7), cerca de 1 GB livre no WSL. Os comandos testados ficam em `scripts/smo/deploy_a1pms.sh`; o roteiro abaixo é o que o script faz.

1. Criar o namespace `nonrtric`.
2. Instalar o A1-PMS a partir do chart do O-RAN SC (`it/dep`, `nonrtric/helm/a1policymanagementservice`, na versão do lock) com a configuração do RIC:

   ```json
   {"config": {"ric": [{"name": "ric1",
                         "baseUrl": "http://service-ricplt-a1mediator-http.ricplt:10000",
                         "managedElementIds": ["gnb_268_341_00000001"]}]}}
   ```

3. Registrar os tipos 20000–20002 no A1 Mediator (`scripts/a1/register_policy_types.py`).
4. Conferir que o A1-PMS enxerga o RIC e os tipos: `GET /a1-policy/v2/rics` e `GET /a1-policy/v2/policy-types`.
5. Rodar o rApp de exemplo (`rapps/ro.py`), que publica a política 20001 conforme o período do dia (noite: mais peso de energia e sleep de vizinhas permitido).

### A.4 Alternativa: SMO completo (ONAP + O-RAN SC) no testbed UFPA

O O-RAN SC distribui o pacote `smo-install` no repositório `it/dep` ([guia da comunidade](https://lf-o-ran-sc.atlassian.net/wiki/spaces/IAT/pages/14516593)):

| Passo | Comando (em `it/dep/smo-install`) | O que faz |
| :-: | :-- | :-- |
| 0 | `scripts/layer-0/0-setup-charts-museum.sh` e `scripts/layer-0/0-setup-helm3.sh` (ou `0-setup-microk8s.sh` num nó novo) | Helm 3, ChartMuseum e, opcionalmente, um MicroK8s |
| 1 | `scripts/layer-1/1-build-all-charts.sh` | constrói os charts de ONAP, Non-RT RIC e auxiliares |
| 2 | `scripts/layer-2/2-install-oran.sh` | instala SMO (ONAP: Policy, SDNC, Kafka/Strimzi), Non-RT RIC (A1-PMS, Control Panel, rApp manager) e componentes auxiliares |
| 3 | `scripts/layer-2/2-install-simulators.sh` (opcional) | simuladores de RIC e de O-RU/O-DU para testar sem RAN |

Recomendações: reservar um servidor só para o SMO, conferindo os requisitos no `README.md` da versão; usar a mesma release no Near-RT RIC e no SMO; registrar os tipos 20000–20002; implantar o rApp-ResourceOptimizer do GreenRAN (UFRGS) no gerenciador de rApps. O *data lake* do GreenRAN (UEPA) pode receber o log causal da RDL e o KPM.

---

## Parte B — RIC real em todas as simulações e demonstrações

### B.1 Decisão do autor (2026-11-27)

Toda simulação e toda demonstração deve conversar com o Near-RT RIC real: nó E2 por SCTP, mensagens pelo RMR, xApps e RDL como pods no `ricxapp`, A1 real (rApp → A1-PMS → A1 Mediator → RMR) e cadeia E2 com PCAP. O orquestrador em processo (`scripts/closed_loop/orchestrator.py`) sai quando o E2 real com várias células estiver pronto (§B.4).

Os números das execuções feitas pelo orquestrador (`cl_*`, `aq_ex_*` e os painéis S9–S15) não são evidência da cadeia real.

> **Situação em 2026-12-15.** As etapas 6 e 7 do §B.8 não foram concluídas: o exemplo multicélula do NORI (`nori-rdl-multicell`) foi compilado, mas nunca rodou pelo RIC ([09](09_bancada_nori.md)). Por isso a campanha do pré-registro 11 (fora do repositório) ainda usa o orquestrador nos 17 cenários nativos, agora com o SDL do RIC real (namespace `cl-<run_id>` no DBaaS). Nesses cenários, o E2 continua fora do laço: as xApps e a RDL rodam no processo do orquestrador. A cadeia E2 real, com PCAP, só existe no S8, na bancada NORI. Os resultados nativos dessa campanha medem a decisão da RDL e o efeito na RAN simulada, não a cadeia E2.

### B.2 Plataforma no Release J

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

- **Implantação:** `bash scripts/deploy_ric.sh` (`RIC_RELEASE=i` volta ao I) e `bash scripts/smo/deploy_a1pms.sh`. O pós-renderizador `ric-k8s122` continua necessário.
- **RtMgr:** a imagem é a mesma do I, com o defeito de rotas tratado no §B.6.
- **Verificado em 27/11:** 7 pods do `ricplt` prontos; E2 Setup, duas subscrições KPM e RIC Control pelo E2Term 6.0.6 (`nori_S8_B0_relj_seed9301`).

### B.3 A1: adaptador oficial no lugar do `a1_osc_adapter`

- **Problema (achado 56):** o A1 Mediator descreve o tipo de política com `create_schema` (formato OSC). O cliente A1AP v2 padrão do A1-PMS procura `policySchema` e marca o RIC como `UNAVAILABLE`.
- **Solução oficial:** a classe `A1MediatorAdapterI` do próprio A1-PMS (commit `8f3c66f`, desde a 2.8.0), escolhida por RIC com `customAdapterClass` em `deploy/helm/a1pms/values.yaml`. O `a1_osc_adapter.py` saiu do chart.
- **Verificado em 27/11, no J:** `ric1` `AVAILABLE` com os tipos 20000, 20001, 20002, 21000 e 21001. Uma política 20001 publicada no A1-PMS chegou ao A1 Mediator (`ENFORCED`) e à `kpm-probe` pelo RMR 20010 (`applied: true`).

### B.4 Alternativa ao orquestrador: cenários multicelulares no NORI, um nó E2 por gNB

O `E2TermHelper::InstallE2Term(gnbNetDev)` instala um `E2Interface` em cada gNB, e cada gNB vira um nó E2 próprio. O exemplo `nori-benchmark-scenario.cc` já faz isso com vários gNBs.

**Arquitetura alvo:**

```
ns-3 + 5G-LENA + NORI (pod nori-ns3)          Near-RT RIC J (ricplt)               xApps (ricxapp)
  gNB_0 --E2Interface--SCTP-->  E2Term --RMR 12050 (Indication)-->  RDL (N1+N2), TS, AD, QP, RANSlicer,
  gNB_1 --E2Interface--SCTP-->  E2Mgr / SubMgr / RtMgr               EnergySaver, xSlice, ES Orange, derivadas
  gNB_2 --E2Interface--SCTP-->  E2Term <--RMR 12040 (Control)---  só a RDL envia Control (governança, doc 02, Parte B)
                                 A1 Mediator <--A1-- A1-PMS (nonrtric) <-- rApps
```

**O que muda no NORI** (patches no chart):

| Ação da RDL | Hoje no socket (`rdl-nr-common.h`) | No NORI | Modelo de serviço |
| :-- | :-- | :-- | :-- |
| `PRB_QUOTA` | sim | já existe (`ApplySlicingControl`) | E2SM-RC, estilo 2 (fatiamento) |
| `HANDOVER` | sim | novo tipo de controle | E2SM-RC, estilo 3 (mobilidade em modo conectado, Handover Control) |
| `TX_POWER` | sim | novo | E2SM-CCC (configuração da célula DU), caminho `ApplyCellDuControl` |
| `CELL_STATE` | sim | novo | E2SM-CCC (estado administrativo da célula) |
| `A3_OFFSET` | sim | novo | E2SM-RC, estilo 3 (parâmetros de mobilidade) |
| `SCHEDULER_WEIGHT` | sim | novo | E2SM-RC, estilo 2 |
| `BEAM_COLUMNS` | não | patch 0012, a validar | E2SM-RC, estilo 2 (extensão do projeto) |
| `BEAM_INDEX` (por UE) | não | patch 0013, a validar | E2SM-RC, estilo 2 (extensão do projeto) |

Os identificadores de estilo, ação e parâmetro de cada linha nova são conferidos contra o ASN.1 do E2SM-RC v3.01 e do E2SM-CCC antes de codificar.

**O que também muda:**

- **Cenários:** `scenario_rdl_multicell` e `rdl-nr-common.h` passam do ns-3.48 para o ns-3.42 do NORI, com a mesma topologia, o mesmo tráfego e as mesmas falhas.
- **Resultado do controle:** vira ACK ou Failure na própria E2. O KPM_t1 continua sendo a primeira Indication depois do ACK.
- **Evidência:** PCAP do E2Term dissecado pelo `e2_pcap_dissect.py`, como no S8.
- **Tempo:** o NORI roda em tempo real; a janela de decisão passa a ser o período E2 (1 s no S8).

### B.5 xApps como pods

Implantadas em 27/11 no RIC J. Os charts usam imagem Python oficial, dependências no volume e o código de um commit num ConfigMap (`git archive`), sem Docker.

| xApp ou rApp | Pod (namespace) | Chart e script |
| :-- | :-- | :-- |
| RDL (N1 e N2) | `kpm-probe` (`ricxapp`) | `xapp-kpm-probe` com `values-rdl-pods.yaml`; `RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh` |
| RANSlicer-GreenRAN, EnergySaver-GreenRAN | `xapp-ranslicer`, `xapp-energysaver` | `xapps-proponentes`; `scripts/deploy_xapps.sh` |
| `embb_throughput`, qSlice, CCO, escalonador por UE, MRO, Load Balancer, Beamformer, ISAC | `xapp-<nome>`, uma por pod | idem |
| Traffic Steering original (`ric-app-ts` `beb44e0`, C++) | `xapp-ts-original` | `xapp-ts-original`; `scripts/build_ts_pod_bundle.sh` e `scripts/deploy_ts_original.sh` |
| AD e QP do TS e destino do `HandOff` | `xapp-ts-adqp` | idem |
| xSlice, ES Orange (FlexRIC) | — | backend OSC do `libe42_shim` (docs/08 §7.1) |
| rApps RO e GO (governança) | `rapp-ro`, `rapp-go` (`nonrtric`) | `rapps`; `scripts/deploy_rapps.sh` |

ES-GR (`xapp-es-gr`), TS-GR (`xapp-ts-gr`) e `rogue_xapp` (`xapp-rogue`) estão no chart, desligadas. Até 2026-12-01, as duas primeiras se chamavam `energy-saving-derivada` e `ts-derivada`.

**Ordem de implantação** (Ubuntu do WSL, raiz do repositório):

1. `bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml` (com `RDL_LEVEL=N12` para a N2). A `kpm-probe` instala o venv e o RMR no volume que as outras xApps usam.
2. `bash scripts/deploy_xapps.sh`.
3. `bash scripts/build_ts_pod_bundle.sh` (uma vez) e `bash scripts/deploy_ts_original.sh`.
4. `bash scripts/deploy_rapps.sh`. O script registra antes os tipos A1 da RDL e do GreenRAN no A1 Mediator.

Os scripts recusam `src/` com alterações não commitadas. `HEAD_ONLY=1` implanta o HEAD mesmo assim: as alterações do checkout não entram no pod e a lista delas sai na tela.

#### B.5.1 Uma subscrição por xApp

- **Subscrição própria:** cada xApp pede as mesmas métricas da RDL numa permutação própria (`measPerm`, de 1 a 13; o TS usa a 14). Com Action Definitions diferentes, o SubMgr não funde as subscrições, e cada xApp recebe as Indications pelo próprio `ricInstanceID`.
- **Entrada e saída:** depois da Indication de UEs, a xApp propõe à RDL pelo RMR 30000. O resultado (30001) volta filtrado pelo `xapp_id`.
- **Estado:** `GET /status` em cada pod.
- **Volume:** os pods usam o volume e o venv da `kpm-probe`.

#### B.5.2 A1 do rApp até a xApp

Verificado em 27/11: o rApp publicou 20001, 21000 e 21001 no A1-PMS (HTTP 201), o A1 Mediator entregou a 20001 à RDL, a 21000 à `xapp-ranslicer` e a 21001 à `xapp-energysaver`, e cada uma respondeu 20011. O `rapp-go` leu o `/governance` da RDL e publicou a 20000, aplicada pela RDL.

**Tipos A1 apagados com o dbaas:** o A1 Mediator guarda os tipos num Redis sem persistência. Depois de um reinício, o A1-PMS recusa as políticas com `Type: 20001 not supported by RIC: ric1`. O `deploy_rapps.sh` registra os tipos de novo (`scripts/a1/register_policy_types.py`, idempotente).

#### B.5.3 Traffic Steering original em pod

- **Pacote:** `scripts/build_ts_pod_bundle.sh` junta o `ts_xapp` compilado no WSL (sha256 `bda317ab2f38…`), as 84 bibliotecas e o carregador do Ubuntu 24.04, em 39 MB, com `MANIFEST.sha256`.
- **Descritor:** o original, só com o `ts_control_ep` apontando para o `xapp-ts-adqp`. O TS nunca envia 12040; a RC xApp não é implantada.
- **Rotas que separam o 30000:** o TS roda com tabela estática (`RMR_SEED_RT`, `RMR_RTG_SVC=-1`): 30000 e 30004 vão só ao `xapp-ts-adqp`, e 20011 ao A1 Mediator. O 30000 do TS nunca chega à RDL.
- **O RtMgr descarta xApp sem porta de rotas:** se não consegue abrir a porta 4561, ele descarta o endpoint inteiro (`pkg/sbi/sbi.go`, `updateEndpoints`). O contêiner `rmr-route-sink` aceita essa conexão.
- **AD e QP emulados no pod** (`files/ts_adqp.py`): AD com limiar de 0,2 Mbit/s; QP com a vazão medida na servidora e, nas vizinhas, escalada por Shannon; o `HandOff` vira proposta `HANDOVER` pelo 30000. O NORI tem uma célula só, então o TS não pede handover até o §B.4. Os originais treinados (docs/08 §10.18) esperam o KPM multicelular.
- **O TS original não lê a política do A1 Mediator 3.2.2:** o mediador manda o `payload` como texto JSON, e o `PolicyHandler` do TS espera um objeto. O TS fica com o limiar 0 e não responde 20011 (`NOT_ENFORCED`). São dois componentes do O-RAN SC incompatíveis entre si; o TS fica sem alteração.

#### B.5.4 RDL no pod

A RDL é a `kpm-probe` no modo `xapps`: o caminho E2 verificado e a decisão pelo pipeline da `RDLxApp` (`process_actions`).

- **Decisor persistente** (`files/rdl_pod.py`): registro de xApps, recusas, grafo, histerese e políticas A1 continuam entre as decisões. `RDL_PERSISTENT=false` desliga.
- **Governança:** `GET /governance`, `GET /rejections` e `GET /rdl` na porta 8080 (doc 02, Parte B).
- **RDL-N2:** com `RDL_LEVEL=N12`, o raciocínio é o hierárquico da Fase 2 (`cardl.hierarchy.attach_hierarchical`), como no braço N12. A disputa de teto de PRB é decidida por uma regra fixa sobre a vazão de cada fatia, que usa também as vazões já medidas com outros tetos (`rdl.familiaA: regra_medida` no Helm), adotada em 2026-12-17 pelo [pré-registro 16](preregistros/16_s8_regra_com_medidas.md). `regra` volta à versão sem medidas ([pré-registro 15](preregistros/15_s8_tres_bracos.md)) e `modelo`, ao checkpoint da Fase 2.
  - O pacote vem de um commit do XApp-RDL-F2 e leva só o checkpoint selecionado, pelo limite de 1 MiB do segredo do Helm.
  - Usa a imagem `python:3.12-slim-bookworm` e um venv próprio (`venv-py312`), com PyTorch 2.15.0+cpu.
  - A falha ao montar a N2 derruba o pod: a RDL não cai em silêncio para a N1.
- **Verificado em 27/11:** evento `rdl_ready` com `level: N12`, Fase 2 no commit `4c8263cf` e checkpoint `mappo_seed101` (sha256 `77f883013af0…`).

#### B.5.5 Memória por pod

Medida com `scripts/observe/pods_memory.sh`, em 27/11, sem execução do NORI:

| Pod | Memória | Limite |
| :-- | :-- | :-- |
| `kpm-probe` (RDL-N1) | 83 MB | 1 GiB |
| cada uma das 10 proponentes `xapp-*` | 51 a 62 MB | 192 MiB |
| `xapp-ts-adqp` | 56 MB | 192 MiB |
| `xapp-ts-original` (TS e coletor de rotas) | 13 MB | 128 + 32 MiB |
| `rapp-ro` | 23 MB | 128 MiB |

As 13 xApps e o rApp somam cerca de 680 MB.

#### B.5.6 Pendências

- **AD e QP originais no pod:** esperam o KPM multicelular (§B.4).
- **Limiar do TS:** com o A1 Mediator 3.2.2, só alterando o TS ou o mediador (§B.5.3).
- **Volume da `kpm-probe`:** o PVC declara 1 GiB, menos que o venv com PyTorch; o `local-path` não impõe o tamanho.

### B.6 RtMgr com várias xApps

**Defeito:** com mais de uma xApp, o ACK de um Control pode chegar a outra xApp. Na `nori_S8_B0_relj_seed9301`, o 2º de 2 ACKs foi entregue às `nori-proponentes`.

- **Mecanismo:** o SubMgr usa o `ricInstanceID` como identificador da subscrição, e o E2Term devolve o ACK com o subid igual ao `ricInstanceID` do pedido. O RtMgr cria as rotas de ACK e FAILURE por subid para o dono de cada subscrição (`pkg/rpe/rpe.go`, linhas 255 e 256 do j-release). Um Control numerado 2 tem o ACK entregue ao dono da subscrição 2.
- **Agravante:** a mesma função cria rotas com subid -1 para todas as xApps, mesmo as que não declaram recebê-las (linhas 176 e 177).
- **Correção:** o Control usa o `ricInstanceID` da subscrição da própria xApp. O `ricRequestorID` continua 1003, porque o NORI escolhe o tipo de controle por ele.
- **Verificação** (`nori_S8_B0_relj_ack_seed9303`): Control com `ricInstanceID` 5, ACK direto à `kpm-probe` com subid 5, sem repasse, efeito `CONSISTENT`.
- **Subscrição fundida no J** (`nori_S8_B0_relj_fundida_seed9302`): as duas xApps receberam as 70 Indications. No I, só a `kpm-probe` recebia.

#### B.6.1 Rotas com subid -1, RMR e a RC xApp (27/11)

- **RtMgr:** as linhas 176 e 177 são iguais nos ramos j-release, l-release e m-release.
- **RMR:** quando duas linhas `mse` têm o mesmo tipo e o mesmo subid, a segunda substitui a primeira (`uta_add_rte`). O RtMgr percorre as xApps num mapa Go, sem ordem fixa, e a dona da rota -1 pode mudar a cada regeneração. Sem o par (subid, tipo), a RMR usa a rota -1 (`uta_get_rte` com `try_alt`).
- **RC xApp original** (`ric-app-rc`): não cria subscrição, numera o `ricInstanceID` com um contador global (2, 4, 6…) e declara `rxMessages` como uma única string com vírgulas. Os ACKs dela colidem com os números das subscrições das outras xApps.

| Solução | O que muda | Situação |
| :-- | :-- | :-- |
| 1. Número da própria subscrição | toda xApp nossa que manda Control usa o `ricInstanceID` da sua subscrição no mesmo nó | feita na `kpm-probe` e na RDL (`src/`) |
| 1. ACK alheio não consome a fila | só fecha um Control pendente o ACK com o mesmo requestor, instância e RAN Function; o resto vira evento de ACK alheio | feita na `kpm-probe` e na RDL |
| 1. Alarme na certificação | contar os ACKs entregues com outro subid, por repasse, ou de Control alheio | feito (`ack_routing` no dissecador) |
| 2. Patch no RtMgr 0.9.6 | rotas -1 de ACK e FAILURE só para quem declara recebê-las, separando a string por vírgulas (por causa da RC xApp) | compilado; implantação na seção 6.2 |
| 3. Executor único de Control | só a RDL manda Control ao E2Term; as outras xApps propõem pelo RMR 30000, e o 12040 das originais é interceptado | em vigor na bancada NORI; as originais em pods na seção 6.2 |
| Relato ao O-RAN SC | RtMgr (rotas -1 para todas as xApps) e RC xApp (contador sem subscrição) | relatório técnico e patch em inglês prontos em [`docs/osc`](osc/rtmgr-ack-default-routes-report.md); submissão no Jira e no Gerrit com o autor |

#### B.6.2 Soluções aplicadas (27/11)

**Solução 1: número da própria subscrição.**

- **`kpm-probe`:** o ACK fecha o Control pendente mais antigo do nó com o mesmo requestor, instância e RAN Function. ACK sem par vira `control_outcome_foreign`. Cada ACK registra se o subid é o da própria subscrição (`sub_id_matches_own`).
- **RDL (`src/`):** o alocador de RICrequestID usa o `E2EventInstanceId` do SubMgr. Com o SubMgr configurado, um nó sem subscrição própria não recebe Control nem rollback. Testes em `tests/unit/test_ric_instance_own_subscription.py`.
- **Alarme:** bloco `ack_routing` no `scripts/certification/e2_pcap_dissect.py`. Execuções anteriores a 27/11 contam como não verificadas.

**Solução 2: RtMgr com patch** (`deploy/ric/rtmgr-rdl/0001-rotas-ack-so-para-quem-declara.patch`, sobre o j-release `114546b`).

- **Compilação:** `deploy/ric/rtmgr-rdl/build_rtmgr_rdl.sh`, sem sudo e sem Docker, num pod temporário com a própria imagem `ric-plt-rtmgr:0.9.6` (a glibc 2.31 dela não carregaria um binário do Ubuntu 24.04). Binário com sha256 `4e1527ff602f…`.
- **Implantação:** o pós-renderizador monta o binário sobre `/rtmgr` quando `RIC_RTMGR_BINARY` está definido (padrão do `scripts/deploy_ric.sh`). `RTMGR_PATCHED=0` volta ao binário da imagem.
- **Verificação no cluster:** 13 subscrições KPM, uma rota de ACK e uma de FAILURE por subscrição, nenhuma com subid -1.

**Solução 3: executor único de Control.** Só a `kpm-probe` (com a RDL) manda 12040 ao E2Term; as demais propõem pelo 30000. O 12040 da RC xApp original seria interceptado pela RDL (`src/governance/interception.py`), mas a interceptação ainda não entende o handover E2SM-RC estilo 3, ação 1.

**Execução `nori_S8_B3_rtmgrpatch_seed9305`** (RDL-N1; a `kpm-probe` e mais 12 xApps em pods):

| Medida | Valor |
| :-- | :-- |
| Mensagens E2AP no PCAP | 1104 (13 subscrições, 1022 Indications, 27 Controls, 27 ACKs); concordância do tshark |
| Controls da `kpm-probe` | 27, todos com `ricRequestorID` 1003 e `ricInstanceID` 9 (a subscrição dela) |
| ACKs recebidos pela `kpm-probe` | 27, todos com subid RMR 9, correlacionados, sem repasse |
| ACK alheio recebido / ACK entregue a outra xApp | 0 / 0 |
| Alarme `ack_routing` | não disparou |
| Latência do ACK | mediana 22 ms, máximo 909 ms |
| Cadeia do primeiro Control | KPM_t0 da subscrição da `kpm-probe`, Control, ACK e KPM_t1 |

Evidência em `experiments/e2_dissection/` e `experiments/xapp_logs/`, com o mesmo nome. O dissecador passou a usar a subscrição cujo `ricInstanceID` é o do Control (`assign_chain_roles`).

**Nenhum Control dessa execução foi aplicado na RAN** (`NOT_TESTABLE`). O NORI agendava a aplicação no tempo de parede, e a simulação em tempo real atrasou: 40 s simulados levaram 320 s.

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

O atraso é o tempo de parede menos o simulado no fim da série. O efeito é a regra v5 (a v6 dá o mesmo).

**Correção: patch `0004-rdl-control-no-tempo-simulado` do NORI.** A thread do E2 põe o trabalho numa fila (`PostToSimulation`), e um evento da simulação a esvazia a cada 1 ms simulado (`DrainPostedEvents`). Passam pela fila as cotas de PRB, os controles RC e CCC do `0002` e o primeiro relatório de cada subscrição. O ACK das cotas continua saindo na recepção.

Uma regra de efeito para vários Controls exigiria um pré-registro novo.

#### B.6.3 Mesmo defeito no resultado das propostas (RMR 30001)

O RtMgr gera 24 linhas com a mesma chave para o 30001 (`generateXappToXappRoutes`), e a RMR guarda só a última. O resultado podia ir a todas as proponentes ou a uma que não é a autora.

**Solução (29/11):** a RDL guarda a origem RMR de cada `xapp_id` e envia o `NOT_SELECTED` direto a ela por *wormhole*, sem a tabela de rotas. Sem origem conhecida ou com falha, o envio cai na tabela. O evento `action_result` registra o caminho (`delivery`). Testes em `tests/unit/test_kpm_probe_result_direct.py`.

| Execução | Recusa para | Caminho | Quem recebeu |
| :-- | :-- | :-- | :-- |
| `nori_S8_B3_simtime12_seed9310` (antes) | `embb_throughput` | tabela de rotas | as três proponentes: `embb_throughput`, `qslice` e `ranslicer` |
| `nori_S8_B3_res30001_seed9311` (depois) | `embb_throughput` | *wormhole* para `service-ricxapp-xapp-embb-throughput-rmr.ricxapp:4560`, estado RMR 0 | só a `embb_throughput` |

Os pacotes `src` e da RDL-N2 ficam em ConfigMaps próprios, fora da release do Helm, por causa do limite de 1 MB (docs/04 §7.4).

#### B.6.4 Ordem de subida dos componentes (29/11)

Três tentativas de verificação do `0004` falharam pela ordem de subida e pela falta de memória no host:

| Execução | O que o PCAP e os logs mostram | Causa | Correção |
| :-- | :-- | :-- | :-- |
| `nori_S8_B3_simtime_seed9306` | só o E2 Setup Request, sem resposta; 40 s simulados em cerca de 28 h | host em *thrashing*; o RIC não respondeu | aliviar o host (xApps ociosas e rApps quebrados escalados para zero) |
| `nori_S8_B3_simtime_seed9307` | E2 Setup Failure; o E2Mgr recebeu HTTP 400 do RtMgr ("E2TAddress doesn't exist") | o RtMgr reiniciou depois do E2Term e perdeu o registro do E2T | reiniciar o E2Term depois do RtMgr (ele se registra de novo) |
| `nori_S8_B3_simtime_seed9308` | o E2Term recebeu o E2 Setup e o descartou com `RMR_ERR_NOENDPT` (tipo 12001) | o NORI conectou cerca de 1 min depois do reinício do E2Term, antes de a tabela do RtMgr chegar | esperar a tabela completa com a rota 12001 antes do NORI |

A sequência de implantação, as regras de reinício e a verificação automática (`scripts/bancada_ordem.sh`) estão no docs/04 §7.0.

Com a bancada em ordem, o Control foi aplicado dentro da simulação e no tamanho previsto:

| Medida | `nori_S8_B3_simtime12_seed9310` |
| :-- | :-- |
| Cadeia E2 | completa; 332 mensagens E2AP; concordância do tshark |
| Control | decisão da RDL na 12.ª Indication; cotas eMBB 90 % e URLLC 10 %; ACK em 2,9 ms, correlacionado, pela subscrição da `kpm-probe` |
| Aplicação | dentro da simulação (patch `0004`) |
| Vazão por fatia | eMBB 151,49 → 151,49 Mb/s; URLLC 151,49 → 37,46 Mb/s (−75,3 %) |
| Efeito, regra v6 | `CONSISTENT`: previsão da curva 37,46 Mb/s, erro 0,0 % |
| Efeito, regra v5 | `NOT_TESTABLE`: o teto de 10 % fica fora da faixa medida na calibração (deixa-um-fora) |

### B.7 Memória do WSL

O WSL tem 4,9 GB. Medição de 27/11 (`memory.current` do cgroup), com o NORI rodando o S8 no J:

| Pod ou grupo | Memória |
| :-- | :-- |
| NORI (`nori-ns3`, ns-3 com 1 gNB e 2 UEs) | 1153 MB |
| Neo4j (grafo de conhecimento) | 422 MB |
| A1-PMS 2.8.1 | 234 MB |
| Grafana | 137 MB |
| `kpm-probe` | 85 MB |
| `nori-proponentes` | 63 MB |
| os 7 pods do `ricplt` juntos | cerca de 95 MB |

Ficaram 2,5 GB disponíveis. Cada xApp em Python ocupa de 60 a 90 MB. Falta medir o NORI com 3 a 4 gNBs e o TS original com a QP e a AD. Se não couber: limites por pod, várias derivadas num mesmo pod ou mais memória para o WSL.

### B.8 Etapas

1. Plataforma J e A1 com o adaptador oficial (§B.2 e §B.3).
2. Teste do RtMgr no J (§B.6).
3. Medição da memória com a plataforma e os pods (§B.7).
4. rApps no Non-RT RIC publicando pelo A1-PMS (§B.5).
5. RDL com N1 e N2 e as xApps como pods (§B.5).
6. NORI com um nó E2 por gNB e os novos controles; cenários portados (§B.4).
7. Remoção do orquestrador e dos scripts e testes que dependem dele.

## Parte C — Arquitetura em escala: grafos e fluxos para 5G-Advanced e 6G

> **Estado em 2026-12-17: proposta, com parte da etapa 1 implementada** ([seção C.8.1](#c81-etapa-1-o-que-foi-feito)) e conferida no RIC real com uma célula. Só o que está marcado como "existe" funciona hoje. As medidas são de processamento, com carga sintética; não são evidência de desempenho de rede. O 6G ainda não tem arquitetura fechada no 3GPP nem na O-RAN Alliance, então o desenho se apoia em adaptadores, não em interfaces que podem mudar.

### C.1. Cenário de referência

| | Hoje (S8) | Campus | Bairro | Cidade | Metrópole |
| :-- | --: | --: | --: | --: | --: |
| Células | 1 | 7 | 57 | 300 | 1.000 |
| UEs | 3 | 700 | 5.700 | 30.000 | 100.000 |
| Propostas por célula e janela | 4 | 20 | 20 | 20 | 20 |

Há mais de 100 aplicações (xApps, rApps e agentes de IA), de vários fornecedores, e operadoras que dividem a mesma RAN. Cerca de 20 delas atuam em cada célula a cada janela. Os agentes traduzem a intenção dos usuários em objetivos.

### C.2. Onde a RDL parava de crescer

"RDL de hoje", nesta seção, é a de antes da etapa 1.

Medido com [`scripts/escala/medir_decisao.py`](../scripts/escala/medir_decisao.py) (RDL-N1, um núcleo, 100 xApps). Dados: [`medidas_20261217.json`](assets/escala/medidas_20261217.json).

| Gargalo | Medida | Correção |
| :-- | :-- | :-- |
| **Gravação no SDL dentro da decisão:** cada proposta, conflito e resolução é uma ida síncrona | 56 idas por célula com 20 propostas; 0,155 ms cada | gravar tudo numa ida, depois do controle: 300 chaves levam 1,7 ms |
| **Uma RDL para todas as células** | 55 ms com 19 células e 20 propostas por célula, e cresce em linha reta | partições por grupo de células |
| **Busca no histórico do grafo:** percorre todos os eventos da célula | 0,4 ms com 100 conflitos; 9,9 ms com 1.600 | índice por alvo, com os eventos em ordem de tempo |
| **Muitas propostas na mesma célula** | 15 ms numa célula com 100 propostas, contra 3,8 ms com 20 | cota de propostas por aplicação e pré-seleção por classe |
| **Uma subscrição de KPM por xApp** ([01 §B.5.1](01_componentes_e_fluxos.md)) | 100 xApps em 300 células seriam 30.000 subscrições | uma subscrição por célula, com distribuição interna |
| **Grafo de estado com um nó por UE** (02 §4.5.1) | 30.000 UEs dariam 273.000 arestas por janela | grupos de UEs: 10.200 arestas |

#### Crescimento projetado

![Tempo da decisão conforme o número de células](figures/03_escala/crescimento_decisao.png)

**Descrição:** tempo mediano da decisão com 20 propostas por célula. Com uma RDL só, o tempo passa da janela de 200 ms perto de 18 células. Gravando em lote, passa perto de 64. Com partições, ele fica constante e o que cresce é o número de partições.

| Cenário | RDL de hoje | Gravação em lote | Com partições de 19 células | Partições |
| :-- | --: | --: | --: | --: |
| Hoje (S8) | 4,5 ms | 1,3 ms | 1,3 ms | 1 |
| Campus | 80 ms | 22 ms | 22 ms | 1 |
| Bairro | 651 ms | 178 ms | 59 ms | 3 |
| Cidade | 3,4 s | 0,9 s | 59 ms | 16 |
| Metrópole | 11,4 s | 3,1 s | 59 ms | 53 |

A projeção vem de [`projetar.py`](../scripts/escala/projetar.py) ([resultado](assets/escala/projecao_20261217.json)). **Limites dela:**

- usa medianas; o p95 medido chegou a 2 vezes a mediana, e por isso a meta de mediana por partição é 100 ms, metade da janela;
- só até 19 células com 20 propostas foi medido; o resto é extrapolação em linha reta;
- não inclui a RDL-N2, o caminho RMR/E2 nem a conversa entre partições, que ainda não existe;
- **a linha "RDL de hoje" é otimista:** soma só o tempo de rede do Redis (0,155 ms por ida). Medida depois no Redis do cluster, com 19 células e 20 propostas, a decisão levou 492 ms, e não 217 ms ([seção C.8.1](#c81-etapa-1-o-que-foi-feito));
- as medidas foram feitas com a campanha do pré-registro 16 rodando ao lado. Devem ser refeitas com a máquina livre.

### C.3. Princípios

1. **Dividir por região da rede, não por xApp.** Duas propostas só conflitam na mesma célula ou em vizinhas. Dividir por xApp separaria justamente quem precisa ser comparado.
2. **Decidir só com a memória.** Nenhuma consulta a banco no caminho da decisão. Redis, InfluxDB e Neo4j recebem cópias depois.
3. **Um só dono por célula.** Cada célula pertence a uma partição por vez, com concessão renovada no SDL.
4. **Prazo acima de perfeição.** Sem tempo, mantém-se o valor em vigor e descartam-se as propostas de menor prioridade. O Safety Guard nunca é pulado.
5. **Quem propõe não comanda.** Agente de IA e aplicação de terceiro entram como proponentes; só a RDL envia RIC Control.
6. **Aprender longe, decidir perto.** Padrões e modelos nascem no Non-RT e descem prontos.

### C.4. Arquitetura

```mermaid
flowchart TB
    subgraph NRT["Non-RT RIC e SMO (acima de 1 s)"]
        AG["Agentes de IA e rApps"] --> INT["Tradutor de intenção<br/>objetivo em limites e metas"]
        INT --> GOV["Governança<br/>contratos, cotas, permissões"]
        NEO[("Neo4j<br/>histórico e padrões")] --> GOV
        NEO --> TR["Treino e gêmeo digital"]
        TS[("InfluxDB<br/>séries de medidas")] --> TR
    end
    subgraph NEAR["Near-RT RIC (10 ms a 1 s)"]
        COORD["Coordenador regional<br/>divisão das células e metas"]
        PORT["Portaria de propostas<br/>identidade, cota, célula"]
        subgraph P1["Partição 1"]
            R1["RDL-N1 e N2"] --- M1["grafos na memória"]
        end
        subgraph P2["Partição 2"]
            R2["RDL-N1 e N2"] --- M2["grafos na memória"]
        end
        SDL[("Redis (SDL)<br/>cópia e concessões")]
        XA["100 ou mais xApps"] --> PORT
        PORT --> R1
        PORT --> R2
        R1 <-->|"fronteira"| R2
        COORD --> R1
        COORD --> R2
        R1 -.-> SDL
        R2 -.-> SDL
    end
    subgraph RAN["RAN de vários fornecedores"]
        AD["Adaptadores por fornecedor"] --> CEL["Células 5G-A e 6G<br/>limites locais na DU"]
    end
    GOV -->|"A1"| COORD
    TR -->|"modelos e padrões"| COORD
    R1 --> AD
    R2 --> AD
    CEL -->|"KPM, uma vez por célula"| R1
    CEL -->|"KPM, uma vez por célula"| R2
    SDL -.->|"eventos"| NEO
    SDL -.->|"medidas"| TS
```

**Descrição:** linha cheia é caminho de decisão ou de política; tracejada é cópia, que pode atrasar sem afetar a decisão.

| Peça | Papel | Hoje |
| :-- | :-- | :-- |
| Partição da RDL | decide um grupo de 7 a 19 células vizinhas | existe uma só, para todas |
| Portaria de propostas | confere identidade, permissão e cota e entrega à partição dona da célula | registro de xApps e teto de prioridade existem; cota e roteamento, não |
| Coordenador regional | reparte as células, move as cheias e fixa metas por região; não entra em cada decisão | não existe |
| Adaptador por fornecedor | traduz parâmetros comuns para cada RAN e informa o que ela aceita | existe para NORI, srsRAN e OAI; os dois últimos não foram testados em RAN real |
| Limites locais na DU | piso da fatia crítica e reação abaixo de 10 ms | descrito em 02, Parte A; não implementado |
| Tradutor de intenção | transforma o pedido do agente em política A1 verificável | não existe; a política A1 existe |

### C.5. Os grafos em três camadas

| Camada | Onde | Conteúdo | Tamanho |
| :-- | :-- | :-- | :-- |
| **Quente** | memória da partição | estado da janela, últimos conflitos por alvo, padrões recebidos | limitado pelo número de células, não de UEs |
| **Morna** | Redis, por partição | cópia para retomar depois de queda, concessões, estado das janelas com decisão | horas, com prazo de validade |
| **Fria** | Neo4j e InfluxDB, no Non-RT | histórico, padrões entre aplicações e séries | meses, resumido com o tempo |

**Grafo de estado.**

- **UEs em grupos:** cada célula guarda grupos por fatia e faixa de cobertura (cerca de 12). Só ganha nó próprio o UE citado por uma proposta, como um handover, enquanto ela é decidida.
- **Vizinhança:** cada partição guarda as próprias células e uma sombra das vizinhas de fronteira, só para leitura.
- **Novos nós do 6G**, quando houver interface: feixe, superfície refletora, sensoriamento, satélite e nó de computação. Entram como tipo de recurso com `AFFECTS` para os KPIs, sem mudar o motor.

**Grafo de conhecimento.**

- **Padrões no lugar de eventos:** no Non-RT, milhares de conflitos viram uma aresta entre duas aplicações, com contagem, taxa de vitória e efeito medido no KPI, por contexto.
- **O que desce:** só os padrões das aplicações ativas na partição. A consulta passa a ser direta, sem percorrer histórico.
- **Contrato da aplicação:** fornecedor, versão, parâmetros que pode propor, células, KPIs que diz afetar e cota. O efeito medido corrige o declarado.
- **Várias operadoras:** cada nó leva a operadora dona. Uma não lê o grafo da outra; o padrão compartilhado é só o agregado.

### C.6. Fluxos

#### C.6.1 Decisão dentro da partição

```mermaid
sequenceDiagram
    participant C as Células
    participant X as xApps
    participant P as Portaria
    participant R as Partição dona
    participant V as Partição vizinha
    participant S as Redis
    C->>R: KPM da janela
    X->>P: propostas
    P->>R: só as autorizadas e dentro da cota
    R->>R: Safety Guard, conflitos, N1 ou N2 (memória)
    opt ação afeta célula de outra partição
        R->>V: pedido de reserva
        V-->>R: aceita ou recusa, com prazo
        Note over R,V: sem resposta no prazo, mantém o valor em vigor
    end
    R->>C: RIC Control
    C-->>R: ACK ou falha
    R-)S: registros e grafos, em até três gravações
```

**Regra da fronteira:** handover para outra partição, célula que dorme e potência reduzida exigem reserva da dona da célula afetada. A dona usa as regras entre células que já existem (`src/core/inter_cell.py`). O resto é decidido sem falar com ninguém. Com partições de células contíguas, a fronteira encolhe em relação ao total conforme a partição cresce.

#### C.6.2 Intenção do usuário

1. O usuário pede: "a videochamada da ambulância não pode falhar no trajeto".
2. O agente propõe um objetivo com área, prazo e prioridade. Ele não propõe potência nem PRB.
3. O tradutor o converte em metas e limites. A governança confere permissão, custo e conflito com outras intenções.
4. O resultado desce como política A1 às partições do trajeto, com validade.
5. As xApps propõem, a RDL decide e o efeito medido volta ao agente.

#### C.6.3 Aprendizado

1. As partições copiam eventos e medidas ao Non-RT.
2. Os padrões do grafo são refeitos, e os modelos são treinados com os registros completos das execuções.
3. O candidato roda em sombra: decide, mas não comanda, e é comparado com a regra em uso.
4. Só sobe com critério fixado antes. No [pré-registro 15](preregistros/15_s8_tres_bracos.md), a regra fixa venceu o modelo; modelo novo não entra só por ser modelo.

#### C.6.4 Sobrecarga e queda

| Situação | Reação |
| :-- | :-- |
| Prazo da janela perto do fim | a N2 cede à N1 (existe); depois, só propostas críticas; por fim, mantém-se o valor em vigor |
| Aplicação manda propostas demais | a portaria corta pela cota e avisa a governança |
| Partição cai | a reserva assume a concessão e remonta o grafo pelo Redis (a remontagem existe) |
| Partição cheia | o coordenador move células entre janelas, nunca no meio de uma |
| Non-RT fora do ar | as partições seguem com a última política válida |

### C.7. Metas a validar

| Meta | Valor proposto |
| :-- | :-- |
| p99 da decisão por partição | abaixo de 200 ms, com mediana até 100 ms |
| Ganho ao dobrar partições | pelo menos 1,8 vez |
| Decisões iguais às da RDL única, sem ação de fronteira | 100% |
| Comandos conflitantes entre partições | zero |
| Retomada depois de queda | até 2 janelas |

São alvos de projeto, sem medida ainda. Devem ir a um pré-registro antes da campanha.

### C.8. Etapas

| Etapa | O que entra | Até onde leva, pela projeção |
| :-- | :-- | :-- |
| **1. Arrumar a RDL única** | gravação em lote depois do controle e índice no histórico (**feitos**); UEs em grupos e limpeza das chaves antigas no Redis (faltam) | cerca de 32 células com 20 propostas (hoje, 8), com folga de metade da janela |
| **2. Partições** | divisão das células, dono único, reserva de fronteira, teste de igualdade com a RDL única | centenas de células |
| **3. Muitas aplicações** | contrato, cota, portaria e um KPM por célula | mais de 100 aplicações |
| **4. Conhecimento** | padrões no Neo4j, descida às partições, modelos em sombra | decisão melhor, sem custo na janela |
| **5. Intenção e várias redes** | tradutor, isolamento por operadora, adaptadores novos | agentes de IA e 6G |

#### C.8.1 Etapa 1: o que foi feito

| Mudança | Antes | Depois |
| :-- | :-- | :-- |
| Registros da decisão no SDL (propostas, conflitos, resoluções, recusas) | uma ida por registro, no meio da decisão | todos numa ida. No modo window do RIC, só depois do fim de decisão; nos outros modos, no fim da decisão |
| Conflitos de um alvo | percorria todas as ações da célula | índice por célula e parâmetro |
| Conflitos recentes, que decidem o roteamento para a RDL-N2 | percorria todo o histórico do alvo, em cada conflito | lista em ordem de tempo: lê só os recentes |
| Aresta repetida no grafo | regravada em cada conflito da mesma proposta | ignorada se não mudou |

**O que não mudou:**

- **As decisões.** As mesmas propostas, de 40 execuções gravadas e de 2 cargas sintéticas, passaram pelo código antigo e pelo novo, com RDL-N1 e com N1+N2. Nas 1.022 janelas, seleção, vencedores, nível, motivo do roteamento e recusas foram iguais.
- **A regra de falha.** Sem o SDL, os registros da decisão falham e a execução não vale. Antes a falha vinha antes do controle; agora vem depois dele.
- **O registro do pedido de controle**, que segue gravado antes do envio, para auditoria.

**Medida no Redis do cluster** (mediana de 3 rodadas alternadas, carga sintética, só RDL-N1; dados em [`etapa1_20261217.json`](assets/escala/etapa1_20261217.json)):

| Células | Propostas por célula | Decisão antes | Decisão depois | Gravação, já depois da decisão | Idas na decisão |
| --: | --: | --: | --: | --: | :-: |
| 1 | 4 | 8,7 ms | 1,8 ms | 0,5 ms | 19,5 → 0 |
| 7 | 4 | 62 ms | 11 ms | 1,4 ms | 136 → 0 |
| 19 | 4 | 164 ms | 28 ms | 2,5 ms | 364,5 → 0 |
| 1 | 20 | 25 ms | 4,6 ms | 0,8 ms | 56 → 0 |
| 7 | 20 | 159 ms | 36 ms | 3,1 ms | 391 → 0 |
| 19 | 20 | 492 ms | 85 ms | 7,3 ms | 1.069 → 0 |

Com 1.600 conflitos no mesmo alvo, a busca dos recentes passou de 12,8 ms para 0,004 ms, e o contexto da RDL-N2, de 32 ms para 1,8 ms.

**Para comparar campanhas:** o tempo de decisão (`decision_wall_ms`) e as consultas ao grafo (`kg_queries`) ficam menores do que nas campanhas anteriores. Não se deve comparar esses dois números entre versões.

**No RIC real (2026-12-17):** duas execuções com uma célula, só para conferir o funcionamento: S8D (semente 18190) e S8 (18191), braço `N12R`, commits `73c09501` (F1) e `1f9d49f` (F2). Dados em [`etapa1_ric_real_20261217.json`](assets/escala/etapa1_ric_real_20261217.json).

- As duas são válidas: 39 de 39 janelas decididas e nenhum erro de gravação.
- O Redis ficou com as 12 propostas de cada uma, as decisões, os conflitos e as recusas.
- Nas janelas com conflito, a decisão levou 1,0 ms na S8D e 3,6 ms no S8 (medianas). No código anterior, com as sementes 18101 a 18105, foram 2,8 e 5,4 ms. São poucas janelas (5 e 2, contra 40 e 16): indicam a direção, não o tamanho do ganho.
- A primeira janela depois de implantar ainda demora (5,8 s), porque a RDL-N2 carrega o modelo. Já era assim.

**Em uso no cluster local desde 2026-12-17,** junto com o grafo de estado e a regra com medidas ([pré-registro 16](preregistros/16_s8_regra_com_medidas.md)). Na execução de conferência (S8D, semente 18200), os estados das 14 janelas com decisão estavam iguais na RDL, no Redis e no Neo4j.

O ganho com 7 e 19 células só foi medido com carga sintética; a bancada roda uma célula.

**Falta:** refazer as medidas e a projeção com a máquina livre e na tomada, agrupar os UEs e limpar as chaves antigas. O cliente do SDL (`ricsdl`) não tem prazo de validade; a limpeza terá de ser da própria RDL.

A ordem importa: a etapa 1 é pequena, não muda decisão e multiplica a capacidade por 4. Sem ela, cada partição já nasceria lenta.

**Riscos em aberto:** o E2Term, o RtMgr e o SubMgr do O-RAN SC não foram testados com centenas de células e podem limitar antes da RDL; uma reserva de fronteira recusada pode piorar a decisão em relação à RDL única; e a bancada atual não comporta o cenário de cidade, que exige servidor e carga emulada.
