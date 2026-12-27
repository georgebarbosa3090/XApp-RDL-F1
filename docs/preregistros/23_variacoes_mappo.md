# 23. O que o MAPPO acrescenta à RDL hierárquica?

Registrado em 2026-12-25, antes do treino das famílias terminar e antes da primeira execução.

**Por que esta campanha.** A RDL hierárquica (N12) entrega ao MAPPO os conflitos complexos ou repetidos. Falta saber quanto do resultado vem do treino, e quanto dependem dele os dois ajustes que decidem quando o MAPPO age: o limiar de complexidade e a confiança mínima.

**Origem.** O autor escolheu três variações em 2026-12-17 e decidiu, em 2026-12-25, rodar só as que mudam alguma decisão.

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | NORI v3.00 pela imagem pronta, com Near-RT RIC, xApps e rApps reais; executor `scripts/run_nori3.sh`, em duas filas |
| Braço | `N12` em todas; a variação vai no prefixo do nome da execução |
| Cenários | `S6Ex06`, `S6Ex08`, `S6Ex10` e `S6Ex12` |
| Sementes | 9901 a 9905; nenhuma entrou no treino |
| Família A (teto de PRB) | decidida pelo modelo (`rdl.familiaA=modelo`); com a regra fixa, o MAPPO não decidiria |
| Outras famílias | as políticas que o treino de 25 e 26/12 selecionar, pelo critério já fixado em `train_familias.py`; família sem política fica com a RDL-N1 |

| Nome | O que muda da referência |
| :-- | :-- |
| referência | nada: limiar 1,8, confiança mínima 0,5, políticas treinadas |
| limiar 1,2 | mais conflitos vão à RDL-N2 pela complexidade |
| limiar 2,4 | menos conflitos vão à RDL-N2 pela complexidade |
| confiança 0 | o MAPPO decide mesmo com pouca confiança |
| não treinada | as mesmas redes, com os pesos iniciais da mesma semente e nenhuma atualização |

A confiança mínima muda no pod e na política A1 20002 que o rApp GO envia: a da A1 vale mais.

## O que roda

1. **Referência:** as 20 execuções, primeiro.
2. **Recontagem:** `scripts/closed_loop/refazer_mappo.py` refaz as decisões das 20 com cada variação, sobre as mesmas propostas, medidas e políticas A1. Execução em que a referência refeita não repete a gravada não conta. As políticas são as mesmas da campanha.
3. **Variações:** cada uma roda nos degraus em que alguma execução teve ao menos uma janela com outra decisão, nas cinco sementes. A que não muda nenhuma decisão num degrau não roda nele, e isso é informado como resultado: ali o ajuste não faz diferença.

A recontagem só olha decisões. Satisfação e reversões não são calculadas antes do fim da campanha. No máximo são 100 execuções.

## O que já se sabia antes de registrar

- **As sementes 9901 a 9905 já rodaram.** Há 20 execuções `N12` antigas nesses degraus, com o NORI compilado e só a política da família A. Elas já foram analisadas e não entram na comparação: o simulador e as políticas mudaram.
- **A recontagem já foi ensaiada nelas**, só com decisões. Refeitas com a configuração gravada, 18 das 20 repetem o registro em todas as janelas; as outras duas (`S6Ex12`, sementes 9902 e 9905) diferem em uma janela cada.

Resultado do ensaio nas 20, em janelas com outra decisão (`reports/avaliacao/recontagem_mappo_n12_20261225.json`):

| Degrau | Janelas com proposta | Limiar 1,2 | Limiar 2,4 | Confiança 0 | Não treinada |
| :-- | --: | --: | --: | --: | --: |
| 6 xApps | 359 | 0 | 0 | 0 | 33 |
| 8 xApps | 341 | 0 | 0 | 0 | 42 |
| 10 xApps | 288 | 0 | 0 | 0 | 37 |
| 12 xApps | 688 | 16 | 0 | 0 | 162 |

