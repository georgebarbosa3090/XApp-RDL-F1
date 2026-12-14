# 24 — Conferência do mapa de artigos para o SBRC 2027

Conferência, feita em 2026-12-14, de uma conversa externa que mapeou artigos e o plano de publicação no SBRC 2027. A conversa foi comparada com o estado do projeto (código, docs, pré-registros e execuções) e com as bases bibliográficas (API do Crossref e do arXiv). Abaixo está o que estava errado ou incompleto e a correção.

## 1. Estado do projeto

| Afirmação da conversa | Correção | Fonte |
| :-- | :-- | :-- |
| G5 pendente | **G5 certificado em 2026-11-09**: S8, 30 pares B0–B3, E2 real, RIC Release I. Falta repetir na Release J. | [07](07_certificacao_e_achados.md), [pré-registro 07](preregistros/07_campanha_g5_s8.md) |
| Falta mostrar que o grafo de conhecimento influencia a decisão | O grafo influencia em dois pontos: o **roteamento da N12**, em que um conflito recorrente no mesmo alvo dentro de 5 s vai para a RDL-N2, e a **supervisão sob demanda**, que verifica conflitos recentes no alvo. A detecção de conflitos indiretos **não** usa o grafo: usa a tabela parâmetro → KPIs da percepção. O que faltava era uma ablação. Ela existe agora como o braço `N12G` do orquestrador (N12 sem o critério do grafo), incluído no [pré-registro 11](preregistros/11_campanha_malha_fechada_s0_s15.md). | `src/rdl_xapp.py` (supervisão), `cardl/hierarchy.py` da Fase 2, `scripts/closed_loop/orchestrator.py` |
| Rollback e tratamento de falhas a implementar | Já implementados e testados: prazo de 5 s para o ACK, rollback e RIC Control Failure. Falta uma campanha de falhas com E2 real. | `src/rdl_xapp.py`, testes de unidade |
| "Trava de 1000 ms no relógio de parede; 23 Controls com até 1 s simulado" | **Corrigido em 2026-12-14.** Na kpm-probe, o refinamento agora conta o tempo da RAN em períodos de reporte do KPM (`src/closed_loop/ran_clock.py`), e não o relógio do pod. Na campanha de 2/12, 22 dos 213 intervalos ficaram abaixo de 1000 ms simulados (837–997 ms) e 41 ficaram a ±50 ms de 1000 ms. A pilha nativa já usava o relógio simulado. | [relatório da apresentação v5](apresentacao_v5/), `tests/unit/test_ran_clock.py` |
| README: a xApp com E2 real não trata o RMR 20010 | Desatualizado. Na Release J, em 27/11, o caminho rApp → A1-PMS → A1 Mediator (`ENFORCED`) → RMR 20010 → kpm-probe foi verificado. README e [07](07_certificacao_e_achados.md) corrigidos. | [17 §3](17_ric_real_em_todas_simulacoes.md) |

**Fase 2: pontos que a conversa omitiu**

- **Contrapartida do MAPPO:** na validação, o MAPPO selecionado supera o B3 em recompensa, à custa da satisfação do eMBB.
- **Ambiente do treino:** o ambiente calibrado tem `publication_eligible: false`.
- **Rodada N12:** a rodada N12 anterior a esta conferência rodou no S5 nativo, não no NORI.
- **Retreino com o SDL real:** o MAPPO foi retreinado em 2026-12-14 com o SDL real. As sementes 101–103 rodaram com 2000 episódios cada, e a semente 101 foi selecionada (Fase 2, `experiments/training_20261214`).

## 2. Artigos

Todos os DOIs e identificadores do arXiv citados existem, com título e autores conferidos. Os erros encontrados são de atribuição:

| Item | Erro na conversa | Correto |
| :-- | :-- | :-- |
| PACIFISTA | autoria de Giannopoulos | Brach del Prever, D'Oro, Bonati *et al.*, IEEE TMC 2025, doi:10.1109/tmc.2025.3570632 |
| xDevSM | 2026 | 2024 (MobiCom), doi:10.1145/3636534.3697325 |
| "Detecção de Colisões… mMTC" | trabalho do CTD/SBRC 2026 | encontrado como tese da Unicamp de 2025, doi:10.47749/t/unicamp.2025.1506329; a versão do CTD não foi confirmada |
| survey da OJCOMS | sem autores | Almeida, Abinader, Silvestre, Huff |

Os números citados dos resumos (3,2×, 64 %, 67 %, 30 %) não foram conferidos no texto integral.

## 3. SBRC 2027 (trilha principal)

Conferido em sbrc.sbc.org.br/2027/trilha-principal:

- **Local e data:** Foz do Iguaçu, de 17 a 21 de maio de 2027, presencial.
- **Prazos:** registro do artigo até 11/01/2027; submissão até 18/01/2027; resultado em 15/03; versão final em 26/03.
- **Formato:** 14 páginas com referências, no modelo da SBC, pelo JEMS 3, em português ou inglês.
- **Artefatos:** há comitê de avaliação de artefatos (CTA).
