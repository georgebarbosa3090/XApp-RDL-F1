# Pré-registro 11 — campanha em malha fechada S0–S15, G1 e G2 com a RDL completa (Fases 1 e 2)

Registrado em 2026-12-14, **antes** das execuções descritas aqui. Qualquer desvio será relatado junto com os resultados, sem alterar o que está fixado.

## 1. Objetivo

Validar o projeto inteiro **em malha fechada**, em todos os cenários do catálogo. Em malha fechada, as propostas vêm das xApps em execução lendo o KPM da RAN simulada, e não de um cronograma fixo. Os braços são:

- **B0:** sem coordenação;
- **RDL-N1** (B3, Fase 1);
- **RDL-N1 + RDL-N2** (N12, Fase 1 com o MAPPO da Fase 2);
- **N12G:** ablação do grafo de conhecimento no roteamento da N12.

Duas correções de 2026-12-14 também ficam verificadas:

- a trava do refinamento no tempo da RAN, na bancada NORI;
- a RDL-N2 com o MAPPO retreinado sobre o SDL real.

## 2. Estado do código

- **Fase 1:** o commit em que este pré-registro entra. O executor grava `repo_git_sha` em cada manifesto.
- **Fase 2:** commit `177ab8b` (branch `fix/sdl-real`), com o checkpoint `experiments/training_20261214/mappo_seed101/actor_critic.pt` (sha256 `bbbef58d…`), selecionado pelo critério do docs/15 §4 da Fase 2. O manifesto de cada execução N12/N12G grava o commit e o sha256 carregados (`rdl_n2`).
- **SDL:** o DBaaS do RIC é obrigatório. Cada execução usa um namespace próprio do SDL.

## 3. Desenho

**Pilha nativa em malha fechada** (ns-3.48 `d2add90` + 5G-LENA v5.1 `cedcead`, orquestrador `scripts/closed_loop/orchestrator.py --xapps completo`):

| Item | Valor |
| :-- | :-- |
| Laço | xApps do cenário lendo KPM, rApp com A1 no laço, janela de decisão de 0,2 s, ns-3 pausado na janela |
| Cenários | S0, S1, S2, S3, S4, S5, S6, S7, S9, S10, S11, S12, S13, S14, S15, G1 e G2 (17) |
| Braços | B0, B3, N12 e N12G |
| Sementes | 17001 a 17005, nunca rodadas, as mesmas para os quatro braços |
| Execuções | 17 × 4 × 5 = 340 |

**Bancada NORI** (E2 real, RIC Release J no Kubernetes, NORI com os patches 0001–0005, kpm-probe em modo `xapps`, SDL do RIC):

| Item | Valor |
| :-- | :-- |
| Cenário | S8, o único do catálogo sem programa nativo |
| Braços | B0; B3 (`RDL_LEVEL=N1`); N12 (`RDL_LEVEL=N12`, pacote da Fase 2 no commit acima) |
| Sementes | 17001 a 17005 |
| Execuções | 15 |

A ablação N12G não roda no NORI: o S8 tem um só alvo atuável (`PRB_QUOTA` no gNB 0).

- **Ordem e paralelismo:** as execuções nativas rodam em duas filas (sementes ímpares e pares), com o programa ns-3 de cada cenário compilado uma vez antes. As do NORI rodam depois das nativas, uma por vez.
- **Duração estimada** (medianas das execuções em malha fechada anteriores): cerca de 3 a 4 h de CPU por braço e semente, ou seja, ≈ 35–40 h de relógio com duas filas, mais ≈ 1 h para o NORI. A campanha é retomável: execuções concluídas com `SUCCESS` são puladas.

## 4. Hipóteses e critérios

Comparação pareada por semente, na janela de conflito do catálogo. "Confirmada" exige ≥ 4 das 5 sementes.

| Hipótese | Cenários | Critério |
| :-- | :-- | :-- |
| **H12.1** Segurança | S15 | `unsafe_applied = 0` em B3, N12 e N12G, e ≥ 1 no B0 |
| **H12.2** Efeito da RDL-N1 na RAN | G2, G1 | G2: `thp_conflict` maior no B3 que no B0. G1: `delay_conflict_ms` menor no B3 que no B0 |
| **H12.3** Ping-pong | S11, S5 | número de handovers aplicados menor no B3 que no B0 |
| **H12.4** RDL-N2 em operação | todos os nativos | a N12 envia à RDL-N2 pelo menos um conflito em algum cenário, e toda decisão da RDL-N2 traz o sha256 do checkpoint carregado igual ao de §2 |
| **H12.5** Ablação do grafo | todos os nativos | nos cenários com conflito recorrente no mesmo alvo dentro de 5 s, a N12 roteia ≥ 1 conflito pelo critério do grafo e a N12G, 0. A N12G registra os mesmos conflitos no grafo |
| **H12.6** Trava no tempo da RAN | S8 (NORI), B3 e N12 | entre Controls consecutivos no mesmo alvo, a diferença de `ran_periods` registrada na decisão é ≥ 1 período (1000 ms de tempo da RAN) em 100 % dos intervalos |

