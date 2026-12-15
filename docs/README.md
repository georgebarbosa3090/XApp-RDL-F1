# Documentação — Fase 1 (RDL-N1)

## Por onde começar

| Se você quer… | Leia |
| :-- | :-- |
| entender as peças e quem fala com quem | [01](01_componentes_e_fluxos.md) |
| entender como a RDL-N1 decide | [02](02_modelo_de_decisao_h_rdl.md) |
| saber o que cada cenário testa | [03](03_cenarios_e_conflitos.md) |
| instalar e rodar a bancada | [04](04_instalacao_e_operacao.md); servidor em [18](18_implantacao_em_servidor.md) e [19](19_comandos_no_servidor.md); k8s em [20](20_clusters_k3s_e_k8s.md) |
| acompanhar uma execução ao vivo | [05](05_observabilidade_e_campanhas.md) |
| ver os resultados | [06](06_metodologia_e_resultados.md) |
| entender a malha fechada | [12](12_xapps_originais_malha_fechada.md) e [pré-registro 11](preregistros/11_campanha_malha_fechada_s0_s15.md) |
| saber o que está certificado | [07](07_certificacao_e_achados.md) |

## Documentos

| # | Documento | Conteúdo |
| :-: | :-- | :-- |
| 01 | [Componentes e fluxos](01_componentes_e_fluxos.md) | o que é simulado, emulado ou real; protocolos, portas e mensagens; fluxos |
| 02 | [Modelo de decisão da RDL-N1](02_modelo_de_decisao_h_rdl.md) | Safety Guard, percepção, TVS/EEVS, Refinement, despacho |
| 03 | [Cenários e conflitos](03_cenarios_e_conflitos.md) | tipos de conflito; cenários S0–S15, G1 e G2 |
| 04 | [Instalação e operação](04_instalacao_e_operacao.md) | pilha nativa, RIC, NORI, xApp, solução de problemas |
| 05 | [Observabilidade e campanhas](05_observabilidade_e_campanhas.md) | painéis ao vivo, InfluxDB e Grafana, campanhas |
| 06 | [Metodologia e resultados](06_metodologia_e_resultados.md) | desenho, métricas e resultados |
| 07 | [Certificação e achados](07_certificacao_e_achados.md) | gates G0–G6 e registro de achados |
| 08 | [Frameworks e ações críticas](08_frameworks_e_acoes_criticas.md) | frameworks avaliados; ações que não podem esperar a janela |
| 09 | [SMO, Non-RT RIC e rApp](09_smo_non_rt_ric_e_rapp.md) | A1-PMS na bancada e o SMO completo |
| 10 | [Governança hierárquica das xApps](10_governanca_hierarquica_xapps.md) | registro, NetworkPolicy, conflito implícito, grafo de conhecimento |
| 11 | [xApps do GreenRAN e testbed](11_greenran_xapps_rapp_e_testbed.md) | RANSlicer, EnergySaver, rApp e perfis srsRAN e OAI |
| 12 | [xApps originais em malha fechada](12_xapps_originais_malha_fechada.md) | orquestrador, braços B0/B3/N12 e diário da malha fechada |
| 13 | [Modelo de energia](13_modelo_de_energia.md) | potência da estação base e métrica por cenário |
| 14 | [Calibração de pesos](14_calibracao_de_pesos.md) | pesos do TVS/EEVS calibrados com dados |
| 15 | [Plano de fatiamento P1 e P4](15_plano_fatiamento_p1_p4.md) | fatiamento no testbed sem slicing |
| 16 | [Detecção de anomalias](16_deteccao_de_anomalias.md) | AD original e emulado |
| 17 | [RIC real em todas as simulações](17_ric_real_em_todas_simulacoes.md) | E2Term, RMR, xApps em pods e A1 real; Release J |
| 18 | [Implantação em servidor](18_implantacao_em_servidor.md) | bancada completa numa estação maior |
| 19 | [Comandos no servidor](19_comandos_no_servidor.md) | sequência pronta para copiar e colar |
| 20 | [Clusters k3s e k8s](20_clusters_k3s_e_k8s.md) | as duas modalidades, como alternar e diagnosticar |
| 21 | [Demonstração do S8 com o SDL real](21_demo_s8_validacao_sdl.md) | execução de 2026-12-02 passo a passo |
| 22 | [Avaliação do NORI e do O-RAN SC](22_avaliacao_nori_s0_s15_oran.md) | o que o NORI cobre de S0–S15; compatibilidade com o O-RAN SC |
| 23 | [Patches do NORI](23_relatorio_tecnico_patches_nori.md) | problema, decisão e resultado de cada patch |
| 24 | [Mapa de artigos para o SBRC 2027](24_conferencia_mapa_sbrc2027.md) | correções de estado e datas do SBRC 2027 |
| — | [Pré-registros](preregistros/README.md) | 01 a 11, fixados antes de cada avaliação |
| — | [Apresentação v5](apresentacao_v5/NOTAS.md) | notas e fonte LaTeX da apresentação |

Outras pastas: [`compliance/`](compliance/README.md) (perfis e política de evidência), [`e2/`](e2/version-matrix.md) (versões E2), [`figures/`](figures/README.md), [`osc/`](osc/rtmgr-ack-default-routes-report.md) (relatório para o O-RAN SC).

## Glossário

| Termo | Significado |
| :-- | :-- |
| RDL-N1 / RDL-N2 | nível de regras (Fase 1) / nível aprendido com o MAPPO (Fase 2) |
| B0–B3 | sem coordenação, FIFO, prioridade estática, RDL-N1 |
| N12 / N12G | RDL-N1 com a RDL-N2 / o mesmo sem o critério do grafo |
| Malha aberta / fechada | propostas de um catálogo fixo / das xApps em execução lendo o KPM |
| NORI | módulo E2 para ns-3 + 5G-LENA; o gNB simulado fala E2 real com o RIC |
| G0–G6 | gates de evidência avaliados pelo certificador |

## Convenções

- Status de validação só com evidência: execução em `experiments/runs/` com manifesto e hashes, ou veredito do certificador.
- Mudança de código atualiza os documentos afetados no mesmo commit.
- A Fase 2 tem numeração própria: "docs/07 da Fase 2" é um documento daquele repositório.