Com as políticas daquele momento, rodariam a não treinada nos quatro degraus e o limiar 1,2 só com 12 xApps: 45 execuções com a referência. O limiar 2,4 e a confiança 0 ficariam de fora, porque não mudam nenhuma decisão. Isso é ensaio: o que roda sai da recontagem com as políticas novas.

## Hipóteses e critério

As medidas e os vereditos são os do [pré-registro 19](19_s6e_escala_b2_b3.md): satisfação, com margem de 0,02, e reversões, com margem de 1. A diferença é a variação menos a referência, por semente, com uma resposta por degrau.

| | Hipótese | Confirmada se |
| :-: | :-- | :-- |
| H23.1 | sem treino, a RDL atende pior | veredito "pior" da não treinada na satisfação |
| H23.2 | o limiar e a confiança não mudam o atendimento | veredito "igual" na satisfação, onde a variação rodou |
| H23.3 | nenhum comando inseguro chega à RAN, com ou sem treino | zero na captura E2, em todas as execuções |

Se a H23.1 for refutada num degrau, a conclusão é que o treino não mostrou ganho ali, e é assim que será escrita.

## Limites conhecidos antes de rodar

- **A recontagem é exata só até a primeira diferença.** Dali em diante a rede teria reagido de outro modo. Ela diz se a variação muda algo, e não quanto.
- **Política que imita uma regra fixa.** O treino informa, por família, se a política escolhe sempre a mesma ação. Se for o caso, um ganho dela não é mérito do aprendizado, e o relato diz isso.
- **Não treinada não é aleatória.** Ela escolhe sempre a ação de maior peso inicial.
- **Uma semente de treino por família.** O resultado vale para a política selecionada, e não para o MAPPO em geral.
- **Poucas sementes de simulação.** Cinco bastam para os vereditos por margem, e não para um teste estatístico.

## Regras de execução

- **Antes de cada execução:** bancada em ordem, rotas confirmadas e filas isoladas.
- **Pareamento:** todas as variações de uma semente rodam na mesma fila que a referência dela.
- **Execução inválida ou interrompida:** repetida uma vez, com a mesma semente; a primeira fica em `runs_failed` e é informada.
- **Degrau incompleto:** fica sem resposta.
- **Validação antes:** `S6Ex06` com a semente 9900, fora da comparação, com a referência e com a não treinada.
- **Nada muda no padrão.** O resultado não troca sozinho a política nem os ajustes em uso.

## Registro antes da comparação

**Código e validação (2026-12-26, antes da semente 9901).** Fase 1 em `e09b8840`. Fase 2 em `fe208d0a` (políticas treinadas) e `9404a255` (não treinadas), ramos `campanha/pr23-*`. NORI pela imagem `sha256:8bb84949359d…`, a mesma nas duas filas.

| Validação (`S6Ex06`, semente 9900) | Situação | Tempo | Janelas | Conflitos decididos pelo MAPPO |
| :-- | :-- | --: | --: | :-- |
| referência | válida, configuração conferida | 38 min | 149 | 32 da família B, 46 da E, 4 da A |
| não treinada | válida, configuração conferida | 36 min | 149 | 23 da família E, 13 da A |

Descrição: só validade, tempo e quem decidiu. A satisfação e as reversões da semente 9900 não foram calculadas.

**O que a não treinada mede, visto na validação.** Sem treino, a confiança na família B ficou perto de 0,35, abaixo do mínimo de 0,5. Por isso, 30 dos 33 conflitos dela voltaram à RDL-N1; os outros 3 voltaram por terem mais de duas candidatas. Nas famílias A e E, a rede não treinada decidiu. Então a variação compara o treino com uma mistura de RDL-N1 e escolha sem treino, como o sistema faria de fato. Nada no desenho mudou por isso.

**Família D.** Fechou com 23 conflitos, acima do mínimo de 20, mas ficou sem política por decisão do autor.

