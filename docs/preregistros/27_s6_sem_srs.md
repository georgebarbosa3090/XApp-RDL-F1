# 27. O S6 sem SRS: a regra ajustada à rede contra a prioridade estática

Registrado em 2026-12-27, antes de qualquer execução.

**Por que esta campanha.** No [pré-registro 26](26_regra_ajustada_30_sementes.md), o simulador abortou em 4 das 20 sementes do S6 com a regra ajustada (`B3F`), nas duas tentativas de cada uma. Com isso, a comparação do S6 fica incompleta.

**A causa das quebras.** O SRS é o sinal de sondagem que cada usuário envia para a antena medir o canal de subida. O 5G-LENA v5.1 recebe um SRS por vez em cada célula. Depois de vários handovers seguidos, dois usuários podem enviar o SRS ao mesmo tempo na célula de destino, e o programa aborta. S2, S4, S5 e S6E já rodam com o SRS desligado por esse motivo ([03](../03_cenarios_e_conflitos.md)). O S6 ficou sem o ajuste.

**Perguntas.**

1. Desligar o SRS acaba com as quebras do S6?
2. Sem as quebras, a regra ajustada atende pior que a prioridade estática no S6?

**O resultado do pré-registro 26 não muda.** Nele, o S6 continua com o SRS ligado e com as sementes que faltam.

## O que já se viu

Do S6 do pré-registro 26 foram vistos só validade, duração, mensagens de erro e contagem de controles. **Satisfação e reversões não foram abertas.**

**Emenda de 2026-12-27, antes de qualquer execução.** Depois deste texto, foram abertas a vazão, o atraso, a potência e as trocas de célula do S6 daquela campanha. A maior parte das trocas chamadas aqui de handover é queda do enlace: a célula fica 2 s com potência baixa, por causa da trava de 1 s da RDL (achado 119, no documento 07). A vazão da RDL é igual à do `B2` antes da primeira troca e menor depois (10,1 contra 17,6 Mb/s). A resposta provável da pergunta 2 já é conhecida, e as hipóteses não mudam.

| Semente (`B3F`) | Handovers antes da quebra | Instante | Erro |
| :-: | :-: | --: | :-- |
| 26001 | 23 | 15,08 s | `Not allowed state for starting SRS reception` |
| 26011 | 21 | 5,65 s | `Cannot TX while RX` |
| 26013 | 9 | 15,64 s | `Not allowed state for starting SRS reception` |
| 26020 | 16 | 11,65 s | `Not allowed state for starting SRS reception` |

Descrição: cada semente quebrou no mesmo instante nas duas tentativas. Nenhuma execução do `B2` parou por esses erros.

**As quebras não são sorteio neutro.** Elas só aparecem depois de handovers, e por isso atingem um braço só. Comparar apenas as sementes que sobraram favoreceria ou prejudicaria o `B3F` sem que se soubesse quanto.

Dos registros anteriores, com o SRS ligado, já se conhece a satisfação do S6: o `B3` ficou 0,051 abaixo do `B2` no [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md) (cinco sementes) e com 0,71 contra 0,73 no [pré-registro 18](18_correcoes_rdl_n1.md) (cinco sementes).

## Desenho

| Item | Valor |
| :-- | :-- |
| Mudança | `"srs": false` em `simulations/nori/cenarios/S6.json`; nada mais na rede, no tráfego ou nas xApps |
| Código da RDL | o mesmo do pré-registro 26: o ramo parte de `5d47d46e` e não muda `src/`; sem as correções dos achados 117 e 118 |
| Caminho | o do pré-registro 26: NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Onde e quando | no notebook, depois da parte do notebook do pré-registro 26 |
| Braços | `B2` (prioridade estática) e `B3F` (regra ajustada à rede) |
| Sementes | 27001 a 27030, nunca usadas |
| Execuções | 60, com os braços alternados por semente |
| Validação antes | semente 27000, `B2` e `B3F`, fora da comparação |
| Duração prevista | cerca de 7 h, pelos tempos do S6 no pré-registro 26 |

