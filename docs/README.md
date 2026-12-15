# Documentação — xApp RDL (Fase 1: RDL-N1)

## Por onde começar

| Se você quer… | Leia |
| :-- | :-- |
| entender as peças do projeto, quem fala com quem e por qual protocolo | [01 — Componentes e fluxos](01_componentes_e_fluxos.md) |
| entender como a RDL-N1 decide | [02 — Modelo de decisão](02_modelo_de_decisao_h_rdl.md) |
| saber o que cada cenário testa | [03 — Cenários e conflitos](03_cenarios_e_conflitos.md) |
| instalar e rodar a bancada | [04 — Instalação e operação](04_instalacao_e_operacao.md) |
| subir a bancada completa numa estação maior | [18 — Implantação em servidor](18_implantacao_em_servidor.md) e [19 — Comandos no servidor](19_comandos_no_servidor.md) |
| usar Kubernetes (kubeadm) em vez do k3s, alternar entre os dois, manter o cluster e diagnosticar erros | [20 — Clusters k3s e k8s](20_clusters_k3s_e_k8s.md) |
| acompanhar uma execução ao vivo ou rodar uma campanha | [05 — Observabilidade e campanhas](05_observabilidade_e_campanhas.md) |
| ver os resultados | [06 — Metodologia e resultados](06_metodologia_e_resultados.md) |
| entender a malha fechada (xApps em execução, RDL-N1 e RDL-N2 no laço) | [12 — xApps originais em malha fechada](12_xapps_originais_malha_fechada.md) e [pré-registro 11](preregistros/11_campanha_malha_fechada_s0_s15.md) |
| saber o que está certificado e o que foi corrigido | [07 — Certificação, conformidade e achados](07_certificacao_e_achados.md) |
| conferir o que foi fixado antes de cada avaliação | [Pré-registros](preregistros/README.md) |

## Documentos principais

