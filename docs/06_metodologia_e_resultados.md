# 06 — Metodologia e resultados

Resultados do projeto **no RIC real, com xApps em execução**. As seções mantêm a numeração anterior.

## Dados fora do repositório

Em 2026-12-23, por decisão do autor, saíram do GitHub as execuções sem o RIC real (malha aberta e malha nativa) e as execuções no RIC real com propostas do catálogo. Saíram junto os relatórios, os certificados e os pré-registros 01 a 11.

| Ficou | Motivo |
| :-- | :-- |
| `aq_*` em `experiments/runs/` e `experiments/training/` | dados de treino da RDL-N2; não são resultado |
| `nori_S8_*_xapps_*` | xApps reais no RIC real |
| pré-registros 13 a 22 e os resultados deles no RIC real | §4 e §5 |

Descrição: o que ficou e por quê. A cópia completa está com o autor, fora do GitHub, com a lista dos arquivos. O histórico do git também os conserva, até o commit `3cb827fe`.

- **Onde outro documento cita um número dessas execuções,** ele vale como registro do que motivou uma correção, não como evidência conferível aqui.
- **Gates:** G0, G1, G3, G4 e G5 voltaram a pendentes ([07 §3](07_certificacao_e_achados.md#3-gates-de-evidência)).
- **Testes que refazem essas execuções** só rodam com a cópia, indicada em `RDL_ARQUIVO_LOCAL`; sem ela, são pulados com o motivo.

## Sementes e execuções por cenário

Contagem de 2026-12-29, só com execuções no RIC real e no NORI v3.00, em malha fechada. Conta a execução aprovada na conferência de validade. Ficam fora a validação (sementes terminadas em 00), o diagnóstico e a coleta de treino.

### Sementes por cenário e regra

| Cenário | B0 | B1 | B2 | B3 | B3F | Falta |
| :-- | --: | --: | --: | --: | --: | :-- |
| S0 | 5 | 5 | 5 | 5 | 0 | nada previsto |
| S1 | 5 | 5 | 30 | 15 | 15 | nada previsto |
| S2 | 5 | 5 | 5 | 5 | 0 | 25 em B2 e B3F |
| S3 | 5 | 5 | 30 | 10 | 20 | nada previsto |
| S4 | 0 | 0 | 0 | 0 | 0 | 30 em B2 e B3F |
| S5 | 5 | 5 | 5 | 5 | 0 | 25 em B2 e B3F |
| S6 | 5 | 5 | 29 | 10 | 16 | perdidas: 1 no B2 e 4 no B3F |
| S7 | 5 | 5 | 35 | 10 | 25 | nada previsto |
| S8 | 5 | 5 | 15 | 25 | 5 | 25 em B2, B3 e B3F |

Descrição: sementes válidas de cada regra. B0 aplica tudo, B1 atende quem chega primeiro, B2 usa prioridade fixa, B3 é a RDL-N1 e B3F é a RDL-N1 com a regra ajustada à rede. O que falta é a parte do servidor remoto no [pré-registro 26](preregistros/26_regra_ajustada_30_sementes.md), ainda sem resultado recebido. As sementes vêm de campanhas e commits diferentes; cada comparação usa só as que o pré-registro dela define.

- **S4 sem nenhuma semente:** o cenário ficou fora da campanha dos quatro baselines.
- **B0 e B1 param em 5:** só rodaram no [pré-registro 17](preregistros/17_rdl_n1_b0_b3_ric_real.md).

### Variações dos cenários

| Variação | O que muda | B2 | B3 | B3F | Falta |
| :-- | :-- | --: | --: | --: | :-- |
| S8B | URLLC com um terço da carga | 10 | 15 | 5 | 25 por regra |
| S8C | 3 UEs da eMBB no mesmo ponto | 10 | 15 | 5 | 25 por regra |
| S8D | 3 UEs da eMBB em direções diferentes | 10 | 15 | 5 | 25 por regra |
| S8E | 2 UEs da eMBB em direções diferentes | 30 | 30 | 30 | nada previsto |
| S6E, 6 xApps | S6E no degrau 6 | 5 | 5 | 0 | nada previsto |
| S6E, 8 xApps | S6E no degrau 8 | 5 | 5 | 0 | nada previsto |
| S6E, 10 xApps | S6E no degrau 10 | 5 | 5 | 0 | nada previsto |
| S6E, 12 xApps | S6E no degrau 12 | 5 | 5 | 0 | nada previsto |
| S6E, 20 e 30 xApps | cópias das xApps em uso | 0 | 0 | 0 | 5 por degrau, em B2 e B3F |
| S6 sem SRS | sinal de sondagem desligado | 40 | 0 | 40 | nada previsto |
| S2 com canal fixo | canal sorteado uma vez só | 5 | 0 | 5 | nada previsto |
| S3 com canal fixo | canal sorteado uma vez só | 5 | 0 | 5 | nada previsto |

Descrição: sementes válidas de cada variação. Nenhuma delas rodou com B0 nem B1. S6 sem SRS e canal fixo são condições diferentes do simulador, e por isso não se somam à tabela anterior.

**Versões de teste da RDL-N1 e outros cenários:**

| Regra ou xApp | O que muda | Sementes válidas |
| :-- | :-- | :-- |
| B3TR | vazão medida por fatia e retorno antes de 1 s | S1: 10; S3, S6, S7, S8, S8B, S8C e S8D: 5 cada |
| B2V | prioridade fixa com a validação da RDL | S7: 5 |
| B3FR | retorno da potência sem espera | S6 sem SRS: 5 |
| B3FRD | o anterior, também durante a disputa | S6 sem SRS: 5 |
| B3 e B3C | com e sem as regras entre células | G2, S11 e S13: 5 em cada regra |
| B3 repetido | as mesmas 5 sementes, mais duas vezes | S11: 10 execuções |
| `A3Probe` | só a xApp de teste da margem do A3 | S5 e S6E: 10 cada |

Descrição: execuções que respondem a uma pergunta específica e não entram na comparação com os baselines.

### Execuções válidas, sem valor e perdidas

| Pré-registro | Previstas | Tentativas | Válidas | Sem valor | Perdidas | Dados |
| :-- | --: | --: | --: | --: | --: | :-- |
| 13, parte B | 30 | 30 | 30 | 0 | 0 | repositório |
| 17 | 160 | 172 | 160 | 12 | 0 | repositório |
| 18 | 135 | 136 | 135 | 1 | 0 | repositório |
| 19 | 40 | 49 | 40 | 9 | 0 | 6 e 12 xApps no repositório; 8 e 10 no ramo `data/execucoes-notebook` |
| 20 | 10 | 11 | 10 | 1 | 0 | repositório |
| 22 | 75 | 75 | 75 | 0 | 0 | repositório |
| 24 | 20 | 21 | 20 | 1 | 0 | ramo `data/execucoes-notebook` |
| 26, notebook | 225 | 232 | 220 | 12 | 5 | ramo `data/execucoes-notebook` |
| 27 | 60 | 60 | 60 | 0 | 0 | ramo `data/execucoes-notebook` |
| 28 | 15 | 15 | 15 | 0 | 0 | ramo `data/execucoes-notebook` |
| 29 | 20 | 20 | 20 | 0 | 0 | ramo `data/execucoes-notebook` |
| 30, S7 | 15 | 15 | 15 | 0 | 0 | ramo `data/execucoes-notebook` |
| 31, B3FRD | 15 | 17 | 15 | 2 | 0 | ramo `data/execucoes-notebook` |
| **Total** | **820** | **853** | **815** | **38** | **5** | |

Descrição: uma tentativa é uma simulação iniciada, válida ou não. **Sem valor** é a tentativa reprovada na conferência; ela é repetida com a mesma semente. **Perdida** é a semente que ficou sem nenhuma execução válida. A coluna Dados trata das execuções válidas. Os registros 27, 28, 29 e 31 (B3FRD) estão nos ramos `feat/pr27-s6-sem-srs`, `feat/volta-completa`, `feat/pr29-canal-fixo` e `feat/volta-na-disputa`.

**Ainda não executadas ou sem resultado recebido:** 460 do pré-registro 26, no servidor remoto, e 20 do [pré-registro 31](preregistros/31_s6e_20_e_30_xapps.md), com 20 e 30 xApps.

**Fora desta conta:** as campanhas da RDL hierárquica (pré-registros 14, 15, 16 e 23) somam 165 execuções válidas de 165 previstas. As 25 do B3 nos registros 14 e 15 entram nas tabelas de sementes, porque usam a mesma regra.

### Dados brutos das campanhas do notebook

As execuções que só existiam no notebook foram publicadas em 2026-12-30, em `experiments/runs/` e, as tentativas sem valor, em `experiments/runs_failed/`. Cada cenário de uma campanha em curso sobe quando termina.

| Pré-registro | Pastas | Execuções | Tentativas sem valor |
| :-- | :-- | --: | --: |
| 19, 8 e 10 xApps | `pr19_S6Ex08_*` e `pr19_S6Ex10_*` | 21 | 5 |
| 24 | `pr21_*` | 22 | 1 |
| 26, notebook | `pr26_*` em S1, S3, S6, S7 e S8E | 222 | 12 |
| 27 | `pr27_*` | 62 | 1 |
| 28 | `pr28_*` | 16 | 0 |
| 29 | `pr29_*` | 22 | 0 |
| 30, S7 | `pr30_*` | 17 | 0 |
| 31, B3FRD | `pr31_*` | 16 | 2 |
| 32, blocos 30, 28 e 31 | `pr32_S7_*` com sementes 30006 a 30030 e `pr32_S6_*` com B3FR e B3FRD | 128 | 0 |
| 32, bloco 17, em curso | `pr32_*` em S0, S3, S6, S7 e S8 com B0, B1, B2 e B3, menos as sementes 30006 a 30030 | 357 | 9 |

Descrição: execuções aprovadas na conferência de proveniência, com as de validação incluídas; por isso as contagens passam das execuções válidas da tabela anterior.

- **Pastas `pr21_*`:** guardam o número antigo do pré-registro 24.
- **Hashes completados:** os arquivos gravados depois que o executor do ns-3 fecha a lista, como os da pasta `ric/`, foram acrescentados ao `hashes.sha256` na publicação. Nenhuma linha anterior mudou.
- **S6 do bloco 17:** 66 das 70 execuções são válidas. O B3 perdeu as sementes 26001, 26011, 26013 e 26020, as mesmas que o B3F perdeu no pré-registro 26. O 5G-LENA abortou nas duas tentativas de cada uma, por sinais sobrepostos no rádio. A perda não é neutra: só atingiu o B3.
- **Dados antes da análise:** nos pré-registros 26 e 32 (bloco 17), satisfação, reversões e hipóteses seguem fechadas até o fim da parte do servidor remoto.
- **Resultados do pré-registro 32:** os arquivos `reports/avaliacao/rdl_n1_pr32_bloco{30,28,31}_resultado_20261229.json` trazem os números dos três blocos já analisados.

### Por que 38 tentativas ficaram sem valor

| Motivo | Tentativas | Onde | Situação |
| :-- | --: | :-- | :-- |
| O ns-3 simulou até o fim e quebrou ao encerrar | 16 | 17: 8; 19: 4; 31: 2; 24 e 26: 1 cada | achado 110; corrigido em ramo |
| O 5G-LENA abortou no meio, por sinais sobrepostos no rádio depois de handovers | 8 | 26, S6 | sem SRS, nenhuma das 60 abortou |
| A simulação parou na partida ou na primeira janela | 7 | 17: 4; 18, 19 e 26: 1 cada | no 17, no 19 e no 26, falha de rotas ou de assinaturas KPM; no 18, o ns-3 abortou |
| Janela decidida sem o aviso de todas as xApps | 4 | 19: 3, com 12 xApps; 26: 1 | repetidas com sucesso |
| Queda de energia ou suspensão do notebook | 2 | 19 e 26: 1 cada | causa externa |
| A simulação parou à espera da decisão | 1 | 20, S11 | causa não isolada |
| **Total** | **38** | | |

Descrição: motivo gravado em cada tentativa ou no resultado do pré-registro. Os números antes dos dois-pontos são os pré-registros.

**As cinco sementes perdidas são todas do S6, no pré-registro 26:**

- **B3F 26001, 26013 e 26020:** o 5G-LENA abortou nas duas tentativas, ao receber dois sinais de sondagem (SRS) ao mesmo tempo.
- **B3F 26011:** abortou nas duas tentativas, com `Cannot TX while RX`.
- **B2 26015:** a primeira tentativa foi cortada pela queda de energia; na segunda, faltaram assinaturas KPM.

**Essa perda não é neutra.** Quatro das cinco são do B3F, porque a falha só aparece depois de vários handovers. Por isso o S6 foi repetido sem SRS, com 30 sementes completas nas duas regras (pré-registro 27).

## 4. RDL-N1 no RIC real: o que cada parte da decisão muda

As seções 4.1 a 4.5 eram de malha aberta e saíram do repositório.

### 4.6 Conhecer a célula vizinha piora a rede, com o RIC real?

**O critério de não piorar a rede não foi atendido, por causa de um cenário em que as regras não agiram.** São 30 execuções no RIC real, com xApps em execução ([pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md), parte B).

**Resultado.** Médias de 15 a 25 s, a janela de conflito do catálogo:

![Vazão e atraso com e sem a regra, no RIC real](figures/04_grafo_conhecimento/ablacao_ric_real_resultados.png)

O limite era perder até 5 % de vazão e aumentar até 10 % o atraso. O S11 passou do limite no atraso (+10,7 %), e a H14.4 está **refutada**.

**S11: a diferença não vem das regras.** Nenhuma regra agiu e nenhum pedido foi recusado, nos dois braços. A rede já era diferente antes de a RDL decidir diferente:

![Quando a rede e a decisão passam a diferir, por semente](figures/04_grafo_conhecimento/ablacao_ric_real_divergencia_s11.png)

**Repetimos o S11 sem mudar nada** ([pré-registro 20](preregistros/20_repeticao_s11_ric_real.md#resultados-2026-12-24)): só a RDL-N1, duas vezes por semente, 10 execuções.

![Atraso do S11 por semente, com e sem as regras e nas duas repetições](figures/04_grafo_conhecimento/pr20_atraso_repeticao.png)

- A rede mudou entre as duas repetições em 3 das 5 sementes.
- A variação foi de 5,7 % do atraso, em média. **Ela não chega aos 10 % e não explica os 10,7 %**, pelo critério fixado antes.
- Visto depois dos dados: em 4 das 5 sementes, a repetição 2, com as regras, gerou uma rede idêntica à da execução sem as regras. Nelas, as regras não mudam a rede.
- A causa continua aberta (achado 114 de [07](07_certificacao_e_achados.md)). A H14.4 segue refutada.

![Pedidos, conflitos e decisões do S11 nas dez repetições](figures/04_grafo_conhecimento/pr20_conflitos_s11.png)

Para refazer: [`figuras_pr20.py`](../scripts/figuras_pr20.py).

**G2: aqui houve conflito, e a regra evitou uma queda.** Média das três sementes com conflito, de cinco:

![Os dois pedidos, as decisões e a vazão depois do conflito](figures/04_grafo_conhecimento/ablacao_ric_real_conflito_g2.png)

- Sem a regra, a vazão média de 5,4 a 10 s foi de 1,0 Mb/s, contra 1,8. A rede se recuperou sozinha em cerca de 2,5 s.
- A queda acontece antes da janela medida, e por isso não aparece no gráfico de resultados. É uma observação feita depois, e não uma hipótese confirmada.
- O custo: a célula A não foi desligada, e não houve economia de energia.

**S13: nada a medir.** As xApps não entraram em conflito entre células, e as execuções com e sem a regra são idênticas.

**Conhecimento usado.** Contado no grafo que cada execução deixou no SDL:

![O que a RDL sabe, a regra, a decisão e onde agiu, no RIC real](figures/04_grafo_conhecimento/ablacao_ric_real_conhecimento_usado.png)

Para refazer: [`figuras_ablacao_ric_real.py`](../scripts/figuras_ablacao_ric_real.py).

### 4.7 As duas correções da RDL-N1 funcionam?

**Não o bastante para virar padrão.** São 135 execuções no RIC real, com a prioridade fixa (B2), a RDL-N1 em uso (B3) e a RDL-N1 com as duas correções (B3TR) ([pré-registro 18](preregistros/18_correcoes_rdl_n1.md#resultados-2026-12-24)).

**Resultado.** "Pior" e "melhor" seguem as margens fixadas antes da campanha:

![Satisfação e reversões dos três braços nos oito cenários](figures/04_grafo_conhecimento/pr18_resultados.png)

- **Trava de 1 s:** soltar o retorno recupera o serviço no S1, nas três sementes em que a trava agia. No S6, as reversões dobraram.
- **Termo de vazão:** o S8 não mudou, e o S8B ganhou duas reversões por execução.
- **Segurança:** nenhum comando inseguro com as correções.

**Conflito do S8: a medida apontava o teto certo, e outro peso decidiu.** O teto baixo dava mais vazão total em todas as disputas. O termo de SLA favorece o teto alto, e a política A1 da rApp de energia aumenta o peso dele:

![O conflito do S8, o que entra na nota e quanto cada termo pesa](figures/04_grafo_conhecimento/pr18_conflito_s8.png)

A conta com os pesos de fábrica foi feita depois, disputa por disputa. Ela indica uma causa, mas não mostra o que aconteceria numa execução.

**Conhecimento usado.** O que cada correção acrescenta à decisão, e quantas vezes agiu:

![O que a RDL sabe, a regra, a decisão e onde agiu, no pré-registro 18](figures/04_grafo_conhecimento/pr18_conhecimento_usado.png)

Para refazer: [`figuras_pr18.py`](../scripts/figuras_pr18.py).

### 4.8 Medir o que cada controle move muda a decisão?

**Não.** A medida por fatia e por usuário mostra efeitos que a média da célula esconde, mas a RDL-N1 decide igual ([pré-registro 21](preregistros/21_dependencias_medidas_b3l.md#resultados-2026-12-24)). São 175 execuções que já existiam, sem simulação nova.

**O que cada controle move:**

![Grafo dos controles e dos indicadores que eles movem, comparado com a tabela fixa](figures/04_grafo_conhecimento/pr21_dependencias.png)

**O efeito da cota depende da carga.** Por isso a vazão não passou no critério, que exige o mesmo sentido em 80 % dos casos:

![Mudança na vazão de cada fatia quando o teto da eMBB sobe, em quatro cargas](figures/04_grafo_conhecimento/pr21_cota_por_carga.png)

**Conflitos e decisões.** Refizemos as decisões de 70 execuções com as duas tabelas:

![Conflitos detectados com cada tabela e decisões iguais](figures/04_grafo_conhecimento/pr21_decisoes.png)

- A tabela serve para detectar o conflito, e não para dar nota aos pedidos. Trocá-la muda a contagem, e não o vencedor.
- **Não há campanha do B3L:** a rede teria os mesmos comandos do B3.
- Faltam dados do peso do escalonador e da margem A3: nenhum controle deles está isolado.

Para refazer: [`medir_dependencias.py`](../scripts/closed_loop/medir_dependencias.py), [`refazer_b3l.py`](../scripts/closed_loop/refazer_b3l.py) e [`figuras_pr21.py`](../scripts/figuras_pr21.py).

### 4.9 Medir o atendimento de cada fatia corrige o S8?

**Sim, e sem piorar nenhuma das cinco cargas testadas.** São 75 execuções no RIC real, com a prioridade fixa (B2), a RDL-N1 em uso (B3) e a RDL-N1 com o termo de SLA da cota medido por fatia (B3F) ([pré-registro 22](preregistros/22_termo_sla_medido.md#resultados-2026-12-24)). Por decisão do autor, o termo medido é o padrão da RDL-N1 desde 2026-12-24. Neste documento, os resultados da RDL-N1 são do B3, a versão em uso quando as campanhas rodaram.

![Satisfação e reversões dos três braços nas cinco cargas](figures/04_grafo_conhecimento/pr22_resultados.png)

- **Contra a RDL-N1 em uso:** melhor nas cinco. Na S8E, o ganho vem de duas das cinco sementes; na S8D, de três.
- **Contra a prioridade fixa:** empata em três, ganha na S8C e perde na S8E.
- **Segurança:** nenhum comando inseguro.

**Quem ganha e quem paga.** O ganho é da URLLC, menos na S8C, onde é da eMBB. Na S8E e na S8D, a eMBB cai e a vazão total também:

![Demanda atendida de cada fatia, da RDL-N1 em uso para a RDL-N1 com o termo medido](figures/04_grafo_conhecimento/pr22_fatias.png)

**O conflito, e quando a medida não basta.** Na S8E, a diferença medida entre os tetos era pequena, e os outros termos seguraram o teto alto:

![O mesmo conflito no S8, onde a medida decide, e na S8E, onde ela perde para os outros termos](figures/04_grafo_conhecimento/pr22_conflito.png)

**Por que a regra ajustada à rede ganha.** A ajustada (B3F) não tem treino: usa a vazão que cada fatia já teve com cada teto. A fixa (B3) usa a prioridade e o valor que a xApp declara.

1. **O melhor teto depende da carga.** No S8, o teto alto não dá nada à eMBB, atendida em 49 % nos dois casos, e tira da URLLC, que cai de 45 para 27 %. Na S8C, a eMBB aproveita o teto alto, e a URLLC continua em 100 %. A regra fixa dá a mesma nota ao mesmo pedido em qualquer carga e não vê essa diferença.
2. **A nota mede o custo de oportunidade.** Com a célula saturada, o que uma fatia recebe sai da outra. A nota é o atendimento da fatia pior atendida, um critério *max-min*: um teto que sacrifica uma fatia sem ajudar a outra perde pontos.
3. **A medida precisa superar os outros termos.** Vazão, energia e prioridade favorecem o teto alto. O baixo só vence se a nota dele passar a do alto pela diferença mínima:

| Carga | Tetos em disputa | Nota do alto | Nota do baixo | Diferença mínima | Vence |
| :-- | :-: | --: | --: | --: | :-- |
| S8 | 79 % ou 40 % | 0,52 | 0,90 | 0,10 | baixo |
| S8C | 64 % ou 40 % | 1,00 | 0,62 | 0,07 | alto |
| S8E | 90 % ou 40 % | 0,38 | 0,44 | 0,13 | alto |

Descrição: disputa aos 11 s, semente 18501. As notas são as gravadas. A diferença mínima vem dos pesos que a [política A1](02_modelo_de_decisao_h_rdl.md#71-políticas-a1) tinha no instante (SLA 0,75, vazão 0,25, energia 0,10 e prioridade 0,10). Na regra fixa, o S8 daria 0,98 ao teto alto e 0,82 ao baixo. Dados: [JSON](../reports/avaliacao/rdl_n1_pr22_disputas_20261226.json), gerado por [`disputas_pr22.py`](../scripts/closed_loop/disputas_pr22.py).

**Quando o ganho é incerto.** Na S8D e na S8E, os usuários da eMBB estão em direções diferentes, e o teto baixo também tira vazão deles. Na S8E, as notas ficam próximas, e o termo de vazão, ainda fixo, segura o teto alto em duas sementes. Na S8D, a medida aponta ora um teto, ora o outro, conforme a semente e o momento.

**Fora do fatiamento, nada muda.** Refeitas com o B3F, as decisões do B3 em S1, S2, S3, S5, S6 e S7 foram as mesmas: 55 execuções e 1.110 janelas com proposta, nenhuma com dois pedidos de cota diferentes. O [pré-registro 26](preregistros/26_regra_ajustada_30_sementes.md) testa as duas conclusões com até 30 sementes.

**Conhecimento usado.** O que a RDL sabe em cada disputa, e quantas vezes isso agiu:

![O que a RDL sabe, a regra, a decisão e quantas vezes, no pré-registro 22](figures/04_grafo_conhecimento/pr22_conhecimento_usado.png)

Para refazer: [`comparar_pr22.py`](../scripts/closed_loop/comparar_pr22.py) e [`figuras_pr22.py`](../scripts/figuras_pr22.py).

## 5. Resultados com E2 real (bancada NORI)

Comandos em [04](04_instalacao_e_operacao.md) e [05](05_observabilidade_e_campanhas.md); pré-registros em [preregistros/](preregistros/README.md). As seções 5.1 a 5.9 saíram do repositório.

### 5.10 RDL-N1 contra B0, B1 e B2 no RIC real (2026-12-18 a 2026-12-20)

Campanha do [pré-registro 17](preregistros/17_rdl_n1_b0_b3_ric_real.md): 8 cenários × 4 braços × 5 sementes, 160 execuções válidas no NORI v3.00, em malha fechada.

- **Segurança (S7):** nenhum comando inseguro chegou à RAN com a RDL-N1; com cada uma das outras regras, 25.
- **Célula saturada (S8):** a RDL-N1 atende pior que a prioridade fixa: 0,355 contra 0,482.
- **Estabilidade (S6):** a RDL-N1 não reduziu as reversões, e a satisfação foi pior (0,667 contra 0,718).
- **Outros:** pior no S1, por pouco; melhor no S3, por causa de uma semente; igual em S0, S2 e S5.
- **Registro:** as 979 propostas à RDL-N1 têm destino e motivo.

**O que foi confirmado e o que foi refutado.** A campanha rodou no cluster "casa", no commit `b1e99a1b`, sementes 18301 a 18305.

| Hipótese ou medida | Resultado | Números | Causa registrada |
| :-- | :-- | :-- | :-- |
| H17.1: a RDL-N1 impede comandos inseguros (S7) | **confirmada** | 0 comandos inseguros, contra 25 em cada braço simples | Safety Guard (26 recusas) e quarentena por A1 (19) |
| H17.2: a RDL-N1 atende pior com a célula saturada (S8) | **confirmada, contra a RDL-N1** | −0,126 de satisfação; URLLC com 79,8 Mb/s, contra 143,0 | o termo de vazão do TVS favorece o teto alto |
| H17.3: a RDL-N1 causa menos reversões (S6) | **refutada** | 42 reversões, contra 32; o sentido muda com a semente | a xApp recusada pede de novo: 688 propostas, contra 248 |
| Satisfação no S6 (exploratória) | pior | −0,051, com perda nas cinco sementes | a mesma; a causa não foi isolada |
| Satisfação no S1 (exploratória) | pior, frágil | −0,022; o IC de 95 % inclui zero | a trava de 1 s segura a volta da potência, em duas sementes |
| Satisfação no S3 (exploratória) | melhor, frágil | +0,033 contra B0; o IC de 95 % inclui zero | uma semente; não é vantagem demonstrada |
| S0, S2 e S5 | iguais | dentro da margem de 0,02 | quase sem disputa |
| Registro | completo | 979 de 979 propostas com destino e motivo | — |

Descrição: resultado de cada hipótese e das medidas sem hipótese. Diferenças são do B3 contra o B2, salvo indicação.

**Como ler junto com as outras campanhas:**

- **Tempo de decisão: 2,3 ms** (mediana do B3, só com as janelas que têm proposta). Um valor de 0,5 ms citado antes incluía janelas sem proposta e não deve ser usado.
- **S1 a S3 da bancada local não se somam a estes.** Rodaram em outro commit (`b33c1922`), sem as correções dos achados 107 e 108.
- **O S6E, com 6 a 12 xApps, perde urgência.** O S6 já mostra muitos conflitos, e repetir a mesma regra em escala maior tende a repetir a perda. A campanha rodou mesmo assim, e com 8 e 10 xApps a perda ficou dentro da margem (§5.12).

**Ordem das próximas campanhas, por importância** (definida em 2026-12-23):

| Ordem | Campanha | Pergunta | Situação |
| --: | :-- | :-- | :-- |
| 1 | [Pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md), parte A: B3 contra B3C, 70 execuções no ns-3 | conhecer a vizinhança melhora a rede, e a que custo em atraso? (H14.2 e H14.3) | concluída em 2026-12-23; malha aberta, sem o RIC real: dados e resultado fora do repositório |
| 2 | [Pré-registro 18](preregistros/18_correcoes_rdl_n1.md): correção do termo de vazão e da trava de 1 s, 135 execuções no RIC real | as causas das perdas no S8 e no S1 são essas? (H18.1 a H18.3) | concluída em 2026-12-24: o S1 melhora sem a trava, o S8 não muda, e as reversões sobem no S6 e no S8B; o B3 continua em uso (§4.7) |
| 3 | Pré-registro 13, parte B: malha fechada no RIC real, 30 execuções em G2, S13 e S11 | com xApps em execução, as regras entre células não pioram a rede? (H14.4) | concluída em 2026-12-23: H14.4 refutada pelo atraso no S11, onde nenhuma regra agiu; no G2, a regra evitou uma queda curta (§4.6) |
| 4 | B3L: dependências entre parâmetro e KPI aprendidas dos registros | medir por fatia e por usuário, com o sentido do efeito, revela dependências que a média da célula esconde? | concluída em 2026-12-24, sem simulação ([pré-registro 21](preregistros/21_dependencias_medidas_b3l.md)): revela, mas nenhuma decisão muda; sem campanha (§4.8) |
| 5 | [Pré-registro 19](preregistros/19_s6e_escala_b2_b3.md): S6E com 6 a 12 xApps, B2 contra B3, 40 execuções no RIC real | a perda sob muitos conflitos cresce com a escala? (H19.1 a H19.3) | parte do notebook (8 e 10 xApps) concluída em 2026-12-24: H19.1 refutada nos dois ([§5.12](#512-s6e-com-8-e-10-xapps-rdl-n1-contra-a-prioridade-fixa-2026-12-24)); 6 e 12 concluídos em 2026-12-25: com 12 xApps a RDL-N1 é melhor (+0,089), H19.3 confirmada e H19.2 sem resposta |
| 6 | Coleta N12X, treino e variações da RDL-N2 | Fase 2 | depois das anteriores |
| 7 | Certificação dos gates G0, G1, G3 e G4 no NORI v3.00, com xApps reais | a cadeia KPM, decisão, RIC Control, ACK e efeito na RAN se confirma na pilha em uso? | agendada em 2026-12-23; falta escrever o pré-registro e portar a regra de efeito do G4 |
| 8 | Certificação do gate G5: B0 a B3 com pelo menos 30 sementes pareadas, no RIC real | há réplicas bastantes para comparar os braços? | agendada em 2026-12-23, depois da 7; falta o pré-registro (cenário e sementes) |
| 9 | [Pré-registro 22](preregistros/22_termo_sla_medido.md): termo de SLA da cota medido por fatia, 75 execuções no RIC real | medir o atendimento de cada fatia corrige a perda no S8, sem piorar outra carga? (H22.1 a H22.4) | concluída em 2026-12-24: corrige, e nenhuma das cinco cargas piora; na S8E ainda perde da prioridade fixa; o termo medido virou padrão em 2026-12-24 (§4.9) |
| 10 | [Pré-registro 25](preregistros/25_dependencias_aprendidas_b3l.md), B3L: outra medida das dependências, nas 180 execuções dos pré-registros 17 e 19 | a média da célula esconde dependências? (H25.1 e H25.2) | analisado em 2026-12-25, sem simulação: o controle do método (potência → SINR) falhou, e as duas hipóteses ficaram sem resposta |
| 11 | [Pré-registro 24](preregistros/24_margem_a3.md): margem do A3 baixada em instantes sorteados, 20 execuções no RIC real | baixar a margem muda vazão, uso de PRB, SINR ou atraso em até 1 s? (H24.1 e H24.2) | concluído em 2026-12-26: as trocas de célula aumentam, mas nenhum dos quatro KPIs muda de forma consistente em 1 s; a tabela fixa fica como está |
| 12 | [Pré-registro 26](preregistros/26_regra_ajustada_30_sementes.md): regra de SLA ajustada à rede até 30 sementes, 525 execuções no notebook (S1, S3, S6, S7 e S8 com quatro cargas) e 160 no servidor remoto (S2, S4 e S5) | as regras decidem melhor quando a RDL sabe como está a rede? (H26.1 a H26.4) | registrado em 2026-12-26, antes de qualquer execução |

Descrição: ordem planejada; a 9 entrou depois e rodou logo após a 4; a 10, a 11 e a 12 também entraram depois. O pré-registro 21 deixou a margem do A3 sem resposta, e a 11 mede esse controle em execuções próprias. O [pré-registro 20](preregistros/20_repeticao_s11_ric_real.md), com 10 execuções que medem quanto o S11 varia com a mesma semente, foi concluído em 2026-12-24, depois do 18 (§4.6). O resultado publicado do pré-registro 17 não muda com nenhuma delas.

O ganho demonstrado é de segurança e de registro, e não de desempenho da rede. Causas, limites e evidência: [relatório técnico](../reports/avaliacao/relatorio_tecnico_rdl_n1_pr17_20261223.md).

### 5.11 Validação do S6E com 6 a 12 xApps no notebook (2026-12-23)

Quatro execuções no RIC real, uma por degrau, no braço N12X (coleta com exploração, ε = 0,5). Verificam se o S6E cabe no WSL de 5 GB. Não são resultado de desempenho nem entram no treino. Código: Fase 1 em `db981595` e Fase 2 em `a9498f5`.

| Medida | `S6Ex06` | `S6Ex08` | `S6Ex10` | `S6Ex12` |
| :-- | --: | --: | --: | --: |
| Semente | 9990 | 9991 | 9992 | 9993 |
| Janelas decididas | 149 | 149 | 149 | 149 |
| Tempo (min) | 41 | 45 | 55 | 54 |
| Menor memória livre (MB) | 1744 | 1635 | 1519 | 1403 |
| Propostas | 67 | 113 | 77 | 257 |
| Janelas com proposta | 18 | 61 | 29 | 146 |
| Decisões sorteadas | 54 | 94 | 55 | 55 |

- **Resultado:** as quatro são válidas, sem problema na conferência. Os quatro degraus cabem nesta máquina.
- **xApps sem proposta:** Load Balancer, Traffic Steering derivada e MRO não propuseram nada em nenhum degrau de que participaram. A causa não foi investigada.
- **qSlice com 12 xApps:** fez 149 das 257 propostas. A causa também não foi investigada.
- **Limites:** há uma execução por degrau e a semente muda junto, então a tabela não separa o efeito do número de xApps do efeito da semente. O NORI usado tem os patches do `db981595` e o `0008`; falta comparar com o programa compilado no servidor remoto antes de juntar dados das duas máquinas.
- **Tentativa anulada:** a primeira execução com 6 xApps parou no início, porque o NORI tinha sido compilado com um `0006` anterior à divisão inicial por fatia do S6E. O NORI foi recompilado. O `--validar` não examina essa divisão e havia aceitado o cenário.

### 5.12 S6E com 8 e 10 xApps: RDL-N1 contra a prioridade fixa (2026-12-24)

Parte do notebook do [pré-registro 19](preregistros/19_s6e_escala_b2_b3.md): 20 execuções válidas no RIC real, commit `3cb827fe`, sementes 19101 a 19105.

| xApps | Satisfação `B2` | Satisfação `B3` | Veredito | Reversões `B2` | Reversões `B3` | Veredito |
| --: | --: | --: | :-- | --: | --: | :-- |
| 8 | 0,699 | 0,690 | igual (−0,009) | 3,4 | 1,0 | misto (−2,4) |
| 10 | 0,696 | 0,689 | igual (−0,007) | 6,4 | 0,8 | melhor (−5,6) |

Descrição: médias de cinco sementes. A diferença é `B3` menos `B2`; a margem é de 0,02 na satisfação e de 1 nas reversões.

- **A perda prevista não apareceu (H19.1 refutada nos dois degraus).** A RDL-N1 fica um pouco abaixo, dentro da margem.
- **Não cresceu de 8 para 10 xApps.** Se cresce de 6 para 12 (H19.2) depende do servidor remoto.
- **As reversões caíram, mas a medida é instável:** com a mesma semente, o `B2` variou até 15 entre tentativas.
- **Nenhum comando inseguro** nos dois braços: estes degraus não têm xApp que peça fora dos limites.

**Com 6 e 12 xApps (2026-12-25, servidor remoto, 20 execuções válidas):**

| xApps | Satisfação `B2` | Satisfação `B3` | Veredito | Reversões `B2` | Reversões `B3` | Veredito |
| --: | --: | --: | :-- | --: | --: | :-- |
| 6 | 0,697 | 0,695 | igual (−0,002) | 5,2 | 1,2 | melhor (−4,0) |
| 12 | 0,654 | 0,743 | melhor (+0,089) | 42,4 | 0,4 | melhor (−42,0) |

Descrição: médias de cinco sementes, com as mesmas margens.

![Satisfação e reversões do S6E por degrau](figures/04_grafo_conhecimento/pr19_resultados.png)

Descrição: médias de cinco sementes, de 6 a 12 xApps. A marca é o veredito da RDL-N1 contra a prioridade fixa.

- **A perda não cresce com a escala.** De 6 a 10 xApps, os dois empatam em satisfação. Com 12, a RDL-N1 é melhor nas cinco sementes.
- **Segurança (H19.3 confirmada):** a RDL-N1 recusou os 75 pedidos da xApp invasora, que só existe com 12. A prioridade fixa aceitou todos, e 26 comandos inseguros chegaram à rede.
- **Limite:** com 12 xApps entram a invasora e a RANSlicer juntas; o ganho não foi separado entre as duas. A H19.2 fica sem resposta até a execução comum do notebook ser publicada.

### 5.13 O treino do MAPPO melhora a RDL hierárquica? (2026-12-27)

**Não no atendimento; sim na estabilidade.** São 45 execuções válidas no RIC real, com a RDL hierárquica (RDL-N1 com o MAPPO da RDL-N2) no S6E de 6 a 12 xApps ([pré-registro 23](preregistros/23_variacoes_mappo.md#resultados-2026-12-27)). A comparação é com as mesmas redes sem nenhuma atualização de treino.

![Satisfação, reversões e comandos com e sem treino](figures/04_grafo_conhecimento/pr23_resultados.png)

Descrição: médias de cinco sementes. A marca é o veredito do MAPPO treinado contra o sem treino.

- **Satisfação:** igual nos quatro degraus.
- **Estabilidade:** com treino, menos da metade dos comandos. As reversões caem com 12 xApps, de 10,0 para 1,2 por execução.
- **Isso não prova aprendizado:** na família de conflitos que mais pesou, o MAPPO treinado faz sempre a mesma escolha, como uma regra fixa.
- **Ajustes:** o limiar 2,4 e a confiança mínima 0 não mudam nenhuma decisão. O limiar 1,2 só muda com 12 xApps, e a satisfação fica igual (+0,019, perto da margem de 0,02).
- **Segurança:** nenhum comando inseguro.

**Conhecimento usado.** O histórico de conflitos do grafo é o que mais leva conflitos à RDL-N2:

![O que a RDL sabe, a regra e quantos conflitos, com e sem treino](figures/04_grafo_conhecimento/pr23_conhecimento_usado.png)

**A escolha do MAPPO depende da ordem de chegada (achado 119).** Os mesmos três pedidos, em outra ordem, dão outro vencedor. Na RDL-N1 isso não acontece:

![Mesmos pedidos, ordens diferentes, escolhas diferentes](figures/04_grafo_conhecimento/pr23_conflito.png)

**Limite:** esta campanha não compara a RDL hierárquica com a RDL-N1 sozinha.

## 6. Malha fechada

As propostas vêm das xApps em execução, que leem o KPM a cada janela, e não do catálogo. O desenho está em [08](08_malha_fechada.md). Só entram como resultado as execuções no RIC real (§5.10 e seguintes).

## 7. Achados sobre a RDL-N1

1. **Veto por associação (corrigido).** No S7, uma proposta insegura fazia a validação rejeitar também a ação legítima do mesmo conflito. Correção: Safety Guard por proposta, antes da arbitragem.
2. **Conflitos entre células não eram detectados (corrigido em 2026-11-10, achado 52).** As regras de `src/core/inter_cell.py` serão avaliadas no RIC real pela parte B do [pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md).
3. **Efeitos de rede que não vêm da arbitragem.** No S7, a melhora de atraso após uma restrição de PRB vem da redução de interferência. Antes de atribuir um efeito à decisão, compare com um controle.

## 8. Ameaças à validade

- **Poucas sementes:** cinco por braço, na campanha da §5.10. O gate G5 exige 30, com E2 real.
- **Pseudorreplicação (achado 70 de `docs/07`):** onde a semente não muda topologia nem tráfego, as repetições não são réplicas independentes. Cada pré-registro deve definir a unidade de replicação.
- **Critério "4 de 5":** é heurístico. Num teste de sinais com p = 0,5, 4 ou 5 acertos em 5 ocorrem ao acaso com probabilidade 6/32.
- **RAN simulada:** o E2 e o RIC são reais; o rádio é modelo (ns-3 e 5G-LENA).
- **Viés de desenho:** o mesmo autor escreve os cenários, as hipóteses, os braços e a xApp. Falta a reprodução independente (G6).
- **Pesos do TVS e do EEVS:** fixos, sem calibração por experimento.
