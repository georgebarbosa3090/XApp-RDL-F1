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

**Parte do servidor remoto.** A preencher depois da validação de 6, 8 e 12 xApps.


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

A ser anexado depois das execuções.