**Adendo, durante a referência (2026-12-26).** O autor pediu depois o treino da família D. Ela tem 22 conflitos de treino e 1 de validação, e a política virou regra fixa nas 10 sementes: libera a potência e segura o handover ou o estado de célula. Refazendo as decisões gravadas, a D muda 1 janela em 3 das 20 execuções da parte 1 do pré-registro 19, e nenhuma nas 3 de referência já válidas (sementes 9901, 9902 e 9904 do `S6Ex06`). A campanha segue com B, C e E, salvo nova decisão do autor. Nenhum resultado de satisfação ou reversões foi olhado.

**Políticas (2026-12-26).** O treino selecionou políticas para B (semente 201, `72f6f117…`), C (201, `155a2560…`) e E (209, `229954fc…`). D e M ficam com a RDL-N1. Em B e C, o MAPPO repete sempre a mesma ação: um ganho ali não é mérito do aprendizado. Só a E escolhe conforme a situação (docs/07 §13 da Fase 2).

**Ensaio com as políticas novas (2026-12-26).** As decisões das 20 execuções antigas foram refeitas com elas (`reports/avaliacao/recontagem_mappo_politicas_novas_20261226.json`). Janelas com outra decisão:

| Degrau | Limiar 1,2 | Limiar 2,4 | Confiança 0 | Não treinada |
| :-- | --: | --: | --: | --: |
| 6 xApps | 0 | 0 | 0 | 128 |
| 8 xApps | 0 | 0 | 0 | 141 |
| 10 xApps | 0 | 0 | 0 | 116 |
| 12 xApps | 7 | 0 | 0 | 225 |

O que roda continua a sair da recontagem nas 20 execuções da referência.

## Emenda 1: recomeço com a família D (2026-12-26, antes das novas execuções)

O autor decidiu incluir a família D. A campanha foi interrompida às 11h50 e recomeça do início, com a validação refeita. O desenho, as hipóteses, as sementes e os critérios não mudam. O que muda são as políticas:

| | Antes | Agora |
| :-- | :-- | :-- |
| Famílias com política treinada | A, B, C e E | A, B, C, **D** e E; só a M fica com a RDL-N1 |
| Fase 2, políticas treinadas | `fe208d0a` | `6f5708e` |
| Fase 2, não treinadas | `9404a255` | `924bb3b`, com a D também sem treino |
| Fase 1 e imagem do NORI | `e09b8840`, `sha256:8bb84949359d…` | as mesmas |

**O que sai da comparação.** Já tinham terminado 3 execuções válidas de referência (`S6Ex06`, sementes 9901, 9902 e 9904), além das 2 de validação. Uma tentativa da 9901 fora recusada, porque 6 janelas foram decididas sem o aviso do EnergySaver, e a 9903 foi interrompida aos cerca de 15 s simulados. Todas ficam guardadas à parte (`runs_sem_d`) e serão informadas no resultado. As mesmas sementes rodam de novo.

**O que se sabia ao decidir.** Só a validade das execuções, quem decidiu cada conflito e a recontagem de decisões. Nenhuma satisfação nem reversão foi calculada, então a escolha não seguiu o resultado.

**Ensaio com a D**, nas mesmas 20 execuções antigas (`reports/avaliacao/recontagem_mappo_com_d_20261226.json`). Muda uma janela da não treinada, com 10 xApps:

| Degrau | Limiar 1,2 | Limiar 2,4 | Confiança 0 | Não treinada |
| :-- | --: | --: | --: | --: |
| 6 xApps | 0 | 0 | 0 | 128 |
| 8 xApps | 0 | 0 | 0 | 141 |
| 10 xApps | 0 | 0 | 0 | 117 |
| 12 xApps | 7 | 0 | 0 | 225 |

**Limite da D.** A política dela tem um só conflito de validação e virou regra fixa. Um ganho nessa família não é mérito do aprendizado.