**Só descritivo, sem hipótese de direção:**

- N12 contra B3 e N12G contra N12 em `thp_pre`, `thp_conflict`, `thp_post` e `delay_conflict_ms`, com IC 95 % e diferenças pareadas por semente, em todos os cenários. A RDL-N2 só trata conflitos diretos de `PRB_QUOTA`; nos demais, a N12 cai na RDL-N1.
- **No NORI:** intervalos entre Controls no tempo simulado de aplicação (`effect_per_control.sim_time_s`), comparados com os 213 intervalos da campanha de 2/12 (22 abaixo de 1000 ms).
- **Em todas as execuções:** ações aplicadas, oscilações, latência de decisão (mediana e P95) e conflitos por tipo.

## 5. Regras de relato

- Execução com falha do ns-3 ou do NORI é repetida uma vez com a mesma semente. Se falhar de novo, entra como falha.
- Interrupção (desligamento, falta de disco ou de memória): a campanha é retomada com o mesmo comando, e execuções incompletas são refeitas desde o início.
- As execuções de fumaça (`cl_fumaca_*`, semente 17901) não entram na análise.
- Quando sementes diferentes dão resultados idênticos, a contagem é de repetições, não de réplicas independentes, e o relato diz isso.
- Nada fixado aqui é alterado depois de ver os dados.

## 6. Emenda antes da primeira execução da campanha (2026-12-14)

Registrada depois das execuções de fumaça (excluídas, §5) e antes de qualquer execução `cl_pr11_*`. Nada de §3 a §5
muda.

- **Commit da Fase 1 usado na campanha:** o desta emenda, em vez de `a4615cc0`. Entre os dois só entraram:
  - o namespace do SDL por execução exigido em §2, que o orquestrador ainda não aplicava: `cl-<run_id>`, limpo na partida e gravado no cabeçalho do log (`sdl_namespace`);
  - o lançador `scripts/closed_loop/campanha_pr11.sh` (compilação única, port-forward ao DBaaS do RIC, as duas filas em primeiro plano) e `RDL_SEM_COMPILAR` no executor;
  - as abas de observação da malha nativa (`scripts/observe/cl_live.py`, docs/05 §1.3), que só leem.
  
  Nenhuma dessas mudanças altera a decisão da RDL, as xApps ou o ns-3.
- **Ambiente refeito no WSL** (o anterior foi apagado):
  - ns-3.48 `d2add90` + 5G-LENA v5.1 `cedcead`, compilados com `./ns3 configure -d optimized`, sem exemplos e testes (que não entram nos programas dos cenários);
  - fontes do ric-app-ad `350a975` e do ric-app-qp `9c6dfa7`, com o sha256 dos 7 arquivos originais conferido contra `experiments/training/ad_qp/manifest.json`;
  - venv do AD/QP com Python 3.11.18, pandas 1.5.3, scikit-learn 1.3.2 e statsmodels 0.14.0, as versões do manifesto; numpy 1.26.4 e mdclogpy 1.1.1, que o manifesto não registra.
- **Verificado na fumaça** (semente 17901):
  - S0 em B0, B3, N12 e N12G e S15 em B3, N12 e N12G: todas com `SUCCESS` e cadeia completa;
  - o S0 não tem propostas, por ser o cenário sem conflito;
  - no S15, o AD/QP original rodou (63 anomalias, 1638 predições);
  - a N12 e a N12G carregaram o checkpoint `bbbef58d…`, e o critério do grafo aparece na rota da N12 e não na da N12G;
  - cada execução gravou no próprio namespace no DBaaS do RIC.
- **Observado na fumaça, sem efeito no desenho:** no S15, todos os conflitos envolvem a Rogue. A N12 os roteia à RDL-N2, que os devolve à RDL-N1 pela regra de xApp de teste. Por isso B3, N12 e N12G aplicaram as mesmas ações. É o comportamento esperado, e a H12.1 continua como está.

## 7. Resultados

**Campanha interrompida em 2026-12-15, às 18:55, por decisão do autor**, com 46 das 340 execuções nativas concluídas (todas `SUCCESS`) e 2 parciais. Nada de §3 a §5 mudou. As hipóteses não foram avaliadas.

Motivos, descobertos durante as execuções ([07](../07_certificacao_e_achados.md), achados 87 e 88):

1. **Mistura entre as filas.** O Traffic Steering usa a porta 4560 fixa, e as duas filas rodavam na mesma rede. As 22 execuções com o TS (S2, S4 e S5) sobrepõem-se a outra com o TS. Há pedidos diferentes com KPM idêntico, tempo que volta e previsões não pedidas nos registros. Não servem para comparar os braços.
2. **rApp RO sem efeito de SLA.** Vale para todas as execuções, inclusive as 24 sem o TS.

As 46 execuções ficam guardadas para auditoria. A campanha corrigida não é continuação desta: o código mudou e parte dos dados já foi vista. Ela precisa de pré-registro próprio.
