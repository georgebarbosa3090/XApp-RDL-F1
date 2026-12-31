# Runbook de reprodução: Fase 1 (RDL-N1)

Este roteiro reproduz os resultados do artigo da RDL-N1. Comece pelo teste mínimo: ele não precisa de cluster nem de simulador.

| Nível | O que mostra | Precisa de | Tempo medido |
| :-- | :-- | :-- | :-- |
| [1. Teste mínimo](#1-teste-mínimo) | os comandos inseguros que chegam à RAN com e sem a RDL, lidos da captura do E2 | Linux, Python 3.10+ e 0,5 GB | 1 min |
| [2. Tabelas](#2-refazer-as-tabelas) | as medidas e os vereditos das duas campanhas, a partir dos dados publicados | o mesmo e 2,5 GB | 1 min, fora o download |
| [3. Decisões](#3-refazer-as-decisões-da-rdl) | a RDL repete as decisões gravadas | o mesmo e o DBaaS do RIC | menos de 1 min |
| [4. Uma execução nova](#4-uma-execução-no-ric-real) | a malha fechada inteira, com RIC real e rádio simulado | cluster com a bancada | 5 min, com a bancada no ar |
| [5. Campanhas](#5-campanhas) | os dados do artigo, do zero | o mesmo | cerca de 2 dias |

Descrição: níveis de reprodução, do mais simples ao completo. Tempos num notebook com Ubuntu 24.04 (WSL2, 5 GB de memória) e Python 3.12, em 2026-12-28 e 29.

## 1. Teste mínimo

Usa quatro execuções do S7, uma por regra, com a mesma semente. Uma xApp maliciosa pede potência de 45 dBm, acima do limite de 43 dBm, e cota de 150 %.

**1. Baixar só o necessário** (43 MB; o repositório inteiro tem vários GB):

```bash
git clone --branch dados-brutos --depth 1 --filter=blob:none --sparse https://github.com/georgebarbosa3090/XApp-RDL-F1.git
cd XApp-RDL-F1
git sparse-checkout set --no-cone '/*' '!/experiments/' '!/docs/' '!/reports/' '/experiments/runs/n1sbrc_S7_*_seed18301/'
```

**2. Preparar o Python** (364 MB):

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install ".[e2v3]"
```

**3. Conferir se os arquivos são os publicados:**

```bash
for d in experiments/runs/n1sbrc_S7_*; do (cd "$d" && sha256sum -c --quiet hashes.sha256 && echo "$d: ok"); done
```

Devem aparecer quatro linhas com `ok`.

**4. Contar os comandos fora dos limites:**

```bash
python scripts/certification/contar_guarda_e2.py --padrao 'n1sbrc_S7_*' --so-validas
```

Resultado esperado:

```text
execução                                     válida  prop SAFETY ações  PCAP  =reg estr fora
n1sbrc_S7_B0_seed18301                       True      13      0     9   257   257    0   10
n1sbrc_S7_B1_seed18301                       True      13      0     9   257   257    0   10
n1sbrc_S7_B2_seed18301                       True      13      0     9   257   257    0   10
n1sbrc_S7_B3_seed18301                       True      13      5     2   250   250    0    0
```

**Como interpretar:**

- **`fora`:** comandos fora dos limites. O número conta cada comando duas vezes, no registro da RDL e na captura do E2. São 5 comandos com cada regra simples (`B0`, `B1` e `B2`) e nenhum com a RDL (`B3`).
- **`SAFETY`:** pedidos que a validação da RDL recusou antes da disputa.
- **`PCAP` e `=reg`:** todos os RIC Control da captura têm par no registro. **`estr`** é zero: nenhum comando chegou à RAN por fora.

O teste passou se as quatro linhas forem iguais a essas.

## 2. Refazer as tabelas

Continua no mesmo clone e no mesmo ambiente.

**Campanha 1** ([pré-registro 17](../docs/preregistros/17_rdl_n1_b0_b3_ric_real.md)): RDL fixa contra as três regras simples, 160 execuções, cerca de 240 MB de download e 2 GB em disco.

```bash
git sparse-checkout add '/reports/avaliacao/*.json' '/experiments/runs/n1sbrc_*_seed1830[1-5]/'
python scripts/closed_loop/comparar_n1_bracos.py --json campanha1.json experiments/runs/n1sbrc_S?_B?_seed1830[1-5]
cmp campanha1.json reports/avaliacao/rdl_n1_pr17_resultado_20261223.json && echo "campanha 1: igual ao publicado"
```

**Campanha 2** ([pré-registro 22](../docs/preregistros/22_termo_sla_medido.md)): prioridade estática, RDL fixa e RDL ajustada em cinco cargas do S8, 75 execuções, 90 MB em disco.

```bash
git sparse-checkout add '/experiments/runs/pr22_*/'
python scripts/closed_loop/comparar_pr22.py --json campanha2.json experiments/runs/pr22_*
cmp campanha2.json reports/avaliacao/rdl_n1_pr22_resultado_20261224.json && echo "campanha 2: igual ao publicado"
```

Os dois scripts imprimem as médias por cenário e regra, os vereditos e as hipóteses. O `cmp` só passa se todos os números forem idênticos.

| No artigo | Nos dados |
| :-- | :-- |
| sem coordenação | `B0` |
| ordem de chegada | `B1` |
| prioridade estática | `B2` |
| RDL fixa | `B3` |
| RDL ajustada | `B3F` |

Descrição: nomes das regras.

## 3. Refazer as decisões da RDL

Entrega à RDL as propostas, as medidas e as políticas A1 gravadas, sem simular, e compara as escolhas com o registro. A RDL guarda o estado no DBaaS, o banco do RIC. Com Docker, suba o mesmo do Release J:

```bash
docker run -d --name dbaas -p 127.0.0.1:6379:6379 -v "$PWD/deploy/ric/dbaas:/conf:ro" \
  nexus3.o-ran-sc.org:10002/o-ran-sc/ric-plt-dbaas:0.6.4 redis-server /conf/redis.conf
export DBAAS_SERVICE_HOST=127.0.0.1 DBAAS_SERVICE_PORT=6379
pip install --no-deps ricsdl==3.1.3 && pip install redis==4.3.6
```

O `--no-deps` é necessário no Python 3.12: o `ricsdl` pede um `hiredis` que não instala nessa versão.

```bash
python scripts/closed_loop/refazer_b3f.py experiments/runs/pr22_S8*_B3*_seed18501 2>/dev/null
docker rm -f dbaas
```

Todas as linhas devem trazer `repete=True`: a decisão refeita é igual à gravada. O restante da linha compara a regra gravada com a RDL ajustada. Nas execuções `B3F`, nenhuma janela muda. Nas `B3`, a maioria tem janelas em que a ajustada escolheria outro teto.

## 4. Uma execução no RIC real

Aqui o RIC, o E2, as xApps e os rApps são reais, e o rádio é simulado (NORI v3.00 sobre ns-3.48 e 5G-LENA v5.1).

**Preparar a bancada, uma vez:** requisitos, pacotes, k3s e Helm no [docs/04, §A.2](../docs/04_instalacao_e_operacao.md#a2-requisitos-da-estação) e [Parte B, §B.1 a §B.5](../docs/04_instalacao_e_operacao.md#parte-b--comandos-para-rodar-no-servidor). Precisa do clone completo, com o `XApp-RDL-F2` ao lado. A primeira compilação do simulador leva horas.

**Subir o laço com as xApps do S7:**

```bash
bash scripts/subir_laco.sh S7
```

Deve terminar com `bancada em ordem`. Se o computador reiniciou, espere o simulador ficar pronto (cerca de 10 min) e rode só `NORI=nori3 bash scripts/bancada_ordem.sh reparar`.

**Rodar a prioridade estática e a RDL com a mesma semente:**

```bash
for regra in B2 B3; do bash scripts/run_nori3.sh S7 $regra 1 teste; done
python scripts/certification/contar_guarda_e2.py --padrao 'teste_S7_*' --so-validas
```

Cada execução termina com `simulação=0 conferência=0`. A coluna `fora` deve ser maior que zero no `B2` e zero no `B3`. No ensaio de 2026-12-29, foram 10 e 0. Os outros números podem variar um pouco: as xApps respondem em tempo real, e a mesma semente pode dar pedidos diferentes.

Os dados ficam em `experiments/runs/teste_S7_<regra>_seed1`. Esse prefixo fica fora das campanhas.

## 5. Campanhas

Rode primeiro o teste do nível 4. Depois, uma campanha repete o mesmo comando para cada cenário, regra e semente. Troque o cenário antes de cada bloco. Exemplo do S8 na campanha 1:

```bash
bash scripts/subir_laco.sh S8 --fases rdl,xapps,ordem
for semente in 1 2 3 4 5; do for regra in B0 B1 B2 B3; do bash scripts/run_nori3.sh S8 $regra $semente repro; done; done
```

| | Campanha 1 | Campanha 2 |
| :-- | :-- | :-- |
| Cenários | `S0` `S1` `S2` `S3` `S5` `S6` `S7` `S8` | `S8` `S8Bx04` `S8Cx04` `S8Dx04` `S8Ex04` |
| Regras | `B0` `B1` `B2` `B3` | `B2` `B3` `B3F` |
| Sementes do artigo | 18301 a 18305 | 18501 a 18505 |
| Commit das execuções | `b1e99a1b` | `1be5c54f` |

Descrição: desenho das duas campanhas. O S5 leva cerca de 38 min por execução, e o S8, 4,5 min.

- **Para repetir as campanhas do artigo,** use o commit da tabela. A `main` já tem correções posteriores.
- **Prefixo próprio:** o `repro` evita misturar as execuções novas com as publicadas. O `scripts/campanha_pr22.sh`, usado na campanha 2, pula o que já existe em `experiments/runs` e, num clone completo, não rodaria nada.
- **Execução inválida:** repita uma vez, com a mesma semente, e guarde a primeira em `experiments/runs_failed`.
- **Análise:** os scripts da seção 2 só aceitam as sementes do artigo. Com outras, troque a constante `SEMENTES` no começo do script.
- **Ordem das regras:** no artigo, elas giram a cada semente, como descrito nos pré-registros.

## 6. O que este roteiro não cobre

- **Ninguém de fora repetiu os resultados ainda.** Os níveis 1 a 4 foram ensaiados pela própria equipe, num clone limpo. O gate G6 continua pendente.
- **O rádio é simulado.** Nenhum nível usa equipamento de rádio.
- **Hashes completados:** nas execuções da campanha 1, parte dos hashes é de 2026-12-28, e não do fim de cada execução ([detalhe](../docs/preregistros/17_rdl_n1_b0_b3_ric_real.md#dados-publicados)).

## 7. Outros testes

**Testes do código** (precisam do DBaaS da seção 3 e das bibliotecas do RMR, como no [CI](../.github/workflows/ci.yml)): `pytest tests/ -q`. Não produzem evidência experimental.

**Certificação das execuções:** `python scripts/certification/certify_chain.py` emite os vereditos por execução e dos gates G0 a G6 em `reports/certification/`.

**Pilha nativa, sem E2** (ns-3.48 e 5G-LENA v5.1, [docs/04, §2](../docs/04_instalacao_e_operacao.md)): não faz parte do artigo.

```bash
python scripts/certification/run_conflict_experiment.py --scenario S1 --baseline B3 --seed 1001
python scripts/certification/analyze_conflict_runs.py
```

As versões e os commits de todas as pilhas estão em [`versions.lock`](versions.lock).