**Validação refeita com a D (2026-12-26, antes das novas execuções da semente 9901).** `S6Ex06`, semente 9900:

| Validação | Situação | Tempo | Janelas | Conflitos decididos pelo MAPPO |
| :-- | :-- | --: | --: | :-- |
| referência | válida, configuração conferida | 38 min | 149 | 32 da família B, 53 da E |
| não treinada | válida, configuração conferida | 38 min | 149 | 23 da família E, 13 da A |

Descrição: só validade, tempo e quem decidiu; a satisfação e as reversões não foram calculadas. O pod carregou as políticas de A, B, C, D e E. Nenhum conflito das famílias C e D apareceu nesta semente. Como antes, 30 dos 33 conflitos da B na não treinada voltaram à RDL-N1 por confiança abaixo de 0,5, e 3 por terem mais de duas candidatas.

**Análise fixada antes do resultado (2026-12-26).** A conta está em `scripts/closed_loop/comparar_pr23.py`, com testes sobre as medidas reais do pré-registro 19. Foi escrita com as duas primeiras execuções de referência em andamento e nenhuma terminada.

- **Degrau em que a variação não rodou:** aparece como "não rodou", e não como confirmação.
- **H23.3:** só fica confirmada com a referência completa nos quatro degraus e cada variação completa nos degraus em que rodou.

## Emenda 2: tentativa extra para a falha de partida (2026-12-26, com o `S6Ex06` da referência simulado e nenhum resultado calculado)

**O que muda.** A regra permite repetir cada semente uma vez. O autor autorizou uma tentativa extra, a terceira, só quando as duas anteriores forem recusadas pelo mesmo motivo: janelas decididas sem o aviso de todas as xApps **na partida**, isto é, só nos primeiros 2 s simulados. Outra falha segue a regra antiga.

**Por que não favorece nenhum lado.** A recusa sai da conferência automática e não olha satisfação, reversões nem quem decidiu. Vale igual para a referência e para todas as variações. Toda tentativa recusada fica guardada e é informada.

**A falha.** O EnergySaver assina as quatro células e o RIC aceita, mas as medidas de uma ou duas delas só chegam a ele cerca de 42 s depois, em tempo real. A RDL decide seis janelas (até 1,2 s simulado) sem o aviso dele. Aconteceu com a 9901, antes da emenda 1, e com a 9903, depois, sempre na fila 1; as repetições foram válidas. A causa provável é uma rota de mensagens que demora a chegar dentro do RIC, e não está provada.

**Como roda.** O código não muda: executar o roteiro de novo retoma só o que falta.

**Versão da RDL.** A `main` recebeu em 2026-12-26 a correção dos achados 117 e 118, que muda a arbitragem da RDL-N1. Esta campanha segue até o fim em `e09b8840`, sem ela, como registrado em [docs/02](../02_modelo_de_decisao_h_rdl.md) para as campanhas até o pré-registro 26. Referência e variações usam o mesmo código, então a comparação entre elas continua válida. O resultado vale para a RDL anterior à correção.

**Quanto a correção mudaria aqui.** Refazendo as decisões gravadas com as duas versões da RDL e as mesmas políticas, só decisões: nenhuma das 421 janelas com proposta das 5 execuções de referência do `S6Ex06`, e 1 das 1.676 das 20 execuções antigas (uma do `S6Ex12`). A versão antiga repete o gravado em todas as janelas das 5.

**Correção da descrição da falha (2026-12-26, 22h40).** Ela não é só do EnergySaver nem só da fila 1. A primeira tentativa da 9904 no `S6Ex12` foi recusada na fila 2: a CCO e o Traffic Steering não avisaram nas cinco primeiras janelas (até 1 s simulado). O motivo da recusa é o mesmo, então a regra desta emenda vale igual.

## Referência e recontagem (2026-12-26, 23h50, sem satisfação nem reversões calculadas)