**Por que as 60 são novas.** Desligar o SRS muda o rádio simulado. As execuções com e sem SRS não se misturam, nem na conta descritiva.

**Por que o mesmo código.** O S6 daqui fica ao lado dos outros cenários do pré-registro 26. Trocar também a arbitragem impediria saber o que causou a diferença. As correções exigem campanha própria.

**Por que 30 sementes.** É o número do pré-registro 26, e não as cinco habituais.

## Medidas, hipóteses e critério

Satisfação e reversões são as do pré-registro 17. A diferença é `B3F` menos `B2`, por semente. Os vereditos (melhor, pior, igual e inconclusivo, com margem de 0,02 e intervalo de 95 %) são os do pré-registro 26.

| | Hipótese | Confirmada se | Refutada se |
| :-: | :-- | :-- | :-- |
| H27.1 | sem SRS, o S6 não aborta no meio | as 60 são válidas e nenhuma tentativa abortou por erro do simulador | alguma abortou |
| H27.2 | a regra ajustada não atende pior que a prioridade estática | "melhor" ou "igual" na satisfação | "pior" |
| H27.3 | sem disputa de cota entre fatias, saber o estado da rede não muda a decisão | o `B3`, refeito sobre os registros do `B3F`, escolhe o mesmo em todas as janelas | muda em alguma |

Descrição: um "inconclusivo" na H27.2 é relatado assim, sem confirmar nem refutar. Execução que falta deixa a hipótese sem resposta.

**Abortou por erro do simulador:** a RDL já tinha decidido mais de uma janela, e o ns-3 parou com erro fatal (`msg=` no registro). A quebra ao encerrar, com a simulação completa, já vista no S6 do pré-registro 17, invalida a execução e é informada, mas não conta aqui.

**Informado, sem decidir hipótese:** a diferença de reversões, as tentativas que abortaram, com a mensagem de cada uma, e os comandos inseguros do `B3F` na captura. O esperado é nenhum comando inseguro; qualquer um vai para o resumo.

A conta está em `scripts/closed_loop/comparar_pr27.py`, com testes, escrita antes das execuções. Ela recusa execução com o SRS ligado.

## O que se espera

- **H27.1:** confirmada para o erro de SRS. Se a chance de quebra continuasse em 4 de 20, trinta sementes sem nenhuma teriam probabilidade de cerca de 0,1 %. Para o `Cannot TX while RX` não há previsão: a relação dele com o SRS não foi verificada.
- **H27.2:** refutada ou inconclusiva. Nas duas campanhas anteriores a regra fixa ficou abaixo da prioridade estática.
- **H27.3:** confirmada, como nas decisões já refeitas do S6.

## Limites conhecidos antes de rodar

- **Uma rede real usa SRS.** Desligá-lo contorna um defeito do simulador e não representa uma configuração de operação.
- **Não se sabe quanto o SRS muda o serviço no S6.** Por isso, os números daqui não se comparam com os do S6 dos pré-registros 17, 18 e 26.
- **O resultado vale para a RDL-N1 sem as correções dos achados 117 e 118**, que já estão na `main`.

## Regras de execução

