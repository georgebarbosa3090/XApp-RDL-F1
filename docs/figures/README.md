# Figuras

## Diagrama de sequência da RDL-N1 (revisado em 2026-12-27)

Versão completa em três formatos e versão curta, do artigo. Conferido com o código da `kpm-probe` e com os tempos do pré-registro 17. Descrição em [01 §8.9](../01_componentes_e_fluxos.md#89-uma-janela-da-rdl-n1-no-ric-real-do-kpm-ao-efeito).

| Arquivo | Formato | Uso |
| :-- | :-- | :-- |
| [`diagrama_sequencia_compacto_dissertacao.mermaid`](diagrama_sequencia_compacto_dissertacao.mermaid) | Mermaid | Markdown/GitHub |
| [`diagrama_sequencia_compacto_dissertacao.puml`](diagrama_sequencia_compacto_dissertacao.puml) | PlantUML | `plantuml -tpdf` |
| [`diagrama_sequencia_compacto_dissertacao.tex`](diagrama_sequencia_compacto_dissertacao.tex) | TikZ (standalone) | LaTeX/Overleaf |
| [`sequencia_rdl_n1_artigo.tex`](sequencia_rdl_n1_artigo.tex) e [`.png`](sequencia_rdl_n1_artigo.png) | TikZ (standalone) | figura do artigo da RDL-N1 |

## Arquitetura e fluxo da RDL-N1 (2026-12-27)

Figuras do autor, corrigidas de acordo com o código e com o cluster, no mesmo estilo.

| Arquivo | Conteúdo |
| :-- | :-- |
| [`arquitetura_rdl_ric_real`](01_arquitetura_e_modelagem/arquitetura_rdl_ric_real.png) (`.png` e `.drawio`) | SMO, Near-RT RIC e nós E2, com os componentes implantados na bancada ([01 §1.1](../01_componentes_e_fluxos.md#11-arquitetura-e-papel-de-cada-componente)) |
| [`fluxo_decisao_rdl_n1`](01_arquitetura_e_modelagem/fluxo_decisao_rdl_n1.png) (`.png` e `.drawio`) | caminho de uma proposta até o controle ou a recusa ([02 §4](../02_modelo_de_decisao_h_rdl.md#4-pipeline-de-decisão)) |
| [`sequencia_rdl_n1_janela_real`](01_arquitetura_e_modelagem/sequencia_rdl_n1_janela_real.png) (`.png` e `.drawio`) | a sequência de uma janela real, com a cor de cada participante ([01 §8.9](../01_componentes_e_fluxos.md#89-uma-janela-da-rdl-n1-no-ric-real-do-kpm-ao-efeito)) |

## Grafo de conhecimento

[`04_grafo_conhecimento/declarado_e_historico`](04_grafo_conhecimento/declarado_e_historico.png) (`.png` e `.svg`; o roteiro também gera o `.pdf`, que fica só local): as duas partes do grafo numa execução real do S2, geradas por [`scripts/figuras_grafo_conhecimento.py`](../../scripts/figuras_grafo_conhecimento.py) ([02 §4.5.2](../02_modelo_de_decisao_h_rdl.md#452-conhecimento-declarado-e-histórico)).

## Diagramas de arquitetura e conceituais

`01_arquitetura_e_governanca/` e `01_arquitetura_e_modelagem/` contêm diagramas ilustrativos (pipeline, componentes, infraestrutura, observabilidade, roadmap). Eles representam a arquitetura pretendida; quando divergirem do código, vale a descrição de [`../02_modelo_de_decisao_h_rdl.md`](../02_modelo_de_decisao_h_rdl.md). Em particular, figuras que mostram conformidade O-RAN ou integração E2 retratam objetivos, não interoperabilidade verificada.

### Governança hierárquica das xApps (2026-11-11)

Descritas no [doc 02, Parte B](../02_modelo_de_decisao_h_rdl.md#parte-b--governança-hierárquica-das-xapps-sob-a-rdl) e alinhadas ao código de 2026-11-11. São SVG autônomos, com cores fixas e fundo branco.

| Arquivo | Conteúdo |
| :-- | :-- |
| [`01_arquitetura_e_modelagem/governanca_4_niveis_arquitetura.svg`](01_arquitetura_e_modelagem/governanca_4_niveis_arquitetura.svg) | onde ficam os níveis 1 a 4: SMO/Non-RT RIC, Near-RT RIC com a RDL, NetworkPolicy no E2Term, RAN |
| [`01_arquitetura_e_modelagem/governanca_caminho_da_proposta.svg`](01_arquitetura_e_modelagem/governanca_caminho_da_proposta.svg) | caminho de uma proposta: autorização, teto, sob demanda, janela, arbitragem, RIC Control, KPM |

### NLI no NORI (2026-12-17)

| Arquivo | Conteúdo |
| :-- | :-- |
| [`01_arquitetura_e_modelagem/nli_no_nori_ns3.svg`](01_arquitetura_e_modelagem/nli_no_nori_ns3.svg) | onde a NLI entra no ns-3: arquivo do cenário, NLI, módulo NR, NORI e o caminho E2 até o RIC ([doc 09](../09_bancada_nori.md#onde-a-nli-entra)) |

## Resultados da campanha 1 (2026-12-29)

[`05_resultados_campanha1/`](05_resultados_campanha1/) traz os gráficos das 160 execuções do pré-registro 17, no RIC real, gerados por [`scripts/figuras_cenarios_pr17.py`](../../scripts/figuras_cenarios_pr17.py) a partir de [`reports/avaliacao/`](../../reports/avaliacao/). As descrições estão em [06 §5.10](../06_metodologia_e_resultados.md).

| Arquivos | Conteúdo |
| :-- | :-- |
| [`f01_decisoes.png`](05_resultados_campanha1/f01_decisoes.png) | Quantidade de decisões por cenário |
| [`f02_destino.png`](05_resultados_campanha1/f02_destino.png) | Destino das propostas, com o motivo da recusa |
| [`f03_recursos.png`](05_resultados_campanha1/f03_recursos.png) | Recursos solicitados e atendidos |
| [`f04_etapas_malha.png`](05_resultados_campanha1/f04_etapas_malha.png) | Início e fim de cada etapa da malha fechada, com a RDL fixa |
| [`f05_tempo_malha.png`](05_resultados_campanha1/f05_tempo_malha.png) | Tempo da malha fechada, do primeiro KPM ao último ACK |
| [`f06_tempo_decisao.png`](05_resultados_campanha1/f06_tempo_decisao.png) | Tempo de decisão por cenário e regra |
| [`f07_janela.png`](05_resultados_campanha1/f07_janela.png) | Duração da janela e espera do simulador, com a RDL fixa |
| [`f08_satisfacao.png`](05_resultados_campanha1/f08_satisfacao.png) | Satisfação por cenário e regra |
| [`f09_custo.png`](05_resultados_campanha1/f09_custo.png) | Comandos enviados e satisfação, da prioridade estática para a RDL |
| [`f10_xapps.png`](05_resultados_campanha1/f10_xapps.png) | Pedidos atendidos de cada xApp, com a RDL fixa |
| [`t_S0.png`](05_resultados_campanha1/t_S0.png) | S0 no tempo: sem conflito |
| [`t_S1.png`](05_resultados_campanha1/t_S1.png) | S1 no tempo: cota e potência numa célula |
| [`t_S2.png`](05_resultados_campanha1/t_S2.png) | S2 no tempo: cota e handover |
| [`t_S3.png`](05_resultados_campanha1/t_S3.png) | S3 no tempo: energia contra URLLC |
| [`t_S5.png`](05_resultados_campanha1/t_S5.png) | S5 no tempo: handover e margem do A3 |
| [`t_S6.png`](05_resultados_campanha1/t_S6.png) | S6 no tempo: muitos conflitos |
| [`t_S7.png`](05_resultados_campanha1/t_S7.png) | S7 no tempo: xApp maliciosa |
| [`t_S8.png`](05_resultados_campanha1/t_S8.png) | S8 no tempo: disputa de cota na célula saturada |

## Topologias de cenários

**S0 a S8 (refeitas em 2026-12-29).** Geradas por [`scripts/figuras_cenarios_ric_real.py`](../../scripts/figuras_cenarios_ric_real.py) a partir dos arquivos que o NORI lê ([`simulations/nori/cenarios/`](../../simulations/nori/cenarios/LEIAME.md)) e dos pedidos que as xApps fizeram na campanha 1. Substituem as de 2026-12-04, que mostravam as propostas do catálogo.

| Arquivo | Conteúdo |
| :-- | :-- |
| [`topologias_s0_s8_claro.png`](02_cenarios_e_topologias/topologias_s0_s8_claro.png) | S0 a S8 lado a lado |
| `s0_topologia_claro.png` … `s8_topologia_claro.png` | um cenário por figura, com rede, tráfego, xApps e pedidos por execução |
| [`manifesto_s0_s8.json`](02_cenarios_e_topologias/manifesto_s0_s8.json) | fontes e SHA-256 |

**S9 a S15, G1 e G2 (2026-12-04).** Geradas por [`scripts/figuras_topologia_cenarios.py`](../../scripts/figuras_topologia_cenarios.py) a partir do [`catalog.json`](../../simulations/ns3/conflicts/catalog.json): posições de `--gnbs` e `--ueGroups`, propostas do catálogo, setas de handover e um círculo vermelho na célula que uma xApp quer desligar. Não contêm medidas.

| Arquivo | Conteúdo |
| :-- | :-- |
| [`topologias_fase2_s9_s15_g1_g2_claro.png`](02_cenarios_e_topologias/topologias_fase2_s9_s15_g1_g2_claro.png) | S9 a S15, G1 e G2 lado a lado |
| `s9_topologia_fase2_claro.png` … `s15_…`, `g1_…`, `g2_topologia_fase2_claro.png` | um cenário por figura |
| [`manifesto_proveniencia.json`](02_cenarios_e_topologias/manifesto_proveniencia.json) | fontes e SHA-256 |

**Ilustrações (2026-12-04).** [`ilustracoes/`](02_cenarios_e_topologias/ilustracoes/) e [`descricoes_para_ilustracao.md`](02_cenarios_e_topologias/descricoes_para_ilustracao.md) são desenhos fora de escala, gerados por [`scripts/ilustracoes_cenarios.py`](../../scripts/ilustracoes_cenarios.py). As de S0 a S8 mostram as propostas do **catálogo**, em malha aberta; não descrevem o que as xApps pedem no RIC real.

## Gráficos de resultados antigos — não são evidência

Os gráficos abaixo foram gerados antes de novembro de 2026 a partir de `experiments/results/canonical_simulation_master.csv`, da campanha `S1_B0..B6_seed1001..1030` (produzida com `numpy.random`) ou de demonstrações cujo E2 era texto fixo. **Não os use em publicações.**

- `fig_01_*.png` a `fig_40_*.png` (raiz desta pasta) e as cópias em `01_modelos_analiticos_e_conceituais/`
- `02_cenarios_e_topologias/comparacao_multissemente_b0_b3.*` e `pareamento_b1_b3.*`
- o manifesto `figures_manifest.json`, que os descreve como derivados de execuções reais (o `02_cenarios_e_topologias/manifesto_proveniencia.json` antigo foi substituído em 2026-12-04 pelo das topologias novas)

Gráficos de resultados válidos devem ser gerados a partir das execuções `experiments/runs/nr_*` (via [`analyze_conflict_runs.py`](../../scripts/certification/analyze_conflict_runs.py)) e citar os `run_id` usados.