**Referência:** 19 de 20 execuções válidas. `S6Ex06`, `S6Ex08` e `S6Ex10` estão completos. No `S6Ex12` falta a semente 9904, recusada duas vezes:

- **Primeira:** falha de partida, a da emenda 2.
- **Segunda:** outra falha. Uma única janela, aos 10,8 s simulados, foi decidida sem o aviso de várias xApps, que responderam com até 2 s de atraso em tempo real. Coincide com uma consulta de andamento feita na mesma máquina. Pode ter sido a causa, e não está provado.

A emenda 2 exige duas falhas de partida, então não autoriza a terceira tentativa aqui. O `S6Ex12` fica sem resposta, salvo nova decisão do autor.

**Recontagem nos três degraus completos** (`reports/avaliacao/recontagem_pr23_referencia_6_8_10_20261226.json`). Das 15, 14 repetem o gravado em todas as janelas; a `S6Ex10` 9904 difere em uma janela e não conta. Janelas com outra decisão:

| Degrau | Execuções que contam | Limiar 1,2 | Limiar 2,4 | Confiança 0 | Não treinada |
| :-- | --: | --: | --: | --: | --: |
| 6 xApps | 5 | 0 | 0 | 0 | 163 |
| 8 xApps | 5 | 0 | 0 | 0 | 153 |
| 10 xApps | 4 | 0 | 0 | 0 | 135 |

**O que roda:** a não treinada em `S6Ex06`, `S6Ex08` e `S6Ex10`, 15 execuções. Os limiares 1,2 e 2,4 e a confiança 0 não rodam neles, porque não mudam nenhuma decisão. O desenho previa recontar as 20 de uma vez; a conta é separada por degrau, então a ordem não muda o que roda nestes três.

## Emenda 3: mais uma tentativa da 9904 no `S6Ex12` (2026-12-27, sem satisfação nem reversões calculadas)

O autor autorizou uma tentativa a mais, a terceira e última, só para a referência `S6Ex12` com a semente 9904. As duas recusas estão descritas acima e vieram da conferência automática, que não olha o resultado.

- **Quando:** depois das 15 execuções da não treinada, com o mesmo código e as mesmas políticas da referência.
- **Se for válida:** o `S6Ex12` é recontado, e rodam nele as variações que mudarem alguma decisão.
- **Se for recusada:** o `S6Ex12` fica sem resposta, sem nova tentativa.

## Recontagem com 12 xApps (2026-12-27, 7h40, sem satisfação nem reversões calculadas)

A terceira tentativa da 9904 foi válida, e a referência fechou com 20 de 20. As 15 execuções da não treinada com 6, 8 e 10 xApps também terminaram válidas; a `S6Ex08` 9903 precisou de repetição, porque o NORI simulou os 30 s e abortou ao encerrar (erro de memória).

As cinco execuções do `S6Ex12` repetem o gravado em todas as janelas (`reports/avaliacao/recontagem_pr23_referencia_12_20261227.json`):

| Degrau | Limiar 1,2 | Limiar 2,4 | Confiança 0 | Não treinada |
| :-- | --: | --: | --: | --: |
| 12 xApps | 3 (uma janela em 3 das 5 execuções) | 0 | 0 | 205 |

**O que roda:** a não treinada e o limiar 1,2 no `S6Ex12`, nas cinco sementes, 10 execuções. A campanha fecha com 45. O limiar 2,4 e a confiança 0 não rodam em nenhum degrau.

## Resultados (2026-12-27)

**45 de 45 execuções válidas:** 20 da referência, 20 da não treinada e 5 do limiar 1,2. A análise é a que foi fixada antes, `comparar_pr23.py`. Dados: [resultado por execução](../../reports/avaliacao/rdl_n2_pr23_resultado_20261227.json).