| # | Documento | Conteúdo |
| :-: | :-- | :-- |
| 01 | [Componentes e fluxos](01_componentes_e_fluxos.md) | O que é simulado, emulado ou real. Quem se registra em quem. Protocolos, portas, tipos de mensagem RMR e identificadores E2. O que cada ação faz em cada pilha. Componentes do NORI. PCAP e tshark. Diagramas de cada fluxo: registro, subscrição, KPM, decisão e Control, efeito, certificação, observabilidade e pilha nativa |
| 02 | [Modelo de decisão da RDL-N1](02_modelo_de_decisao_h_rdl.md) | Modos de operação, entrada de propostas, Safety Guard, percepção, TVS/EEVS, Refinement, parâmetros controláveis, integração E2 da `RDLxApp`, limitações |
| 03 | [Cenários e conflitos](03_cenarios_e_conflitos.md) | Tipos de conflito, cenários S0–S15, G1 e G2, e o que cada um atua na bancada NORI |
| 04 | [Instalação e operação](04_instalacao_e_operacao.md) | Ambiente, pilha nativa, execução com proveniência, campanhas, certificação, k3s (k8s em [20](20_clusters_k3s_e_k8s.md)), Near-RT RIC, NORI, xApp `kpm-probe`, dissecação do PCAP, Helm, solução de problemas |
| 05 | [Observabilidade e campanhas](05_observabilidade_e_campanhas.md) | Painel tmux, comandos de cada aba ao vivo (NORI, E2AP, xApp, RIC, Kubernetes, UEs), InfluxDB e Grafana, campanhas NORI e nativa |
| 06 | [Metodologia e resultados](06_metodologia_e_resultados.md) | Pergunta, desenho, métricas, proveniência, resultados da pilha nativa e da bancada com E2 real (fases 1–4, campanha S0–S8, v6, v7, G5), ameaças à validade |
| 07 | [Certificação, conformidade e achados](07_certificacao_e_achados.md) | Versões de especificação, estado por interface, gates G0–G6, registro de achados e correções |
| 08 | [Frameworks e ações críticas](08_frameworks_e_acoes_criticas.md) | Frameworks avaliados para o GreenRAN; classes de urgência e alternativas fora da RDL (dApps, E2SM-RC Policy, guarda na DU, A1) |
| 09 | [SMO, Non-RT RIC e rApp](09_smo_non_rt_ric_e_rapp.md) | A1-PMS do O-RAN SC na bancada, A1 via RMR, fluxo de ML do MAPPO, passo a passo do SMO completo |
| 10 | [Governança hierárquica das xApps](10_governanca_hierarquica_xapps.md) | Registro e NetworkPolicy, interceptação por rota, conflito implícito, rApp de governança, supervisão sob demanda; onde ficam dbaas, NetworkX e Neo4j |
| 11 | [xApps do GreenRAN, rApp e testbed](11_greenran_xapps_rapp_e_testbed.md) | RANSlicer-GreenRAN, EnergySaver-GreenRAN, rApp Resource_Optimizer_GR; perfis srsRAN (GERCOM) e OAI (LACIS) |
| 12 | [xApps originais em malha fechada](12_xapps_originais_malha_fechada.md) | xApps originais propondo em malha fechada nas simulações de cenário: orquestrador, baselines B0/B3/N12, resultados por cenário |
| 13 | [Modelo de energia](13_modelo_de_energia.md) | Instrumentação no ns-3, modelo de potência da estação base e métrica por cenário |
| 14 | [Calibração de pesos](14_calibracao_de_pesos.md) | Calibração dos pesos do TVS/EEVS com dados |
| 15 | [Plano de fatiamento: P1 e P4](15_plano_fatiamento_p1_p4.md) | Testbed sem slicing: fatia no núcleo com o GT IQoS (P1) e fatiamento na pilha aberta, trilhas srsRAN/OCUDU e OAI/FlexRIC (P4); portões, riscos e perguntas em aberto |
| 16 | [Detecção de anomalias](16_deteccao_de_anomalias.md) | AD original (Isolation Forest) e como ele alimenta o Traffic Steering e o QP; AD emulado por regra; conflito implícito na governança da RDL |
| 17 | [RIC real em todas as simulações](17_ric_real_em_todas_simulacoes.md) | Regra de 27/11: E2Term, RMR, xApps em pods e A1 real em toda simulação; plataforma no Release J; adaptador A1 oficial; cenários multicelulares no NORI com um nó E2 por gNB no lugar do orquestrador |
| 18 | [Implantação em servidor](18_implantacao_em_servidor.md) | Bancada completa (RIC J, Non-RT RIC, RDL F1+F2, xApps, TS, rApps, observabilidade, grafo e NORI) numa estação Linux maior: requisitos, preparação, `implantar_servidor.sh` e o que levar da estação atual; comandos prontos em [19](19_comandos_no_servidor.md) |
| 19 | [Comandos no servidor](19_comandos_no_servidor.md) | Sequência pronta para copiar e colar: pacotes e SCTP, k3s, Helm 4, repositórios e venv, pacote do TS e RtMgr corrigido, implantação, NORI, cenário e certificação |
| 20 | [Clusters k3s e k8s](20_clusters_k3s_e_k8s.md) | As duas modalidades de cluster (k3s e Kubernetes/kubeadm) e como alternar; instalação do k8s no WSL2; implantação da bancada em cada uma; manutenção do Kubernetes e diagnóstico de erros por sintoma; ordem de subida com comando, tempo de espera e erros por item (§9) |
| 21 | [Demonstração: S8 com a RDL no SDL real](21_demo_s8_validacao_sdl.md) | Execução de 2026-12-02 pelo RIC real, com roteiro em um script (`demo_s8_validacao_sdl.sh`), tempos de cada passo, cadeia E2, decisão da RDL, Control/ACK, chaves da RDL no DBaaS (1 → 26), certificação (G0, G1, G3) e limites (G4); segunda execução com o Control na 12.ª Indication (9403: série cobre as janelas, vazão inalterada, v5 `INCONSISTENT`) |
| 22 | [Avaliação do NORI para S0–S15 e do O-RAN SC](22_avaliacao_nori_s0_s15_oran.md) | O que o NORI cobre de S0–S15 (um gNB; o exemplo multicélula nunca rodou pelo RIC); compatibilidade de E2SM-KPM, E2SM-RC e E2SM-CCC, das xApps e dos rApps com o O-RAN SC |
| 23 | [Relatório técnico dos patches do NORI](23_relatorio_tecnico_patches_nori.md) | Cada patch do NORI: problema, justificativa, método, decisões e resultado medido, com a execução de origem |
| 24 | [Conferência do mapa de artigos para o SBRC 2027](24_conferencia_mapa_sbrc2027.md) | Correções de estado do projeto e de atribuição de artigos numa conversa externa; datas e regras do SBRC 2027 |
| — | [Apresentação v5](apresentacao_v5/NOTAS.md) | Notas, dados, gráficos e fonte LaTeX da apresentação da campanha S0–S8 com o SDL |
| — | [Pré-registros](preregistros/README.md) | 01 a 11: desenhos v2–v7 da fase 4, campanha do G5, conflitos entre células, EEVS aditivo, S9–S15 com G1 e G2, e a campanha em malha fechada S0–S15 (em execução); cada um com o resultado registrado depois |

