# 19. S6E com 6 a 12 xApps: a perda da RDL-N1 cresce com a escala?

Registrado em 2026-12-23, antes da primeira execução.

**Por que esta campanha.** No [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md), a RDL-N1 atendeu pior que a prioridade fixa no S6, com muitos conflitos: 0,667 contra 0,718 de satisfação. Falta saber se essa perda cresce com o número de xApps. O S6E mantém a rede e o tráfego e muda só esse número.

**Origem.** É a campanha 5 da [ordem de 2026-12-23](../06_metodologia_e_resultados.md). O autor a antecipou no mesmo dia, com 5 sementes, em malha fechada, e a dividiu: 8 e 10 xApps no notebook, 6 e 12 no servidor remoto. O S6E do pré-registro 14 (B0 a B3) não terminou. Esta campanha não o completa nem usa os dados dele: o código é outro.

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | o do pré-registro 17: NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Propostas | malha fechada: vêm das xApps em execução, que leem o KPM a cada janela |
| Braços | `B2` (prioridade fixa) e `B3` (RDL-N1 em uso, sem as correções do pré-registro 18) |
| Cenários | `S6Ex08` e `S6Ex10` no notebook; `S6Ex06` e `S6Ex12` no servidor remoto |
| Sementes | 19101 a 19105, ainda não usadas |
| Execuções | 40: 20 em cada máquina |
| Ordem dos braços | alterna por semente: as ímpares começam por `B2`, as pares por `B3` |
| Validação antes | semente 19100, fora da comparação, só `B3`: 8 e 10 no notebook; 6, 8 e 12 no remoto |
| Duração | cerca de 17 h no notebook, pelos tempos da [validação do S6E](../06_metodologia_e_resultados.md); no remoto, não medida |

**Só `B2` e `B3`.** A perda do pré-registro 17 foi medida contra o `B2`. `B0` e `B1` dobrariam o tempo sem responder à pergunta. Sem a RDL-N2, como nos pré-registros 17 e 18.

**Duas máquinas.** `B2` e `B3` da mesma semente rodam sempre na mesma máquina, com o mesmo commit. A simulação para e espera cada decisão, então a velocidade da máquina não deveria mudar o resultado. A `S6Ex08` `B3` 19100 roda nas duas para conferir isso.

## Hipóteses e critério

As medidas e os vereditos são os do pré-registro 17: satisfação, com margem de 0,02, e reversões, com margem de 1. A diferença é `B3` menos `B2`, por semente.

| | Hipótese | Confirmada se |
| :-: | :-- | :-- |
| H19.1 | a RDL-N1 atende pior que a prioridade fixa | veredito "pior" na satisfação; uma resposta por degrau |
| H19.2 | a perda cresce de 6 para 12 xApps | a diferença com 12 menos a diferença com 6 é negativa nas cinco sementes, e a média é menor que −0,02 |
| H19.3 | nenhum comando inseguro do `B3` chega à RAN | zero na captura E2, nos quatro degraus |

- **H19.2 fica sem resposta** se a execução comum diferir em mais de 0,02 de satisfação entre as máquinas, ou se faltar algum degrau.
- **Reversões:** o veredito é informado e não decide nenhuma hipótese.
- **De 8 para 10 xApps:** a mudança da diferença é informada quando a parte do notebook terminar, sem teste.
- **Nada muda no padrão.** O resultado não troca o braço em uso.

A conta está em `scripts/closed_loop/comparar_pr19.py`, com testes, escrita antes das execuções.

## Limites conhecidos antes de rodar

- **O número de xApps não é a única mudança.** Cada degrau acrescenta xApps específicas. Uma perda maior com 12 pode vir da Rogue ou da RANSlicer, e não da quantidade.
- **A Rogue só existe com 12.** No `B2`, os pedidos dela dentro da faixa da mensagem chegam à RAN.
- **xApps caladas.** Na validação com `N12X`, Load Balancer, Traffic Steering derivada e MRO não propuseram nada. O relato conta as que propuseram, e não só as implantadas.
- **Poucas sementes.** Cinco bastam para os vereditos por margem, e não para um teste estatístico.
- **A satisfação junta eMBB e URLLC** (pesos 0,4 e 0,6). A mMTC fica fora da nota e é informada à parte.