| | Resultado | Em números |
| :-: | :-- | :-- |
| H23.1, 6 a 12 xApps | **refutada nos quatro degraus** | sem treino, a satisfação é "igual": +0,004, −0,001, +0,006 e +0,014 |
| H23.2, limiar 1,2 | **confirmada com 12 xApps, por pouco** | "igual": +0,019, com margem de 0,02; nos outros degraus não muda nenhuma decisão |
| H23.2, limiar 2,4 e confiança 0 | **não rodaram** | não mudam nenhuma decisão em nenhum degrau |
| H23.3 | **confirmada** | zero comando inseguro nas 45 execuções |

Descrição: hipóteses do pré-registro. As diferenças são a variação menos a referência treinada.

**Conclusão: o treino não mostrou ganho de atendimento em nenhum degrau.** O que ele mudou foi a estabilidade: menos da metade dos comandos e, com 12 xApps, menos reversões.

![Satisfação, reversões e comandos com e sem treino](../figures/04_grafo_conhecimento/pr23_resultados.png)

Descrição: médias de cinco sementes. A marca é o veredito do MAPPO treinado contra o sem treino. Os comandos não têm veredito no pré-registro.

| Medida | Com treino: 6 / 8 / 10 / 12 xApps | Sem treino: 6 / 8 / 10 / 12 xApps |
| :-- | :-: | :-: |
| Satisfação | 0,677 / 0,678 / 0,675 / 0,669 | 0,681 / 0,677 / 0,680 / 0,682 |
| Reversões por execução | 1,0 / 2,0 / 0,8 / 1,2 | 3,8 / 2,2 / 3,8 / 10,0 |
| Comandos por execução | 18 / 17 / 16 / 17 | 38 / 38 / 42 / 46 |

Descrição: médias de cinco sementes. Reversões: "misto" com 6, 8 e 10 xApps e "pior" sem treino com 12 (+8,8).

- **Com 12 xApps, a não treinada fica um pouco acima em satisfação nas cinco sementes** (IC de 95 %: +0,003 a +0,025). A diferença cabe na margem, então o veredito é "igual".
- **Reversões com 6 e 10 xApps:** a diferença vem quase toda da semente 9905 (+12 e +15).

### O que o treino mudou (exploratório)

![O que a RDL sabe, a regra e quantos conflitos, com e sem treino](../figures/04_grafo_conhecimento/pr23_conhecimento_usado.png)

Descrição: conflitos nas 20 execuções de cada braço, 3.335 com treino e 2.041 sem. As linhas não somam o total: um conflito enviado à RDL-N2 aparece de novo no destino que teve.

- **Sem treino, quase metade volta à RDL-N1:** 912 dos 2.041 conflitos ficaram abaixo da confiança mínima, quase todos da família B (cota contra potência ou escalonador). O resultado sem treino é, em boa parte, o da RDL-N1.
- **Com treino, o MAPPO segura mais mudanças.** Nos 695 conflitos da família B que decidiu, ele fez sempre a mesma escolha: segurar a primeira ação. Uma regra fixa faria o mesmo, então menos comandos e menos reversões não provam aprendizado.
- **Entre B, C, D e E, só a E variou a escolha:** ação 1 em 1.161 conflitos e ação 2 em 297.
- **A repetição é o que mais leva conflito à RDL-N2:** 2.341 dos 3.335 foram só por ela, vista no grafo. Os outros 941 enviados passaram do limiar de complexidade.

### A ordem de chegada muda a escolha do MAPPO (exploratório)

![Mesmos pedidos, ordens diferentes, escolhas diferentes](../figures/04_grafo_conhecimento/pr23_conflito.png)

Descrição: três das cinco sementes com limiar 1,2, na primeira janela. Os pedidos são os mesmos; só a ordem de chegada muda, porque as xApps respondem em tempo real.

