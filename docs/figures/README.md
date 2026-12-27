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

## Topologias de cenários

`02_cenarios_e_topologias/` contém as topologias dos cenários, em tema claro, geradas em 2026-12-04 por [`scripts/figuras_topologia_cenarios.py`](../../scripts/figuras_topologia_cenarios.py) a partir da configuração do projeto. Elas substituem as ilustrações antigas, que tinham numeração e temas trocados (o "S2" mostrava o conflito de energia do S3, com gNBs fora das coordenadas do código) e cenas sem relação com a simulação (aviões, drones e xApps que não existem no projeto).

- **gNBs:** coordenadas e alturas do código (`simulations/ns3/scenario_rdl_*.cc` para S0–S7; `--gnbs` do [`catalog.json`](../../simulations/ns3/conflicts/catalog.json) para S9–S15, G1 e G2; `nori-rc-slicing-demo.cc` para o S8).
- **UEs:** a região onde o ns-3 os posiciona (caixa, disco ou anel), com quantidade e carga. Nenhum ponto é sorteado; no S8 os dois UEs têm posição fixa (20 m e 40 m).
- **Propostas:** as do catálogo, com setas de handover e um círculo vermelho na célula que uma xApp quer desligar. Em S0–S8, o rodapé traz o Control que o NORI aplicou na campanha de 2/12 (`docs/apresentacao_v5/dados/resumo.json`).
- Ilustram a configuração; não contêm medidas.

| Arquivo | Conteúdo |
| :-- | :-- |
| [`topologias_s0_s8_claro.png`](02_cenarios_e_topologias/topologias_s0_s8_claro.png) | S0–S8 lado a lado: os cenários da campanha avaliada (RIC Release J, 2/12) |
| `s0_topologia_claro.png` … `s8_topologia_claro.png` | um cenário por figura, com as propostas e o conflito |
| [`topologias_fase2_s9_s15_g1_g2_claro.png`](02_cenarios_e_topologias/topologias_fase2_s9_s15_g1_g2_claro.png) | S9–S15, G1 e G2: cenários de generalização para a Fase 2 (CA-RDL, hoje RDL-N2), fora da campanha S0–S8 |
| `s9_topologia_fase2_claro.png` … `s15_…`, `g1_…`, `g2_topologia_fase2_claro.png` | um cenário da Fase 2 por figura |
| [`manifesto_proveniencia.json`](02_cenarios_e_topologias/manifesto_proveniencia.json) | fontes e SHA-256 das figuras acima |
| [`ilustracoes/ilustracoes_s0_s8.png`](02_cenarios_e_topologias/ilustracoes/ilustracoes_s0_s8.png), [`ilustracoes/ilustracoes_fase2.png`](02_cenarios_e_topologias/ilustracoes/ilustracoes_fase2.png) e `ilustracoes/<cenário>_ilustracao.png` | ilustrações para entendimento (fora de escala), geradas por [`scripts/ilustracoes_cenarios.py`](../../scripts/ilustracoes_cenarios.py): cena com os nós e UEs da configuração, as propostas do catálogo numeradas e a decisão do motor da RDL-N1 rodado sobre o catálogo (B3 com EEVS aditivo; S8 pelo `decide_catalog` do NORI). Os UEs ficam em posições fixas dentro da área configurada, sem sorteio. Fontes e SHA-256 em `ilustracoes/manifesto_ilustracoes.json` |
| [`descricoes_para_ilustracao.md`](02_cenarios_e_topologias/descricoes_para_ilustracao.md) | descrição e prompt de cada cenário para gerar ilustrações fiéis à configuração (as ilustrações não substituem as topologias) |

Em S0–S7 a topologia é a da pilha nativa (ns-3.48 + 5G-LENA). No NORI, todos os cenários rodam sobre o mesmo programa de 1 gNB e 2 UEs; o que muda é a origem das propostas ([doc 03, seção 4](../03_cenarios_e_conflitos.md#4-cenários-na-bancada-nori-porte-de-s0s8-com-e2-real)).

## Gráficos de resultados antigos — não são evidência

Os gráficos abaixo foram gerados antes de novembro de 2026 a partir de `experiments/results/canonical_simulation_master.csv`, da campanha `S1_B0..B6_seed1001..1030` (produzida com `numpy.random`) ou de demonstrações cujo E2 era texto fixo. **Não os use em publicações.**

- `fig_01_*.png` a `fig_40_*.png` (raiz desta pasta) e as cópias em `01_modelos_analiticos_e_conceituais/`
- `02_cenarios_e_topologias/comparacao_multissemente_b0_b3.*` e `pareamento_b1_b3.*`
- o manifesto `figures_manifest.json`, que os descreve como derivados de execuções reais (o `02_cenarios_e_topologias/manifesto_proveniencia.json` antigo foi substituído em 2026-12-04 pelo das topologias novas)

Gráficos de resultados válidos devem ser gerados a partir das execuções `experiments/runs/nr_*` (via [`analyze_conflict_runs.py`](../../scripts/certification/analyze_conflict_runs.py)) e citar os `run_id` usados.