## Regras de execução

- **Antes de cada execução:** bancada em ordem e rotas confirmadas.
- **Execução inválida ou interrompida:** repetida uma vez, com a mesma semente; a primeira fica em `runs_failed` e é informada. Se a simulação nem começou, não conta como tentativa. A [emenda 1](#emenda-1-2026-12-23) e a [emenda 2](#emenda-2-2026-12-24) abrem exceções.
- **Comparação:** um degrau só entra com as dez execuções válidas.
- **Análise em duas partes, por causa das duas máquinas:** a do notebook roda uma vez, quando 8 e 10 terminarem, e responde à H19.1 nesses degraus. A final roda uma vez, com as 40. A primeira não altera nada na parte que faltar.
- **Sem olhar no meio:** durante cada parte só se veem validade, tempo e disco.
- **Se faltar tempo no notebook:** a de 10 xApps sai inteira.

## Registro antes da comparação

**Parte do notebook.** Escrito em 2026-12-23, depois da validação e antes da semente 19101.

- **Commit:** `3cb827fecfb8de149c643e54fd6f31c00a82377d`, fixado pelo roteiro na primeira preparação. Vale até o fim, embora a `main` já tenha avançado.
- **Cluster:** k3s no WSL2, o mesmo da validação do S6E.
- **Simulador:** NORI v3.00 com os patches até o 0008. O 0009 (posições geográficas) não entra.
- **Emendas:** nenhuma até o começo da comparação; depois, a [emenda 1](#emenda-1-2026-12-23) e a [emenda 2](#emenda-2-2026-12-24).

| Validação (`B3`, semente 19100) | Situação | Tempo | Janelas | xApps que propuseram |
| :-- | :-- | --: | --: | :-- |
| `S6Ex08` | válida | 57 min 28 s | 149 | 6 de 8: IsacRadar, Traffic Steering, eMBB Throughput, CCO, Beamformer, EnergySaver |
| `S6Ex10` | válida | 49 min 20 s | 149 | 9 de 10: as seis acima, QSlice, MRO e UE Scheduler |

Descrição: só validade, tempo e quais xApps propuseram. A satisfação e as reversões da semente 19100 não foram calculadas.

- **Duração prevista:** cerca de 18 h para as 20 execuções.
- **Parada antes da primeira execução:** a bancada não ficou em ordem, porque o RtMgr não recebia a confirmação das rotas. O roteiro do notebook, que fica fora do repositório, passou a recriar os componentes RMR quando 3 min de espera não bastam. Foi preciso uma vez. No começo da comparação a parada se repetiu, porque o WSL desligou por ociosidade e a recriação subia todas as xApps ao mesmo tempo. O roteiro passou a subir uma por vez ([achado 109](../07_certificacao_e_achados.md)). Nenhuma execução foi perdida, e o código da RDL não mudou.

**Parte do servidor remoto.** Escrito em 2026-12-24, depois da validação e antes da semente 19101 nesta máquina.

- **Commit:** `3cb827fecfb8de149c643e54fd6f31c00a82377d`, o mesmo do notebook, fixado pelo roteiro na primeira preparação.
- **Cluster:** kubeadm no WSL2 (Kubernetes 1.36.7), o mesmo dos pré-registros 18 e 22.
- **Simulador:** NORI v3.00, commit `736914c3`, com os patches 0002, 0003, 0005, 0006 e 0007. O 0008, presente no notebook, não está aqui. Ele só espera 10 s de relógio real antes da primeira janela, com a simulação parada. Nesta máquina, quem espera as rotas é a sonda, que assina por último.
- **Braço `B3`:** o termo de SLA original, como registrado. A troca do padrão para o `B3F`, feita em 2026-12-24 em outro ramo, não entra neste commit.
- **Emendas:** a [emenda 1](#emenda-1-2026-12-23) vale aqui. O roteiro não faz a terceira tentativa sozinho; se for preciso, ela será feita à mão, depois das outras execuções e antes da análise.

| Validação (`B3`, semente 19100) | Situação | Tempo | Janelas | xApps que propuseram |
| :-- | :-- | --: | --: | :-- |
| `S6Ex06` | válida | 39 min 12 s | 149 | 5 de 6: IsacRadar, Beamformer, CCO, EnergySaver e QSlice; Load Balancer calada |
| `S6Ex08` | válida | 36 min 48 s | 149 | 6 de 8, as mesmas seis do notebook |
| `S6Ex12` | válida | 39 min 13 s | 149 | 11 de 12; MRO calada |

Descrição: só validade, tempo e quais xApps propuseram. A satisfação e as reversões da semente 19100 não foram calculadas. As três valeram na primeira tentativa.

- **Duração prevista:** cerca de 13 h para as 20 execuções.
- **Resultado do notebook:** foi publicado às 20:38, antes desta validação. O desenho, as medidas e as regras desta parte são os registrados em 2026-12-23, e nada mudou por causa dele.


### Emenda 1 (2026-12-23)

Aprovada pelo autor e escrita às 23:00, com a campanha do notebook em andamento e nenhuma execução válida da comparação.

**O que aconteceu.** A `S6Ex08` `B2` 19101 falhou nas duas tentativas permitidas. Nas duas, a simulação foi até o fim (30 s, 149 janelas, nenhuma sem decisão), e o programa do ns-3 quebrou ao encerrar (`corrupted double-linked list`, SIGABRT). É o [achado 110](../07_certificacao_e_achados.md), sem causa conhecida. Pela regra original, a `S6Ex08` inteira sairia da comparação.

**O que muda.** Uma execução ganha uma **terceira e última tentativa**, com a mesma semente, se as duas primeiras:

- simularam até o fim, com todas as janelas decididas;
- só foram reprovadas pela quebra ao encerrar.

- **Quando:** depois de todas as outras execuções daquela máquina, e antes da análise.
- **Se a terceira falhar:** o degrau sai da comparação, como na regra original.
- **Onde vale:** nas duas máquinas e nos dois braços. O roteiro do servidor remoto ainda não faz a terceira tentativa sozinho.

**O que não muda.** Sementes, braços, medidas, margens, hipóteses e commit. As duas tentativas quebradas continuam sem valor, ficam guardadas em `runs_failed` e serão informadas no resultado.

**O que se sabia ao decidir.** Validade, tempo, janelas, propostas por xApp e controles enviados e confirmados das duas tentativas. Nem a satisfação nem as reversões foram calculadas.

**Limite.** A quebra apareceu nas duas tentativas do `B2` e em nenhuma das duas execuções `B3` da validação. Se ela depender do braço, repetir só quem quebra pode favorecer um deles. O resultado informará as quebras por braço.

### Emenda 2 (2026-12-24)

Aprovada pelo autor e escrita à tarde, com a campanha do notebook em andamento e 12 das 20 execuções válidas.

**O que aconteceu.** A `S6Ex10` `B2` 19102 usou as duas tentativas sem valer:

- **primeira:** simulou até o fim (30 s, 149 janelas, nenhuma sem decisão) e quebrou ao encerrar, como na emenda 1;
- **segunda:** o notebook passou para a bateria às 09:13 e ficou suspenso das 09:15 às 13:15. Ao voltar, a simulação parou em 13,8 s, porque a RDL não respondeu à janela em 30 s.

A emenda 1 não cobre esse caso, porque a segunda tentativa não foi até o fim. Pela regra original, a `S6Ex10` inteira sairia da comparação.

**O que muda.** Só a `S6Ex10` `B2` 19102 ganha uma **terceira e última tentativa**, com a mesma semente e o mesmo commit, depois das outras execuções e antes da análise. Se ela falhar, o degrau sai da comparação.

**O que não muda.** Sementes, braços, medidas, margens, hipóteses e commit. As duas tentativas sem valor ficam em `runs_failed` e serão informadas no resultado.

**O que se sabia ao decidir.** Validade, tempo, janelas, propostas por xApp e controles enviados e confirmados de algumas execuções. Nem a satisfação nem as reversões foram calculadas ou comparadas.

**Limite.** A suspensão não depende do braço, mas a quebra ao encerrar pode depender: até aqui foram quatro, todas no `B2` e nenhuma no `B3`. O resultado informará as quebras por braço.

### Emenda 3 (2026-12-25)

Pedida pelo autor e escrita às 11:15, com a parte do servidor remoto em andamento: 17 das 20 execuções válidas e a `S6Ex12` `B2` 19104 rodando. Vale só para o servidor remoto.

**O que muda.** O NORI desta máquina recebe os patches 0008 (espera as rotas) e 0009 (posições geográficas) entre os pares das sementes 19104 e 19105. Só a semente 19105 da `S6Ex12`, nos dois braços, roda com eles. Dentro de cada semente, `B2` e `B3` usam o mesmo programa.

**Por que não deve mudar o resultado:**

- **0008:** espera 10 s de relógio real antes da primeira janela, com a simulação parada. O notebook já usa.
- **0009:** só age em cenário com `radio.coordenadas` igual a `geograficas`. O S6E usa canal `UMa`, em metros, e segue com as mesmas contas e os mesmos sorteios.

Isso foi verificado lendo o código, e não com execuções repetidas nos dois programas. O registro dizia que o 0009 não entraria nesta campanha, e o documento da bancada previa a troca só depois dela. A mudança é uma decisão do autor.

**Tentativas sem valor até aqui, nesta máquina:** quatro, todas repetidas com sucesso na segunda vez.

| Execução | Motivo |
| :-- | :-- |
| `S6Ex06` `B2` 19101 | faltaram assinaturas KPM em 180 s; a simulação não começou |
| `S6Ex12` `B2` 19101 | 5 janelas decididas sem o aviso de todas as xApps, desde a primeira; fila SCTP do E2Term cheia |
| `S6Ex12` `B3` 19101 | 9 janelas decididas sem o aviso de todas as xApps, desde a primeira |
| `S6Ex12` `B3` 19103 | 5 janelas decididas sem o aviso de todas as xApps, desde a primeira |

As três com 12 xApps têm o sinal que o 0008 procura evitar: no começo da simulação, uma xApp ainda não avisava. Nenhuma quebrou ao encerrar.

**Correção ao registro.** O 0007 compilado nesta máquina é o texto anterior ao do commit fixado. A diferença está só nas mensagens do programa, em português aqui e em inglês no commit.

**O que não muda.** Sementes, braços, medidas, margens, hipóteses, critérios e o commit da RDL.

**O que se sabia ao decidir.** Validade, tempo e motivo das tentativas sem valor. Nem a satisfação nem as reversões desta máquina foram calculadas, e o resultado do notebook não foi lido.

**No resultado.** As diferenças aparecem por semente, e a conta das hipóteses com 12 xApps será informada também sem a semente 19105.

## Execução

No servidor remoto, depois da comparação do pré-registro 18, com a fila 1 livre:

```bash
bash scripts/campanha_pr19.sh validar       # semente 19100
bash scripts/campanha_pr19.sh comparar      # as 20; rodar de novo retoma de onde parou
```

Análise, com as execuções das duas máquinas numa pasta:

```bash
python scripts/closed_loop/comparar_pr19.py --json resultado.json --comum <notebook>/pr19_S6Ex08_B3_seed19100 <remoto>/pr19_S6Ex08_B3_seed19100 <pasta>/pr19_S6Ex*_seed1910[1-5]
```

## Resultado

### Parte do notebook: 8 e 10 xApps

Escrito em 2026-12-24. A campanha terminou às 20:24, com **20 de 20 execuções válidas**, e a análise desta parte rodou uma única vez, às 20:30. Dados: [resultado por execução](../../reports/avaliacao/rdl_n1_pr19_notebook_20261224.json).

| | Resultado | Em números |
| :-: | :-- | :-- |
| H19.1, 8 xApps | **refutada** | satisfação "igual": −0,009 (IC de 95 %: −0,017 a −0,002) |
| H19.1, 10 xApps | **refutada** | satisfação "igual": −0,007 (IC de 95 %: −0,015 a +0,001) |
| H19.2 | sem resposta | faltam 6 e 12 xApps, no servidor remoto |
| H19.3 | sem resposta | zero comando inseguro do `B3` em 8 e 10; faltam 6 e 12. O `B2` também teve zero |

Descrição: hipóteses do pré-registro. As diferenças são `B3` menos `B2`.

| Medida | `B2`, 8 xApps | `B3`, 8 xApps | `B2`, 10 xApps | `B3`, 10 xApps |
| :-- | --: | --: | --: | --: |
| Satisfação, média | 0,699 | 0,690 | 0,696 | 0,689 |
| Reversões, soma das cinco sementes | 17 | 5 | 32 | 4 |
| Propostas | 245 | 463 | 286 | 462 |
| Aceitas | 206 | 165 | 243 | 182 |
| xApps que propuseram | 7 | 7 | 8 | 8 |
| Decisão, média das medianas (ms) | 0,86 | 3,87 | 0,85 | 3,99 |

Descrição: médias e somas das cinco sementes. No `B2`, as propostas não aceitas ficam sem destino registrado (39 e 43); no `B3`, todas têm destino e motivo.

- **A perda não passou da margem.** A RDL-N1 ficou abaixo da prioridade fixa em nove das dez comparações e empatou em uma, sempre por menos de 0,02. Há uma perda pequena, mas não a perda "pior" que a hipótese previa.
- **Onde está a diferença:** no eMBB (0,279 contra 0,302 da demanda atendida com 8 xApps; 0,277 contra 0,295 com 10). O URLLC ficou igual, em 0,964.
- **Reversões:** "misto" com 8 xApps, porque uma semente piorou em 1, e "melhor" com 10 (média de −5,6). Quase todo o ganho com 10 vem da semente 19101 (−21), e o intervalo de confiança inclui o zero.
- **De 8 para 10 xApps:** a diferença de satisfação mudou +0,002 (IC de 95 %: −0,009 a +0,013). Não há sinal de que a perda cresça nesse trecho.
- **Recusas do `B3`:** 298 com 8 xApps (274 por arbitragem e 24 pela trava de tempo) e 280 com 10 (258 e 22).

**Tentativas sem valor: 5, todas do `B2`.** Quatro simularam até o fim e quebraram ao encerrar; uma foi interrompida pela suspensão do notebook. No `B3`, nenhuma das 10 execuções quebrou, nem as duas de validação. No [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md), porém, a mesma quebra atingiu os quatro braços, então ela não é exclusiva do `B2`.

**A repetição mudou o resultado? (exploratório, calculado depois da análise)**

| Tentativa do `B2` | Satisfação | Reversões | Na repetição válida |
| :-- | --: | --: | :-- |
| 8 xApps, 19101, primeira | 0,673 | 14 | 0,673 e 4 |
| 8 xApps, 19101, segunda | 0,676 | 19 | 0,673 e 4 |
| 10 xApps, 19101, primeira | 0,671 | 10 | 0,666 e 24 |
| 10 xApps, 19102, primeira | 0,689 | 4 | 0,694 e 4 |

Descrição: as quatro tentativas que simularam até o fim, com os dados que deixaram, contra a execução que valeu.

- **Satisfação:** varia no máximo 0,005 entre tentativas. O veredito seria "igual" com qualquer uma delas.
- **Reversões:** variam até 15 com a mesma semente. Com 8 xApps, o veredito passaria de "misto" para "melhor" com qualquer das tentativas quebradas. Com 10, continuaria "melhor". A causa da variação não foi isolada, e ela impede concluir sobre reversões com cinco sementes.

**Limites.** A Traffic Steering derivada não propôs nada nos dois degraus, nem o Load Balancer com 10: contam as 7 e 8 xApps que propuseram, e não as 8 e 10 implantadas. O S6 do pré-registro 17 deu perda de 0,051; a causa de aqui ela ser menor não foi isolada.

### Parte do servidor remoto: 6 e 12 xApps, e análise final

Escrito em 2026-12-25. A parte terminou às 12:48, com **20 de 20 execuções válidas**, e a análise final rodou uma vez, com as 40. Dados: [resultado por execução](../../reports/avaliacao/rdl_n1_pr19_resultado_20261225.json).

| | Resultado | Em números |
| :-: | :-- | :-- |
| H19.1, 6 xApps | **refutada** | satisfação "igual": −0,002 (IC de 95 %: −0,005 a +0,001) |
| H19.1, 12 xApps | **refutada** | satisfação "melhor": +0,089 (IC de 95 %: +0,033 a +0,145); a RDL-N1 vence nas cinco sementes |
| H19.2 | **sem resposta, pela regra** | falta comparar a execução comum do notebook. A mudança de 6 para 12 é de +0,091, positiva nas cinco sementes: o contrário do previsto |
| H19.3 | **confirmada** | zero comando inseguro do `B3` nos quatro degraus. O `B2` deixou passar 26 com 12 xApps |

Descrição: hipóteses do pré-registro. As diferenças são `B3` menos `B2`.

![Satisfação e reversões por degrau](../figures/04_grafo_conhecimento/pr19_resultados.png)

Descrição: médias de cinco sementes em cada braço. A marca acima das barras é o veredito da RDL-N1 contra a prioridade fixa; "igual" quer dizer diferença dentro da margem de 0,02.

| Medida | `B2`, 6 xApps | `B3`, 6 xApps | `B2`, 12 xApps | `B3`, 12 xApps |
| :-- | --: | --: | --: | --: |
| Satisfação, média | 0,697 | 0,695 | 0,654 | 0,743 |
| Reversões, soma das cinco sementes | 26 | 6 | 212 | 2 |
| Demanda atendida, eMBB | 0,297 | 0,291 | 0,258 | 0,445 |
| Demanda atendida, URLLC | 0,963 | 0,964 | 0,918 | 0,941 |
| Demanda atendida, mMTC (fora da nota) | 0,938 | 0,939 | 0,873 | 0,932 |
| Propostas | 231 | 422 | 951 | 1.108 |
| Aceitas | 207 | 168 | 833 | 89 |
| xApps que propuseram | 6 | 5 | 12 | 11 |
| Decisão, média das medianas (ms) | 0,49 | 2,57 | 0,50 | 2,33 |

Descrição: médias e somas das cinco sementes. A Load Balancer não propôs com 6 xApps no `B3`; com 12, faltou a Traffic Steering. No `B2`, as propostas não aceitas ficam sem destino registrado (24 e 118).

#### O conflito com a xApp invasora

![Pedidos da Rogue nos dois braços](../figures/04_grafo_conhecimento/pr19_conflito.png)

Descrição: os 75 pedidos da Rogue nas cinco sementes com 12 xApps, o que cada braço fez com eles e o estado médio da rede. As setas mostram a sequência, e não uma causa medida em separado.

- **A Rogue só existe com 12 xApps.** Ela pede potência de 45 e 5 dBm e cota de 150 % na célula 0. A prioridade fixa aceitou os 75 pedidos; os 25 de cota não cabem na mensagem E2 e não saíram.
- **Efeito provável:** com o `B2`, a célula 0 ficou em média a 40 dBm, e as outras, perto de 7 dBm. Com o `B3`, todas ficaram perto de 10 dBm. Mais potência numa só célula é mais interferência nas vizinhas.
- **O que isso não prova.** De 10 para 12 xApps entram a Rogue e a RANSlicer juntas. O ganho de satisfação combina com a proteção contra a Rogue, mas esta campanha não separa as duas.

#### O conhecimento que a RDL usou com 12 xApps

![Regras usadas com 12 xApps](../figures/04_grafo_conhecimento/pr19_conhecimento_usado.png)

Descrição: o que a RDL-N1 sabia, a regra e quantos pedidos cada regra recusou nas cinco sementes. Os 1.019 recusados e os 89 aceitos somam as 1.108 propostas.

- **Sem a semente 19105**, que rodou com os patches 0008 e 0009 (emenda 3), nada muda: +0,089 com 12 xApps, e +0,091 de 6 para 12.
- **Tentativas sem valor: 4**, listadas na emenda 3. Depois dela, nenhuma. Nenhuma quebrou ao encerrar.
- **Limite das duas máquinas:** as execuções brutas do notebook não estão no repositório. A análise final usa o resultado por execução que ele publicou.
- **Para fechar a H19.2:** publicar a `pr19_S6Ex08_B3_seed19100` do notebook. Se a satisfação dela diferir em até 0,02 da rodada aqui, a H19.2 fica refutada; se não, sem resposta. Ela não pode ser confirmada.
