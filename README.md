# xApp RDL — Fase 1 (RDL-N1)

A RDL (*Resource Decision Layer*) é uma camada de governança para o Near-RT RIC (O-RAN). Ela recebe as propostas de controle de várias xApps, detecta os conflitos entre elas e decide quais ações chegam à RAN.

| Nível | Como decide | Repositório |
| :-- | :-- | :-- |
| **RDL-N1** (Fase 1) | regras e políticas: Safety Guard, TVS/EEVS, Refinement, políticas A1 | este |
| **RDL-N2** (Fase 2) | política aprendida com restrição (MAPPO), com a RDL-N1 como reserva | [XApp-RDL-F2](https://github.com/georgebarbosa3090/XApp-RDL-F2) |

Mestrado PPGCOMP/UFPA. Autor: George Alexandro Ferreira Barbosa. Orientador: Prof. Dr. André Riker.

## Estado (2026-12-23)

| Item | Situação |
| :-- | :-- |
| RDL-N1 no RIC real contra B0, B1 e B2 (S0–S3 e S5–S8, 160 execuções) | concluída em 2026-12-20: ganho de segurança e de registro, não de desempenho ([docs/06 §5.10](docs/06_metodologia_e_resultados.md)) |
| Pipeline da RDL-N1 | implementado; 620 testes no CI, contra o SDL real do RIC |
| RDL-N2 no laço (braço N12) | integrada; hoje decide só disputa direta de teto de PRB ([Fase 2](https://github.com/georgebarbosa3090/XApp-RDL-F2)) |
| E2 real com NORI (KPM, RIC Control E2SM-RC com ACK) | verificado; Near-RT RIC O-RAN SC Release J ([docs/01, Parte B](docs/01_componentes_e_fluxos.md#parte-b--ric-real-em-todas-as-simulações-e-demonstrações), [docs/09, Parte A](docs/09_bancada_nori.md#parte-a--relatório-técnico-dos-patches-do-nori-ns-342--5g-lena--e2sim)) |
| GreenRAN e modelo de energia | implementados em testes ou em ramo separado; sem RAN real ([docs/10](docs/10_testbed_greenran_energia_fatiamento.md), [docs/10, Parte A](docs/10_testbed_greenran_energia_fatiamento.md#parte-a--modelo-de-energia-instrumentação-no-ns-3-modelo-de-potência-da-estação-base-e-métrica-por-cenário)) |
| Afirmações científicas C1–C6 | `NOT_VERIFIED` ([`specs/claims.yaml`](specs/claims.yaml)) |

Gates de evidência ([docs/07](docs/07_certificacao_e_achados.md)): **G0, G1, G3, G4 e G5 pendentes de nova certificação**, no NORI v3.00 com xApps reais; G2 só em testes locais; G6 (reprodução por terceiros) não certificado.

Correções da arbitragem (2026-12-26, `70986bc4`): entre propostas da mesma xApp para o mesmo alvo, vale a mais recente, e o valor em vigor continua na disputa ([docs/07](docs/07_certificacao_e_achados.md), achados 117 e 118; algoritmo em [docs/02](docs/02_modelo_de_decisao_h_rdl.md), §4). Ainda não estão no cluster: a campanha do pré-registro 26 usa a versão anterior.

## Como a RDL-N1 decide

```mermaid
flowchart LR
    X["xApps"] -->|propostas| W["Janela de 200 ms"]
    W --> S["Safety Guard"]
    S --> P["Percepção:<br/>conflitos por alvo"]
    P --> T["TVS: 1 vencedor<br/>por alvo"]
    T --> V["EEVS: conflitos<br/>indiretos"]
    V --> R["Refinement:<br/>limites e histerese"]
    R --> E["RIC Control<br/>E2SM-RC"]
    E --> RAN["Nó E2"]
    RAN -->|"KPM"| P
```

Cada proposta insegura é descartada sozinha. Depois disso, o TVS escolhe um vencedor por alvo (nó, parâmetro), e o EEVS resolve os conflitos indiretos e entre células. Detalhes no [docs/02](docs/02_modelo_de_decisao_h_rdl.md).

## Como é avaliada

| Pilha | Versões | Para quê |
| :-- | :-- | :-- |
| Nativa | ns-3.48 + 5G-LENA v5.1 | S0–S7, S9–S15, G1 e G2, em malha aberta ou fechada; RIC real só para o SDL |
| NORI | ns-3.42 + 5G-LENA + NORI (E2AP v3.01) | S8 com E2 real até o Near-RT RIC |

Baselines: **B0** sem coordenação, **B1** FIFO, **B2** prioridade estática e **B3** RDL-N1. Na malha fechada há também **N12** (RDL-N1 com a RDL-N2) , **N12G** (N12 sem o critério do grafo) e **N12R**, **N12RM** e **N12M** (teto de PRB decidido pela regra fixa, pela regra com medidas ou pelo modelo; o N12 usa a regra desde 2026-12-17). Metodologia no [docs/06](docs/06_metodologia_e_resultados.md).

## Início rápido

Pré-requisitos: Python 3.10+, [`uv`](https://docs.astral.sh/uv/) e WSL2/Ubuntu com ns-3.48 + 5G-LENA v5.1 compilados. Os testes exigem o DBaaS do RIC. Instalação completa no [docs/04](docs/04_instalacao_e_operacao.md); para subir o laço inteiro, com a RDL-N1, a RDL-N2 e os rApps RO e GO, `bash scripts/subir_laco.sh <cenário>` ([§7.7](docs/04_instalacao_e_operacao.md#77-projeto-completo-no-laço-de-governança-rdl-n1--rdl-n2-rapps-ro-e-go)).

```bash
uv sync --extra test && uv run pytest -q
python scripts/certification/run_conflict_experiment.py --scenario S1 --baseline B3 --seed 1001
python scripts/certification/certify_chain.py
```

**Reproduzir os resultados do artigo da RDL-N1:** o [runbook](reproducibility/runbook.md) começa por um teste mínimo de cerca de 1 min, sem cluster nem simulador.

## Onde está cada coisa

| Caminho | Conteúdo |
| :-- | :-- |
| `src/` | xApp RDL: decisão (`core/`), E2 (`e2/`), RMR, SubMgr e SDL (`infrastructure/`) |
| `scripts/` | experimentos, campanhas, malha fechada e certificação |
| `simulations/ns3/` | cenários ns-3 e catálogo de conflitos |
| [`experiments/`](experiments/README.md) | dados brutos e resultados das execuções, no ramo [`dados-brutos`](https://github.com/georgebarbosa3090/XApp-RDL-F1/tree/dados-brutos/experiments) |
| `reports/` | relatórios gerados: certificados e análises |
| `deploy/` | Helm e Kubernetes |
| `docs/` | documentação: **comece pelo [índice](docs/README.md)** |

## Licença

Apache License 2.0 ([`LICENSE`](LICENSE)). Autoria e código de terceiros em [`AUTHORS.md`](AUTHORS.md).