### Numeração anterior (até 2026-11-30)

Em 2026-11-30 os documentos foram renumerados em sequência, sem lacunas nem números repetidos. Registros congelados (pré-registros, relatórios em `reports/`, evidências em `experiments/`) não foram editados e ainda citam os números antigos; use a tabela para traduzir. Nos pré-registros só os caminhos dos links foram atualizados.

| Antes | Agora | Documento |
| :-: | :-: | :-- |
| 09 | 08 | Frameworks e ações críticas |
| 10 | 09 | SMO, Non-RT RIC e rApp |
| 11 | 10 | Governança hierárquica das xApps |
| 12 | 11 | xApps do GreenRAN, rApp e testbed |
| 16 | 12 | xApps originais em malha fechada |
| 17 | 13 | Modelo de energia |
| 18 | 14 | Calibração de pesos |
| 19 | 15 | Plano de fatiamento P1 e P4 |
| 20 | 16 | Detecção de anomalias |
| 21 | 17 | RIC real em todas as simulações |
| 22 (implantação) | 18 | Implantação em servidor |
| 22 (comandos) | 19 | Comandos no servidor |
| — | 20 | Clusters k3s e k8s (novo) |

Os documentos de 01 a 07 não mudaram de número. A Fase 2 ([XApp-RDL-F2](https://github.com/georgebarbosa3090/XApp-RDL-F2)) tem numeração própria: citações como "docs/17 §8 da Fase 2" são de documentos daquele repositório e não foram alteradas.

## Glossário curto

| Termo | Significado |
| :-- | :-- |
| RDL-N1 | o nível de regras e políticas da Fase 1: Safety Guard, TVS/EEVS e Refinement |
| NORI | módulo E2 para o ns-3 + 5G-LENA (`lasseufpa/nori`); na bancada, o gNB simulado fala E2 real com o RIC |
| KPM_t0 / KPM_t1 | o relatório KPM antes do Control (que dispara a decisão) e o primeiro depois dele |
| B0–B3 | baselines: sem coordenação, FIFO, prioridade estática e RDL-N1 |
| N12, N12G | malha fechada: RDL-N1 com a RDL-N2 (conflitos de alta complexidade vão ao MAPPO da Fase 2); N12G é a mesma sem o critério do grafo de conhecimento no roteamento |
| RDL-N2 | o nível aprendido da Fase 2 (MAPPO com restrição), com a RDL-N1 como reserva |
| Malha aberta / fechada | propostas de um catálogo fixo / propostas das xApps em execução lendo o KPM |
| G0–G6 | gates de evidência avaliados pelo certificador |
| MEID | identificador do nó E2 usado pelo RMR para rotear o Control (`gnb_268_341_00000001` na bancada) |
| RMR | o roteador de mensagens interno do Near-RT RIC |

## Referência

| Pasta | Conteúdo |
| :-- | :-- |
| [`compliance/`](compliance/README.md) | Perfis de compatibilidade, política de evidência, matriz de rastreabilidade, perfil O-RAN SC |
| [`e2/`](e2/version-matrix.md) | Matriz de versões E2 e fontes das especificações |
| [`figures/`](figures/README.md) | Figuras e diagramas |
| [`osc/`](osc/rtmgr-ack-default-routes-report.md) | Relatório técnico em inglês para o O-RAN SC: rotas -1 de ACK do RtMgr com várias xApps, com o patch proposto |
| [`preregistros/`](preregistros/README.md) | Pré-registros das avaliações |

## Outros documentos do repositório

- [`../simulations/ns3/README.md`](../simulations/ns3/README.md): cenários ns-3, atuação na RAN e catálogo de conflitos.
- [`../deploy/helm/nori-ns3/README.md`](../deploy/helm/nori-ns3/README.md): bancada NORI via Helm.
- [`../deploy/helm/xapp-kpm-probe/README.md`](../deploy/helm/xapp-kpm-probe/README.md): xApp da bancada.
- [`../reproducibility/runbook.md`](../reproducibility/runbook.md): roteiro de reprodução.
- [`../reference-xapps/README.md`](../reference-xapps/README.md): xApps que geram as propostas.

## Convenções

- Status de validação só é declarado com evidência: uma execução em `experiments/runs/` com manifesto e hashes, ou um veredito do certificador. Testes unitários comprovam o comportamento do código, não a interoperabilidade.
- Toda mudança de código vem acompanhada da atualização dos documentos afetados, no mesmo commit.
- Os documentos são numerados na ordem de leitura. Rascunhos locais ficam em `docs/local/`, que não vai para o repositório.
