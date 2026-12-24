# Documentação — Fase 1 (RDL-N1)

## Por onde começar

| Se você quer… | Leia |
| :-- | :-- |
| entender as peças e quem fala com quem | [01](01_componentes_e_fluxos.md) |
| entender como a RDL-N1 decide | [02](02_modelo_de_decisao_h_rdl.md) |
| saber o que cada cenário testa | [03](03_cenarios_e_conflitos.md) |
| instalar e rodar a bancada | [04](04_instalacao_e_operacao.md) (servidor e k8s nas partes A–C) |
| subir o projeto completo (N1 + N2) com os rApps RO e GO, com RAN simulada ou real | [04 §7.7](04_instalacao_e_operacao.md#77-projeto-completo-no-laço-de-governança-rdl-n1--rdl-n2-rapps-ro-e-go) |
| acompanhar uma execução ao vivo | [05](05_observabilidade_e_campanhas.md) |
| ver os resultados | [06](06_metodologia_e_resultados.md) |
| entender a malha fechada | [08](08_malha_fechada.md) e pré-registro 11 (fora do repositório) |
| ver a comparação da RDL-N1 com as regras simples no RIC real | [relatório técnico de 2026-12-23](../reports/avaliacao/relatorio_tecnico_rdl_n1_pr17_20261223.md) |
| saber o que está certificado | [07](07_certificacao_e_achados.md) |

## Documentos

| # | Documento | Conteúdo | Partes |
| :-: | :-- | :-- | :-- |
| 01 | [Componentes e fluxos](01_componentes_e_fluxos.md) | o que é simulado, emulado ou real; protocolos, portas, mensagens e fluxos | A: SMO, Non-RT RIC e rApp; B: RIC real em todas as simulações (Release J) |
| 02 | [Modelo de decisão da RDL-N1](02_modelo_de_decisao_h_rdl.md) | Safety Guard, percepção, TVS/EEVS, Refinement, despacho | A: frameworks e ações críticas; B: governança hierárquica e grafo de conhecimento; C: calibração de pesos |
| 03 | [Cenários e conflitos](03_cenarios_e_conflitos.md) | tipos de conflito; S0–S15, G1 e G2 | — |
| 04 | [Instalação e operação](04_instalacao_e_operacao.md) | pilha nativa, RIC, NORI, xApp, solução de problemas | A: implantação em servidor; B: comandos no servidor; C: clusters k3s e k8s |
| 05 | [Observabilidade e campanhas](05_observabilidade_e_campanhas.md) | painéis ao vivo, InfluxDB e Grafana, campanhas | — |
| 06 | [Metodologia e resultados](06_metodologia_e_resultados.md) | desenho, métricas e resultados | A: demonstração do S8 com o SDL real |
| 07 | [Certificação e achados](07_certificacao_e_achados.md) | gates G0–G6 e registro de achados | A: conferência do mapa de artigos e SBRC 2027 |
| 08 | [Malha fechada](08_malha_fechada.md) | orquestrador, xApps originais, braços B0/B3/N12/N12G e diário | A: detecção de anomalias |
| 09 | [Bancada NORI](09_bancada_nori.md) | o que o NORI cobre de S0–S15; compatibilidade com o O-RAN SC | A: patches do NORI |
| 10 | [Testbed](10_testbed_greenran_energia_fatiamento.md) | xApps do GreenRAN, rApp e perfis srsRAN e OAI | A: modelo de energia; B: fatiamento P1 e P4 |
| 11 | [Arquitetura em escala](11_arquitetura_em_escala.md) | proposta de longo prazo: partições, grafos em camadas, projeção de crescimento | — |
| 12 | [Falhas e correção automática](12_falhas_e_correcao_automatica.md) | falhas da campanha do pré-registro 17, causas, sinais confiáveis e especificação da ferramenta de correção | — |
| 13 | [Ordem manual da bancada](13_ordem_manual_da_bancada.md) | subir e conferir cada componente do RIC, as xApps e o NORI à mão, na ordem | — |
| — | [Pré-registros](preregistros/README.md) | 01 a 11, fixados antes de cada avaliação |
| — | [Apresentação v5](apresentacao_v5/NOTAS.md) | notas e fonte LaTeX da apresentação |

Outras pastas: [`compliance/`](compliance/README.md) (perfis e política de evidência), [`e2/`](e2/version-matrix.md) (versões E2), [`figures/`](figures/README.md), [`osc/`](osc/rtmgr-ack-default-routes-report.md) (relatório para o O-RAN SC).

## Numeração anterior (até 2026-12-15)

Os 24 documentos viraram 10 em 2026-12-15. Cada documento absorvido virou uma parte, com os mesmos números de seção: o antigo 18 §3 é hoje o 04 §A.3. Pré-registros, relatórios em `reports/` e evidências em `experiments/` continuam citando os números antigos:

| Antigo | 01–07 | 08 | 09 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 |
| :-- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| Hoje | iguais | 02 A | 01 A | 02 B | 10 | 08 | 10 A | 02 C | 10 B | 08 A | 01 B | 04 A | 04 B | 04 C | 06 A | 09 | 09 A | 07 A |

Antes de 2026-11-30 havia outra numeração: nos registros dessa época, 16 é a malha fechada e 21 o RIC real (a tabela de 2026-11-30 está no histórico do git, `docs/README.md` no commit `afc7e525`).

## Glossário

| Termo | Significado |
| :-- | :-- |
| RDL-N1 / RDL-N2 | nível de regras (Fase 1) / nível aprendido com o MAPPO (Fase 2) |
| B0–B3 | sem coordenação, FIFO, prioridade estática, RDL-N1 |
| N12 / N12G | RDL-N1 com a RDL-N2 / o mesmo sem o critério do grafo |
| N12R / N12RM / N12M | o N12 com a disputa de teto de PRB decidida pela regra fixa / pela regra com as vazões já medidas em outros tetos / pelo modelo. O N12 segue a implantação, e a escolha fica gravada em `rdl_n2.family_a` de cada execução: regra com medidas desde o fim de 2026-12-17, regra fixa no começo desse dia, modelo antes disso |
| Malha aberta / fechada | propostas de um catálogo fixo / das xApps em execução lendo o KPM |
| NORI | módulo E2 para ns-3 + 5G-LENA; o gNB simulado fala E2 real com o RIC |
| G0–G6 | gates de evidência avaliados pelo certificador |

## Convenções

- Status de validação só com evidência: execução em `experiments/runs/` com manifesto e hashes, ou veredito do certificador.
- Mudança de código atualiza os documentos afetados no mesmo commit.
- A Fase 2 tem numeração própria: "docs/07 da Fase 2" é um documento daquele repositório.
