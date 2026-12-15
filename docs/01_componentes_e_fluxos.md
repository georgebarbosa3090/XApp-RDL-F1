# 01 — Componentes e fluxos

Este documento reúne: [Parte A — SMO, Non-RT RIC e rApp: ligação da RDL ao GreenRAN](#parte-a--smo-non-rt-ric-e-rapp-ligação-da-rdl-ao-greenran); [Parte B — RIC real em todas as simulações e demonstrações](#parte-b--ric-real-em-todas-as-simulações-e-demonstrações).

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

> **O que mudou desde a primeira versão deste mapa** (detalhes nos documentos citados):
>
> - **Near-RT RIC no Release J** desde 2026-11-27 (antes, Release I); A1 real pelo A1-PMS do Non-RT RIC ([01, Parte B](01_componentes_e_fluxos.md#parte-b--ric-real-em-todas-as-simulações-e-demonstrações)).
> - **xApps como pods** na bancada: no modo `xapps` da `kpm-probe`, as xApps rodam no namespace `ricxapp`, cada uma com a sua subscrição, e a RDL decide pelo pipeline completo da `RDLxApp` ([01 §B.5](01_componentes_e_fluxos.md)).
> - **NORI com os patches 0001–0005** do lock; o 0004 aplica o Control no tempo simulado, e não mais no relógio de parede (achado 73; [09, Parte A](09_bancada_nori.md#parte-a--relatório-técnico-dos-patches-do-nori-ns-342--5g-lena--e2sim)).
> - **SDL real obrigatório:** a RDL guarda o estado no DBaaS do RIC, inclusive nos testes ([04](04_instalacao_e_operacao.md)).
> - **Malha fechada na pilha nativa:** além do cronograma fixo, a pilha nativa roda com as xApps em execução lendo o KPM do ns-3 (orquestrador), com os braços B0, B3, N12 e N12G ([08](08_malha_fechada.md)).
> - **Kubernetes:** a bancada roda em k3s ou em Kubernetes com kubeadm ([04, Parte C](04_instalacao_e_operacao.md#parte-c--bancada-em-k3s-ou-em-kubernetes-kubeadm-duas-modalidades-de-cluster)).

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

Duas consequências práticas:

- O que o PCAP mostra é tráfego E2 de verdade entre processos de verdade. Só a RAN atrás do nó E2 é modelo.
- Até o patch 0004, o NORI aplicava o Control a partir da thread do E2 no relógio de parede, enquanto o simulador corria em tempo real; o efeito começava quando o tempo simulado alcançava o relógio de parede do instante do Control. Com o 0004, o trabalho da thread do E2 é executado no tempo simulado (achado 73). A janela de medição é ancorada nesse instante (desenho v5, [06 §5.4](06_metodologia_e_resultados.md#54-fase-4-decisão-do-rdl-n1-sobre-o-kpm_t0-e-efeito-na-ran-desenhos-v1v5-2026-11-08)).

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

O sensor KPM do NORI tem limites conhecidos, listados em [06 §5.4](06_metodologia_e_resultados.md#54-fase-4-decisão-do-rdl-n1-sobre-o-kpm_t0-e-efeito-na-ran-desenhos-v1v5-2026-11-08):

- `RRU.PrbUsedDl` passa dos PRBs disponíveis;
- `DRB.UEThpDl` sai sempre 0.

Por isso o efeito do Control é medido no FlowMonitor (`slice_series.csv`), não no KPM.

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

O RtMgr da Release I tem o A1 Mediator fixo entre os componentes de plataforma. Sem o A1 Mediator implantado, cada distribuição de rotas espera um timeout. A criação da rota de subscrição estoura então o prazo do SubMgr ([04 §7.2](04_instalacao_e_operacao.md#72-near-rt-ric-o-ran-sc-release-j)).

Os registros 1, 2 e 3 precisam acontecer antes do 5. Depois de reinícios do WSL, o E2Mgr e o E2Term podem ficar prontos antes do RtMgr. Nesse caso o RtMgr não recebe o registro do E2Term, a rota 1101 não existe e o E2 Setup do NORI fica sem resposta. A correção é reiniciar em ordem: RtMgr (esperar ficar pronto), depois E2Mgr, depois E2Term ([04 §9](04_instalacao_e_operacao.md#9-solução-de-problemas), achado 51 de [07](07_certificacao_e_achados.md#4-registro-de-achados-e-correções-novembro-de-2026)).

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
| 30000 | `RDL_ACTION_PROPOSAL` (do projeto) | xApps → xApp RDL completa | proposta em JSON; só na `RDLxApp`, não na bancada ([seção 10](#10-xapp-rdl-completa-rdlxapp-projeto-sem-e2-real)) |

### 5.4 Identificadores E2

| Identificador | Valor na bancada | Origem |
| :-- | :-- | :-- |
| MEID do nó | `gnb_268_341_00000001` | nome que o E2Mgr dá ao nó a partir do Global gNB ID (PLMN e gNB ID) do E2 Setup |
| RAN function KPM | 200 | anunciada no E2 Setup; usada na subscrição |
| RAN function RC | 300 | anunciada no E2 Setup; usada no Control |
| RAN function CCC | 4 | anunciada no E2 Setup; fora da cadeia. O item dela traz o OID do KPM, e o dissecador a classifica como KPM |
| RICrequestID da subscrição | requestor 123 (SubMgr), instância = subscription id | atribuído pelo SubMgr |
| RICrequestID do Control | requestor 1003 (xApp), instância 1, 2, … | atribuído pela xApp; no B0 cada Control tem instância própria |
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
- Ao vivo, o `e2ap_live.sh` canaliza o `tcpdump` do pod direto para o tshark local ([05 §2.2](05_observabilidade_e_campanhas.md#22-protocolo-e2ap-tcpdump-do-pod-direto-para-o-tshark-local)). Isso serve só para acompanhar: a evidência é o PCAP gravado.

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

A regra v7 mostrou que a cota age sobre PRBs absolutos da portadora ([06 §5.7](06_metodologia_e_resultados.md#57-avaliação-do-desenho-v7-banda-de-50-mhz-sementes-40014005-2026-11-09)).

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

A pilha nativa roda em malha aberta: o cronograma é calculado antes e não há KPM nem realimentação. O relógio do Refinement é trocado pelo relógio simulado. Ela só pode certificar o G0. Detalhes em [06 §2](06_metodologia_e_resultados.md#2-desenho).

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

A `RDLxApp` (`src/rdl_xapp.py`, chart `deploy/helm/iqos-xapp-rdl`) é a xApp completa do projeto:

- recebe propostas de outras xApps por RMR 30000;
- assina KPM pela REST do SubMgr;
- despacha o Control pelo `ControlDispatcher`, com timeout e rollback.

O pipeline de decisão dela é o mesmo que a `kpm-probe` chama na bancada. O transporte e o codec dela, porém, **nunca foram exercitados contra um nó E2 e um RIC reais**. Os codecs são locais e não normativos ([02 §6.4](02_modelo_de_decisao_h_rdl.md#64-codecs)). Na bancada, quem fala E2 é a `kpm-probe`, com o codec v3.01. Os tempos abaixo são parâmetros de configuração, não medições.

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

Versões das figuras para a dissertação: [`figures/diagrama_sequencia_compacto_dissertacao.mermaid`](figures/diagrama_sequencia_compacto_dissertacao.mermaid), [`.puml`](figures/diagrama_sequencia_compacto_dissertacao.puml) e [`.tex`](figures/diagrama_sequencia_compacto_dissertacao.tex).

---

## Parte A — SMO, Non-RT RIC e rApp: ligação da RDL ao GreenRAN

Escolha de 2026-11-10: na bancada, o Non-RT RIC é o **A1 Policy Management Service (A1-PMS) do O-RAN SC** no k3s, ligado ao A1 Mediator do Near-RT RIC. Desde 2026-11-27, Release J com A1-PMS 2.8.1 e o adaptador oficial `A1MediatorAdapterI` ([17 §2 e §A.3](01_componentes_e_fluxos.md)); antes, Release I. O SMO completo (ONAP + O-RAN SC) fica documentado na seção 4 como alternativa para o testbed UFPA: não cabe nesta máquina (7,7 GB de RAM no host, 5 GB no WSL).

### A.1 Caminho de uma política A1 até a RDL

```mermaid
sequenceDiagram
    participant R as rApp<br/>Resource_Optimizer_GR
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

- **Tipos de política:** a xApp declara os tipos no descritor (`configs/xapp_descriptor.json`). `scripts/a1/register_policy_types.py` os registra no A1 Mediator (`PUT /A1-P/v2/policytypes/{id}`), com os esquemas de `src/interfaces/a1_policy_receiver.py`.
- **Recepção:** a `RDLxApp` trata o RMR 20010 e responde 20011 (`src/interfaces/a1_rmr.py`). O servidor HTTP próprio (`A1_RECEIVER_PORT`) continua só para testes locais; não é o caminho O-RAN.

| Tipo | Nome | Quem publica |
| :-: | :-- | :-- |
| 20000 | `ORAN_RDL_Governance_Policy` | operador / rApp |
| 20001 | `GreenRAN_Intent_Policy` | rApp Resource_Optimizer_GR |
| 20002 | `CARDL_Model_Policy` (Fase 2) | fluxo de ML no SMO (liga o MAPPO depois de validado) |

### A.2 MAPPO e o SMO (fluxo de AI/ML)

Segue a divisão do O-RAN WG2 entre treino e inferência:

1. **Treino no SMO / Non-RT RIC:** `python -m cardl.marl.train` (repositório da Fase 2), no ambiente calibrado com as medições do NORI. Gera checkpoint e manifesto com sha256.
2. **Publicação do modelo:** o checkpoint vai para a xApp como volume (ConfigMap ou PVC no Helm) com o sha256 esperado (`CARDL_CHECKPOINT`, `CARDL_CHECKPOINT_SHA256`). A xApp recusa um checkpoint com sha256 diferente.
3. **Ativação por A1:** a política 20002 liga o MARL (`marl_enabled`) e define a confiança mínima. Sem ela, ou com o MARL desligado, decide a RDL-N1.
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
5. Rodar o rApp de exemplo (`rapps/resource_optimizer_gr.py`), que publica a política 20001 conforme o período do dia (noite: mais peso de energia e sleep de vizinhas permitido).

### A.4 Alternativa: SMO completo (ONAP + O-RAN SC) no testbed UFPA

Para o testbed, onde o GreenRAN prevê SMO, Non-RT RIC, rApps e *data lake*. O O-RAN SC distribui o pacote `smo-install` no repositório `it/dep` ([guia da comunidade](https://lf-o-ran-sc.atlassian.net/wiki/spaces/IAT/pages/14516593)), organizado em camadas:

| Passo | Comando (em `it/dep/smo-install`) | O que faz |
| :-: | :-- | :-- |
| 0 | `scripts/layer-0/0-setup-charts-museum.sh` e `scripts/layer-0/0-setup-helm3.sh` (ou `0-setup-microk8s.sh` num nó novo) | Helm 3, ChartMuseum e, opcionalmente, um MicroK8s |
| 1 | `scripts/layer-1/1-build-all-charts.sh` | constrói os charts de ONAP, Non-RT RIC e auxiliares |
| 2 | `scripts/layer-2/2-install-oran.sh` | instala SMO (ONAP: Policy, SDNC, Kafka/Strimzi), Non-RT RIC (A1-PMS, Control Panel, rApp manager) e componentes auxiliares |
| 3 | `scripts/layer-2/2-install-simulators.sh` (opcional) | simuladores de RIC e de O-RU/O-DU para testar sem RAN |

Recomendações para o testbed:

1. Conferir os requisitos de CPU, memória e disco no `README.md` do `smo-install` da versão escolhida e reservar um servidor só para o SMO. A instalação do ONAP é longa e costuma parar no meio; usar *overrides* mínimos e instalar por partes.
2. Usar a mesma release do O-RAN SC para Near-RT RIC e SMO; a bancada usa a Release J (Release I até 2026-11-27).
3. Apontar o A1-PMS do SMO para o A1 Mediator do Near-RT RIC do testbed, como na seção 3, e registrar os tipos 20000–20002.
4. Implantar o rApp-ResourceOptimizer do GreenRAN (UFRGS) no gerenciador de rApps do SMO. O rApp de exemplo deste repositório serve de teste de integração.
5. O *data lake* do GreenRAN (UEPA) pode receber as decisões da RDL (log causal) e o KPM para o retreino do MAPPO.

---

## Parte B — RIC real em todas as simulações e demonstrações

### B.1 Decisão do autor (2026-11-27)

Toda simulação e toda demonstração precisa conversar o tempo todo com o Near-RT RIC real do O-RAN SC. Isso vale para todos os elos:

- o nó E2 fala com o E2Term por SCTP;
- as mensagens passam pelo RMR;
- as xApps rodam como pods no namespace `ricxapp`, sejam originais (`third_party`) ou derivadas (autoria própria), e a RDL também é uma xApp;
- a A1 é real: rApp → A1-PMS do Non-RT RIC → A1 Mediator → RMR;
- a cadeia E2 é real e tem PCAP, para validação.

O orquestrador em processo (`scripts/closed_loop/orchestrator.py`) não deve mais ser usado. Ele liga o ns-3 a um processo Python por socket Unix e roda xApps e A1 dentro do mesmo processo. Será removido junto com os scripts e os testes que dependem dele, assim que o E2 real com várias células estiver pronto (§B.4).

Os números das execuções feitas pelo orquestrador (`cl_*`, `aq_ex_*` e os painéis S9–S15) não são evidência da cadeia real. A `aq_ex` foi cancelada na 34ª de 35 execuções.

> **Situação em 2026-12-15.** As etapas 6 e 7 do §B.8 não foram concluídas: o exemplo multicélula do NORI (`nori-rdl-multicell`) foi compilado, mas nunca rodou pelo RIC ([09](09_bancada_nori.md)). Por isso a campanha do [pré-registro 11](preregistros/11_campanha_malha_fechada_s0_s15.md) ainda usa o orquestrador nos 17 cenários nativos, agora com o SDL do RIC real (namespace `cl-<run_id>` no DBaaS). Nesses cenários, o E2 continua fora do laço: as xApps e a RDL rodam no processo do orquestrador. A cadeia E2 real, com PCAP, só existe no S8, na bancada NORI. Os resultados nativos dessa campanha medem a decisão da RDL e o efeito na RAN simulada, não a cadeia E2.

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

Descrição: cada linha é um componente da plataforma, com a versão antes e depois da troca e o arquivo oficial de onde a versão do J foi lida.

- **Implantação:** `bash scripts/deploy_ric.sh` (Release J por padrão; `RIC_RELEASE=i` volta ao I) e `bash scripts/smo/deploy_a1pms.sh`.
- **Charts:** os charts do ric-dep no commit do J diferem dos do I só no Ingress do E2Mgr e no modo de arquivo de um script de limpeza do E2Term. O pós-renderizador `ric-k8s122` continua necessário.
- **RtMgr:** o J usa a mesma imagem do I (0.9.6). O defeito de rotas duplicadas com várias xApps (docs/08 §10.6) continua e é tratado no §B.6.
- **Verificado em 27/11:**
  - os 7 pods do `ricplt` estão prontos com as imagens da tabela;
  - o NORI fez E2 Setup e as duas subscrições KPM pelo E2Term 6.0.6 e recebeu RIC Control (execução `nori_S8_B0_relj_seed9301`).
  - O plugin `ric-k8s122` do Helm apontava para um caminho antigo do repositório e foi reinstalado do caminho atual.

### B.3 A1: adaptador oficial no lugar do `a1_osc_adapter`

- **O problema (achado 56):** o A1 Mediator do O-RAN SC (3.2.2 no I e no J; 3.2.3 no master) expõe os caminhos do A1AP v2 (`/A1-P/v2/...`). Só que ele descreve o tipo de política no formato OSC, com `create_schema` (`pkg/models/policy_type_schema.go`). O cliente A1AP v2 padrão do A1-PMS procura `policySchema` e marca o RIC como `UNAVAILABLE`.
- **A solução oficial:** o próprio A1-PMS traz a classe `A1MediatorAdapterI`, criada para isso (commit `8f3c66f`, "A1-PMS Add A1-Mediator Custom Adapter (Release I)", presente desde a 2.8.0). Ela usa os caminhos do A1AP v2 e lê `create_schema`, e é escolhida por RIC com `customAdapterClass`.
- **O que mudou no projeto:** `deploy/helm/a1pms/values.yaml` aponta o RIC direto para o A1 Mediator, com `customAdapterClass: org.onap.ccsdk.oran.a1policymanagementservice.clients.A1MediatorAdapterI$Factory`. O `a1_osc_adapter.py` e o template dele saíram do chart.
- **Verificado em 27/11, no J:**
  - o A1-PMS 2.8.1 vê o `ric1` como `AVAILABLE`, com os tipos 20000, 20001, 20002, 21000 e 21001;
  - uma política 20001 publicada no A1-PMS chegou ao A1 Mediator (`enforceStatus: ENFORCED`);
  - a `kpm-probe` recebeu a política pelo RMR 20010 e a aplicou (evento `a1_policy`, `applied: true`);
  - o pod do adaptador antigo não existe mais.

### B.4 Alternativa ao orquestrador: cenários multicelulares no NORI, um nó E2 por gNB

O NORI (`contrib/nori`, no chart `nori-ns3`) é o módulo E2 do ns-3 para o 5G-LENA usado na bancada. O `E2TermHelper::InstallE2Term(gnbNetDev)` instala um `E2Interface` em cada gNB do contêiner. Cada gNB vira um nó E2 próprio, com E2 Setup, subscrição KPM e RIC Control pelo E2Term. O exemplo `nori-benchmark-scenario.cc` já faz isso com vários gNBs.

**Arquitetura alvo:**

```
ns-3 + 5G-LENA + NORI (pod nori-ns3)          Near-RT RIC J (ricplt)               xApps (ricxapp)
  gNB_0 --E2Interface--SCTP-->  E2Term --RMR 12050 (Indication)-->  RDL (N1+N2), TS, AD, QP, RANSlicer,
  gNB_1 --E2Interface--SCTP-->  E2Mgr / SubMgr / RtMgr               EnergySaver, xSlice, ES Orange, derivadas
  gNB_2 --E2Interface--SCTP-->  E2Term <--RMR 12040 (Control)---  só a RDL envia Control (governança, doc 02, Parte B)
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
- Desde a correção de 21/11 (docs/08 §10.16), a RANSlicer-GreenRAN trata isso como medida ausente e não propõe.
- No S8 com o código atual, só a `embb_throughput` propõe (80 %), e não há conflito para a RDL arbitrar. É o que mostram `nori_S8_B0_relj_ack_seed9303` e `nori_S8_B3_demo_seed9304`, as duas com um único Control.
- O patch do NORI precisa preencher a vazão por UE no relatório E2 (`E2-report`). Sem isso, as xApps de fatiamento não têm entrada real.

**O que também precisa mudar:**

- **Os cenários.** `scenario_rdl_multicell` e `rdl-nr-common.h` passam do ns-3.48 para o ns-3.42 com o 5G-LENA fixados pelo NORI, como exemplos do NORI. A topologia, o tráfego e as falhas de cada cenário (G1, G2, S0–S15) ficam iguais. O que muda é o canal de controle: sai o socket, entra o E2.
- **O resultado de cada controle.** Vira RIC Control Acknowledge ou Failure na própria E2, no lugar do `control_outcomes` na Indication seguinte. O KPM_t1 continua sendo a primeira Indication depois do ACK.
- **A evidência.** É o PCAP do E2Term dissecado pelo `e2_pcap_dissect.py`, como no S8. O `e2_chain.jsonl` do codec local deixa de ser usado.
- **O tempo.** O NORI roda em tempo real (o e2sim é síncrono com a parede). A janela de decisão passa a ser o período E2 (1 s no S8). Nas execuções curtas do catálogo, isso fixa a duração em tempo de parede.

### B.5 xApps como pods

Etapas 4 e 5 (§B.8), implantadas em 27/11 no RIC J. Todos os charts seguem o padrão da `kpm-probe`: imagem Python oficial, dependências instaladas no volume e código de um commit num ConfigMap (`git archive`). Nenhum usa Docker.

| xApp ou rApp | Pod (namespace) | Chart e script | Situação em 27/11 |
| :-- | :-- | :-- | :-- |
| RDL (N1 e N2) | `kpm-probe` (`ricxapp`) | `xapp-kpm-probe` com `values-rdl-pods.yaml`; `RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh` | no ar com N1 e N2 desde 17:16 UTC (§B.5.4); execução S8 pendente (§B.5.6) |
| RANSlicer-GreenRAN, EnergySaver-GreenRAN | `xapp-ranslicer`, `xapp-energysaver` | `xapps-proponentes`; `scripts/deploy_xapps.sh` | no ar, A1 21000 e 21001 verificadas (§B.5.2) |
| derivadas: `embb_throughput`, qSlice, CCO, escalonador por UE, MRO, Load Balancer, Beamformer, ISAC | `xapp-<nome>`, uma por pod | idem | no ar |
| Traffic Steering original (`ric-app-ts` `beb44e0`, C++) | `xapp-ts-original` | `xapp-ts-original`; `scripts/build_ts_pod_bundle.sh` e `scripts/deploy_ts_original.sh` | no ar; A1 20008 chega, mas o TS não lê o limiar (§B.5.3) |
| AD e QP do TS (papéis da D3) e destino do `HandOff` | `xapp-ts-adqp` | idem | no ar, emulados (§B.5.3) |
| xSlice, ES Orange (FlexRIC) | — | backend OSC do `libe42_shim` (docs/08 §7.1) | outra sessão |
| rApp Resource_Optimizer_GR | `rapp-resource-optimizer-gr` (`nonrtric`) | `rapps`; `scripts/deploy_rapps.sh` | no ar, publica 20001, 21000 e 21001 (§B.5.2) |
| rApp de governança | `rapp-governance` (`nonrtric`) | idem | no ar; leu o `/governance` e publicou a 20000, aplicada pela RDL (§B.5.2) |

Descrição: cada linha é uma xApp ou um rApp, o pod que o roda, o chart e o script de implantação, e o que foi verificado. As derivadas ES-GR (`energy_saving`, pod `xapp-es-gr`), TS-GR (`traffic_steering_derivada`, pod `xapp-ts-gr`) e `rogue_xapp` (pod `xapp-rogue`) estão no chart, desligadas: os papéis delas são do ES Orange, do TS original e do teste de segurança do S7 e do S15. Até 2026-12-01, a ES-GR e a TS-GR se chamavam `energy-saving-derivada` e `ts-derivada` no chart.

**Ordem de implantação** (Ubuntu do WSL, raiz do repositório):

1. `bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml` (com `RDL_LEVEL=N12` para a N2). A `kpm-probe` instala o venv e o RMR no volume que as outras xApps usam.
2. `bash scripts/deploy_xapps.sh`.
3. `bash scripts/build_ts_pod_bundle.sh` (uma vez) e `bash scripts/deploy_ts_original.sh`.
4. `bash scripts/deploy_rapps.sh`. O script registra antes os tipos A1 da RDL e do GreenRAN no A1 Mediator.

Os scripts recusam `src/` com alterações não commitadas. `HEAD_ONLY=1` implanta o HEAD mesmo assim: as alterações do checkout não entram no pod e a lista delas sai na tela.

#### B.5.1 Uma subscrição por xApp

Cada xApp do chart `xapps-proponentes` (`files/xapp_pod.py`) é a classe do `src/` sem mudança na regra de decisão, com o próprio registro no AppMgr e a própria subscrição KPM no SubMgr.
- **Subscrição própria:** a Action Definition pede as mesmas métricas da RDL numa permutação própria (`measPerm`, de 1 a 13; o TS usa a 14). Com Action Definitions diferentes, o SubMgr não funde as subscrições, e cada xApp recebe as Indications pelo próprio `ricInstanceID` (subid RMR). A RDL usa a ordem original (permutação 0).
- **Entrada e saída:** depois da Indication de UEs, a xApp decide e propõe à RDL pelo RMR 30000. O resultado (30001) volta filtrado pelo `xapp_id`. Um ACK ou Failure que caia nela por rota -1 é repassado à RDL pelo 30000.
- **Estado:** `GET /status` em cada pod mostra as Indications por subid, as propostas, os resultados e a política A1.
- **Volume:** os pods usam o volume da `kpm-probe` e esperam o venv dela. Não instalam nada (o limite de memória de 192 MiB não comporta o pip).

**Tabela de rotas de 27/11 (RtMgr com o patch do §B.6.2):** o RtMgr gera o 30000 por remetente, `mse|30000,<xApp>|-1|<kpm-probe>`, uma linha por proponente. Só a RDL declara `TS_UE_LIST` (30000) como recebido.

#### B.5.2 A1 do rApp até a xApp

Verificado em 27/11, 16:31 UTC, com o `rapp-resource-optimizer-gr` em pod no `nonrtric`:
- o rApp publicou 20001, 21000 e 21001 no A1-PMS (`a1pms.nonrtric:8081`), com HTTP 201 (às 16:54, o `rapp-governance` leu o `/governance` da RDL e publicou a 20000, aplicada pela RDL);
- o A1 Mediator entregou pelo RMR 20010: a 20001 à RDL (`kpm-probe`, `applied: true`), a 21000 à `xapp-ranslicer` e a 21001 à `xapp-energysaver` (evento `a1_policy` com `status: OK`);
- cada xApp respondeu 20011.

**Achado: tipos A1 apagados com o dbaas.** O dbaas tinha reiniciado (96 reinícios), e o A1 Mediator guarda os tipos de política nele, num Redis sem persistência. A lista de tipos estava vazia, e o A1-PMS recusava as políticas com `Type: 20001 not supported by RIC: ric1`. Os tipos foram registrados de novo com `scripts/a1/register_policy_types.py`, e o A1-PMS os viu em cerca de 30 s. O `deploy_rapps.sh` passou a fazer esse registro, que é idempotente.

#### B.5.3 Traffic Steering original em pod

- **Sem Docker e sem download:** `scripts/build_ts_pod_bundle.sh` junta o `ts_xapp` compilado no WSL (docs/08 §4.3), as 84 bibliotecas que ele carrega e o carregador dinâmico do Ubuntu 24.04 (glibc 2.39), em 39 MB, com `MANIFEST.sha256`. O pod monta o pacote por hostPath, confere o manifesto e roda o binário pelo carregador do pacote. O `ts_xapp` tem sha256 `bda317ab2f38…`.
- **Descritor:** o original do repositório, só com o `ts_control_ep` apontando para o pod `xapp-ts-adqp` (`ts_control_api: rest`, o padrão do descritor). O TS nunca envia 12040, porque o executor é só a RDL (§B.6.2). A RC xApp não é implantada.
- **Rotas que separam o 30000:** o TS roda com tabela estática (`RMR_SEED_RT`, `RMR_RTG_SVC=-1`): 30000 e 30004 vão só ao `xapp-ts-adqp`, e 20011 ao A1 Mediator. O `xapp-ts-adqp` registra o TS no AppMgr sem `TS_UE_LIST` entre as mensagens enviadas e com a política 20008. O RtMgr cria então só `mse|20010|20008|ts`, `mse|30002,adqp|-1|ts` e `mse|30003,adqp|-1|ts`, e o 30000 do TS nunca chega à RDL.
- **Achado: o RtMgr descarta xApp sem porta de rotas.** Na primeira tentativa, o RtMgr não gerou nenhuma rota para o TS. Ao registrar uma xApp, ele abre uma conexão com a porta 4561 dela. Se não consegue, descarta o endpoint inteiro (`pkg/sbi/sbi.go`, `updateEndpoints`, `continue` depois do erro de `AddEndpoint`). Um contêiner `rmr-route-sink` no pod do TS passou a aceitar essa conexão e descartar a tabela recebida. Com ele, as três rotas acima apareceram.
- **AD e QP:** `xapp-ts-adqp` (`files/ts_adqp.py`) faz os papéis da D3 com subscrição KPM própria.
  - **AD emulada:** UE com vazão abaixo de 0,2 Mbit/s vai ao TS pelo 30003.
  - **QP emulada:** vazão medida na servidora e, nas vizinhas, a medida escalada por Shannon.
  - **`HandOff`:** o pedido do TS por REST vira proposta `HANDOVER` (`xapp_impl: original`) à RDL pelo 30000.
  - **Limite no NORI:** o KPM do NORI não traz RSRP das vizinhas e tem uma célula só. Com isso, a QP só tem a servidora, e o TS não pede handover até o NORI multicelular (§B.4).
  - **AD e QP originais:** os do O-RAN SC treinados no aquecimento (docs/08 §10.18) leem RSRP, RSRQ, SINR e posição, que o KPM do NORI não tem. O autor autorizou em 27/11 o download das bibliotecas deles (pandas 1.5.3, scikit-learn 1.3.2, statsmodels 0.14.0, scipy 1.11.4 e numpy 1.26.4, cerca de 92 MB), mas o modo `original` no pod espera o KPM multicelular.
- **A1 20008 pelo A1-PMS:** o `deploy_ts_original.sh` registra o tipo (pelo pod AD/QP) e publica a instância `ts-limiar` no A1-PMS. O TS recebeu o 20010 (log: `Policy Callback got a message, type=20010`).
- **Achado: o TS original não lê a política do A1 Mediator 3.2.2.** O mediador manda o `payload` como texto JSON (`"payload":"{\"threshold\":5}"`), e o `PolicyHandler` do TS espera um objeto (`"payload": {"threshold": 5}`, comentário em `ts_xapp.cpp`). O TS não acha o `threshold`, fica com o limiar 0 e não responde 20011. A instância fica `NOT_ENFORCED`. São dois componentes do O-RAN SC incompatíveis entre si; o TS fica sem alteração.

#### B.5.4 RDL no pod

A RDL é a `kpm-probe` no modo `xapps`: o caminho E2 verificado (codec v3, subscrição, Control com o `ricInstanceID` da própria subscrição, ACK) e a decisão pelo pipeline real da `RDLxApp` (`src/rdl_xapp.py`, `process_actions`).
- **Decisor persistente** (`files/rdl_pod.py`): antes, cada decisão criava e fechava uma `RDLxApp`, e nada passava de uma decisão para a outra. Agora o decisor vive o tempo do pod: o registro de xApps, as recusas, o grafo de conhecimento, a histerese e as políticas A1 continuam entre as decisões. `RDL_PERSISTENT=false` volta ao comportamento anterior.
- **Governança:** `GET /governance`, `GET /rejections` e `GET /rdl` na porta 8080 da `kpm-probe` são as mesmas visões da `RDLxApp` (doc 02, Parte B). O rApp de governança lê o `/governance`.
- **RDL-N2:** com `RDL_LEVEL=N12`, o raciocínio da `RDLxApp` é trocado pelo hierárquico da Fase 2 (`cardl.hierarchy.attach_hierarchical`), como no braço N12 das campanhas.
  - O pacote vem de um commit do XApp-RDL-F2 (`cardl/`, `experiments/training/selection.json` e os três checkpoints), gerado pelo `deploy_kpm_probe.sh`.
  - O PyTorch 2.15.0+cpu, o mesmo do venv das campanhas N12, não tem roda para o Python 3.10. Por isso a RDL com N2 usa a imagem `python:3.12-slim-bookworm` e um venv próprio (`venv-py312`). O venv do Python 3.10, usado pelas proponentes, fica como está.
  - Downloads autorizados pelo autor em 27/11: imagem `python:3.12-slim-bookworm` (45 MB), torch 2.15.0+cpu cp312 (210 MB, download.pytorch.org) e as dependências dele (cerca de 9 MB), fixadas nas versões do venv `xapp-rdl`.
  - A falha ao montar a N2 derruba o pod. A RDL não cai em silêncio para a N1.
  - O pacote leva só o checkpoint selecionado. Com os três, o segredo da release do Helm passava de 1 MiB, porque os pacotes vão nos valores e no manifesto.
- **Verificado em 27/11, 17:16 UTC** (revisão 31 da `kpm-probe`, `src/` de `dc05ad2d`): evento `rdl_ready` com `level: N12`, Fase 2 no commit `4c8263cf`, checkpoint `mappo_seed101` (sha256 `77f883013af0…`, o mesmo da seleção) e raciocínio hierárquico. A carga do PyTorch levou 71,6 s, com o WSL sobrecarregado. As `nori-proponentes` saíram, porque as mesmas xApps rodam agora em pods próprios.
- **Implantação de 27/11:** `HEAD_ONLY=1 RDL_LEVEL=N12 bash scripts/deploy_kpm_probe.sh -f deploy/helm/xapp-kpm-probe/values-rdl-pods.yaml`. O `src/` do checkout tinha alterações de outras frentes, fora do pacote.

#### B.5.5 Memória por pod

Medida com `scripts/observe/pods_memory.sh` (`memory.current` do cgroup de cada pod), em 27/11 às 13:55, sem execução do NORI:

| Pod | Memória | Limite |
| :-- | :-- | :-- |
| `kpm-probe` (RDL-N1) | 83 MB | 1 GiB |
| cada uma das 10 proponentes `xapp-*` | 51 a 62 MB | 192 MiB |
| `xapp-ts-adqp` | 56 MB | 192 MiB |
| `xapp-ts-original` (TS e coletor de rotas) | 13 MB | 128 + 32 MiB |
| `rapp-resource-optimizer-gr` | 23 MB | 128 MiB |

Descrição: memória ocupada por cada pod novo, com o limite posto no chart. As 13 xApps e o rApp somam cerca de 680 MB. Com eles e a plataforma no ar, ficaram 1,7 GB disponíveis no WSL.

#### B.5.6 Pendências

- **Execução S8 com as xApps em pods e a RDL N1+N2:** espera o NORI livre. Às 14:18 (hora local) o pod `nori-ns3` foi recriado para o NORI multicelular, e o preparo dele levou a carga do WSL a 83. O A1-PMS entrou em CrashLoop, e o host Windows ficou com menos de 100 MB livres: a VM do WSL ocupa os 5 GB dela, e o Windows comprimiu 4,2 GB. Com tudo no ar, a memória do host é o limite, não a do WSL.
- **Volume da `kpm-probe`:** o PVC declara 1 GiB, e o venv do Python 3.12 com o PyTorch passa disso. O `local-path` não impõe o tamanho, mas o valor declarado precisa subir.
- **Resultado das propostas (30001)** com várias proponentes: §B.6.3.
- **AD e QP originais** no pod: esperam o KPM multicelular (§B.4).
- **Limiar do TS:** com o A1 Mediator 3.2.2, só alterando o TS ou o mediador (§B.5.3).

### B.6 RtMgr com várias xApps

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

**Subscrição fundida no J** (`nori_S8_B0_relj_fundida_seed9302`): as duas xApps receberam as 70 Indications da subscrição única. No I, só a `kpm-probe` recebia (docs/08 §10.6). No J, a entrega das Indications com subscrição fundida funciona.

#### B.6.1 Rotas com subid -1, RMR e a RC xApp (27/11)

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

#### B.6.2 Soluções aplicadas (27/11)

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

#### B.6.3 Mesmo defeito no resultado das propostas (RMR 30001)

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

#### B.6.4 Ordem de subida dos componentes (29/11)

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

### B.7 Memória do WSL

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
- **O que falta medir:** o NORI com 3 a 4 gNBs e mais UEs, e o TS original com a QP e a AD, que carregam bibliotecas de aprendizado de máquina. Essa medição vem antes da primeira rodada (§B.8, etapa 3). Se não couber, as opções em ordem são:

1. limites de memória por pod;
2. várias xApps derivadas num mesmo pod;
3. aumentar a memória do WSL, o que depende do espaço no C:.

### B.8 Etapas

1. Plataforma J e A1 com o adaptador oficial (§B.2 e §B.3).
2. Teste do RtMgr no J (§B.6).
3. Medição da memória com a plataforma e os pods (§B.7).
4. rApps no Non-RT RIC publicando pelo A1-PMS (§B.5).
5. RDL com N1 e N2 e as xApps como pods (§B.5).
6. NORI com um nó E2 por gNB e os novos controles; cenários portados (§B.4).
7. Remoção do orquestrador e dos scripts e testes que dependem dele.