São as do [pré-registro 26](26_regra_ajustada_30_sementes.md#regras-de-execução), com estas diferenças:

- **Causa externa não gasta tentativa.** Queda de energia, desligamento da máquina ou do WSL e bancada fora de ordem, com no máximo uma janela decidida no último caso. A causa é anotada em [Registro antes da comparação](#registro-antes-da-comparação) antes de repetir, com a mesma semente. São no máximo três repetições por execução.
- **Parada antecipada:** se uma execução gastar as duas tentativas, a campanha para, porque a comparação já não teria todas as sementes.
- **Validação:** as duas execuções precisam ser válidas, com o SRS desligado no cenário gravado. Satisfação e reversões não são abertas.
- **Análise:** uma vez, com a campanha encerrada.

## Registro antes da comparação

| Item | Valor |
| :-- | :-- |
| Commit | `a510acb5` |
| Validação | semente 27000, válida nos dois braços, com o SRS desligado. O `B3F` gastou uma tentativa: a xApp `qslice` não recebeu o KPM da célula 3 (achado 112), a RDL parou, e a simulação foi encerrada aos 2 s por falta de resposta. Não é erro do simulador nem semente da comparação, então fica fora da H27.1 |
| Emendas | 1, abaixo, de 2026-12-28, antes de qualquer execução |
| Interrupções por causa externa | nenhuma. Uma pausa entre execuções, das 07:26 às 07:54, para compactar o disco do WSL; nenhuma tentativa gasta |

### Emenda 1 (2026-12-28, antes de qualquer execução): NORI com o patch 0010

- **O que muda:** as 60 execuções e a validação usam o NORI v3.00 com o patch 0010, além dos patches 0002, 0003, 0005, 0006, 0007 e 0008. Ele corrige a quebra do ns-3 ao encerrar (achado 110), que gastou duas tentativas na campanha do pré-registro 31.
- **Por que não muda a comparação:** os dois braços usam o mesmo programa, do começo ao fim. No teste do patch, cinco execuções do S6 com a semente 31000 deram os mesmos resultados do NORI sem ele, por hash.
- **O que não muda:** hipóteses, critério, sementes, braços e regras de execução.
- **A mais, sem decidir nada:** o programa mostra no fim a contagem de referências dos nós das células. As 60 execuções também servem para ver se a quebra volta.
- **Patch:** ramo `fix/nori-quebra-ao-encerrar`, sha256 `f1c620de4833ebbb27aa186ca06ef338e653b486be9dd5555c34c35432140421`.

## Resultado (2026-12-28)

60 de 60 execuções válidas, todas na primeira tentativa, no commit `a510acb5`. A análise rodou uma vez, no fim.

**Sem o SRS, o S6 roda até o fim, e a RDL atende um pouco pior que a prioridade estática.**

| | Hipótese | Resultado |
| :-: | :-- | :-- |
| H27.1 | sem SRS, o S6 não aborta no meio | **confirmada**: nenhum aborto nas 60 |
| H27.2 | a regra ajustada não atende pior que a prioridade estática | **refutada**: "pior", −0,021 em média, intervalo de 95 % de −0,041 a −0,001 |
| H27.3 | saber o estado da rede não muda a decisão | **confirmada**: o `B3` escolheria o mesmo em todas as janelas das 30 execuções |

| Média das 30 sementes | `B2` | `B3F` |
| :-- | --: | --: |
| Satisfação | 0,726 | 0,705 |
| Vazão (Mb/s) | 17,8 | 17,3 |
| Atraso médio (ms) | 139 | 147 |
| Reversões por execução | 11,4 | 7,2 |
| Comandos inseguros, no total | 0 | 0 |
| Perdas de célula, no total | 0 | 71 |

Descrição: valores por semente no [JSON da análise](../../reports/avaliacao/rdl_n1_pr27_resultado_20261228.json) e decisões refeitas em [outro JSON](../../reports/avaliacao/rdl_n1_pr27_refeitas_20261228.json).

### O alcance do veredito

- **A diferença é pequena e está na borda.** A média passa da margem de 0,02 por 0,001, e o intervalo quase toca o zero.
- **Mas o sentido é consistente:** a RDL ficou abaixo do `B2` em 24 das 30 sementes, com mediana de −0,019. Duas sementes em que ela ganhou muito (27014, +0,17; 27020, +0,08) puxam a média para cima.
- **As reversões são menos no `B3F`,** 4,3 a menos por execução (intervalo de 1,3 a 7,2). O arquivo da análise chama isso de "pior": é erro de rótulo. A regra de "melhor" e "pior" foi escrita para a satisfação, em que mais é melhor, e a conta a usou também nas reversões, em que menos é melhor. As reversões não decidem hipótese, e o arquivo fica como saiu.

### Por que a RDL atende pior (descritivo, visto depois dos dados)

É o achado 119: a célula corta a potência, a volta demora, e ela perde todos os UEs de uma vez.

| | `B2` | `B3F` |
| :-- | --: | --: |
| Execuções com alguma célula perdida | 0 de 30 | 29 de 30 |
| Vazão antes da primeira troca de célula (Mb/s) | 17,02 | 16,97 |
| Vazão depois (Mb/s) | 17,77 | 17,15 |

Descrição: vazão entregue aos 30 UEs, medida fim a fim, nos mesmos instantes nos dois braços; 29 pares, porque a RDL da semente 27022 não perdeu célula nem trocou UE. Contada com o `perdas_celula.py` do ramo do pré-registro 31; [números](../../reports/avaliacao/rdl_n1_pr27_perdas_celula_20261228.json).

- **O dano é menor do que se dizia.** A emenda de 2026-12-27 fala em 10,1 contra 17,6 Mb/s depois da primeira troca. Esse número vinha do KPM, que está errado nesse ponto: os UEs se reconectam em outra célula e voltam a receber dados, mas o KPM informa vazão zero para eles (achado 122). A medida fim a fim mostra 0,6 Mb/s a menos, e não 7,5.
- **As xApps e a RDL veem esse KPM errado.** Quanto isso mudou as decisões não foi medido.
- **O SRS não era a causa.** Com ele desligado, as perdas continuam.
- **A regra ajustada também não é.** O `B3` decidiria igual (H27.3). O que segura a volta é a trava de 1 s, junto com a disputa entre xApps.
- **Há uma correção em teste.** No [pré-registro 31](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/feat/volta-na-disputa/docs/preregistros/31_volta_na_disputa_s6.md), com cinco sementes, o `B3FRD` reduziu as perdas de 11 para 2 e empatou com o `B2`. Continua desligado.

### O NORI com o patch 0010

Nenhuma quebra ao encerrar nas 60 execuções nem nas duas válidas da validação, e a mesma contagem de referências (45 por célula) em todas. Se a chance de quebra continuasse em 1 a cada 10, 62 sem nenhuma teriam probabilidade de cerca de 0,1 %.

## Execução

O roteiro do notebook é o `cluster-leve/campanha_srs.sh`. Foi ensaiado fora do cluster, com execuções fictícias: espera, falha, causa externa, retomada, prazo e análise.

```bash
bash cluster-leve/campanha_srs.sh conferir     # só lê: commit, cenário, plano, sementes e campanhas anteriores
bash cluster-leve/campanha_srs.sh tudo         # espera os pré-registros 26 e 28, valida, roda as 60 e analisa
bash cluster-leve/campanha_srs.sh situacao     # válidas por braço e causa de cada tentativa sem valor
```

- **Se a campanha parar antes das 60:** a análise só roda por ordem do autor. O que falta fica "sem resposta"; um aborto já visto refuta a H27.1.
- **Tentativa anulada por causa externa:** se nela o simulador abortou por erro próprio, ela não gasta tentativa, mas conta na H27.1. O roteiro avisa.
- **Prazo de segurança:** 17/01/2027, às 23:59, o mesmo do pré-registro 28.

As etapas, uma a uma:

```bash
python scripts/closed_loop/comparar_pr27.py --plano      # as 60, na ordem: <cenário> <braço> <semente>
bash scripts/run_nori3.sh S6 <braço> <semente> pr27      # uma execução
python scripts/closed_loop/refazer_b3f.py --braco B3 --json refeitas.json experiments/runs/pr27_S6_B3F_seed270*
python scripts/closed_loop/comparar_pr27.py --refeitas refeitas.json --falhas experiments/runs_failed --json resultado.json experiments/runs/pr27_S6_*
```