- **O que acontece:** com três pedidos de cota, o MAPPO tende a escolher o que chegou primeiro. Foi assim em quatro das cinco sementes; na 9905, venceu a RANSlicer, que chegou em terceiro, com confiança de 0,51.
- **Por que pesa:** a primeira cota aceita fica em vigor. Na semente 9901, a cota de 80 % levou a satisfação de 0,683 a 0,757. Sozinha, ela responde por quase toda a diferença do limiar 1,2; sem ela, a média é +0,006.
- **Quanto isso vale na referência:** com as xApps na ordem inversa, 3 das 1.742 janelas teriam outra decisão. Na RDL-N1, nenhuma. Medido por [`ordem_chegada_mappo.py`](../../scripts/closed_loop/ordem_chegada_mappo.py), com os dados em [JSON](../../reports/avaliacao/mappo_ordem_chegada_20261227.json).
- **Efeito na recontagem:** ela usa a ordem gravada, e por isso não previu a mudança da 9901. As exclusões continuam valendo: com 6, 8 e 10 xApps, nenhum conflito cai na faixa que só o limiar 1,2 alcança, e nenhuma decisão treinada teve confiança abaixo de 0,5.

A causa já era conhecida na Fase 2 (docs/05 §6): o modelo da família A em uso, `bbbef58d…`, aprendeu a posição do pedido, e não o conteúdo. Por isso, uma decisão de cota dele não deve ser lida como aprendizado. Os modelos com ordem fixa existem, mas não foram postos em uso. É o achado 119 em [docs/07](../07_certificacao_e_achados.md).

### Tentativas sem valor

| Execução | Motivo |
| :-- | :-- |
| referência, `S6Ex06` 9903, 1ª | falha de partida |
| referência, `S6Ex12` 9904, 1ª | falha de partida |
| referência, `S6Ex12` 9904, 2ª | uma janela decidida sem o aviso de várias xApps, aos 10,8 s |
| não treinada, `S6Ex08` 9903, 1ª | o NORI simulou os 30 s e abortou ao encerrar |

Descrição: as quatro foram repetidas com sucesso. Antes da emenda 1 houve ainda 3 execuções de referência e 2 de validação válidas, sem a família D, e 2 tentativas recusadas. Nenhuma entra no resultado.

### Limites

- **Não compara com a RDL-N1 sozinha.** A referência é a RDL hierárquica treinada. Os números do pré-registro 19 têm outras sementes e outra versão, e não servem de comparação.
- **Uma semente de treino por família e cinco de simulação.**
- **As reversões variam muito entre repetições.** No [pré-registro 19](19_s6e_escala_b2_b3.md), a mesma semente chegou a mudar 15. Aqui a queda com 12 xApps aparece nas cinco sementes (de 4 a 16), mas pede confirmação.
- **A RDL-N1 de dentro da hierárquica usa a nota de SLA original.** A nota medida, padrão da RDL-N1 desde 2026-12-24, só liga no braço `B3F`. Vale para as três variações, então a comparação entre elas não é afetada.
- **Vale para o commit `e09b8840`**, anterior à correção dos achados 117 e 118.

### Hashes completados depois da publicação

Descoberto em 2026-12-27, quando a auditoria da `main` reprovou as 45 execuções: 960 arquivos (os da pasta `ric/` e o `raw/closed_loop_log.jsonl`) estavam fora do `hashes.sha256`. Eles são gravados depois que o executor do ns-3 fecha a lista, e o passo que os acrescenta não foi feito nesta campanha.

- **Correção:** os hashes foram calculados dos arquivos originais da bancada e acrescentados à lista. Nenhuma linha nem arquivo anterior mudou.
- **Conferência:** todos os arquivos publicados batem com os originais, nas 45 execuções.
- **O que não prova:** estes 960 hashes atestam o conteúdo a partir desta data, e não desde o fim de cada execução.

Para refazer: [`comparar_pr23.py`](../../scripts/closed_loop/comparar_pr23.py) e [`figuras_pr23.py`](../../scripts/figuras_pr23.py).
