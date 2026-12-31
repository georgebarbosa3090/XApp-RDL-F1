# 16 — S8 no RIC real: a regra com medidas é melhor que a regra em uso?

Registrado em 2026-12-17, antes da primeira execução. Teste para decidir se a RDL-N2 troca de regra na disputa de teto de PRB. Não é campanha para publicação.

**Por que este teste.** No [pré-registro 15](15_s8_tres_bracos.md), a regra em uso manteve 90 % na S8D com a URLLC mal atendida. Ela calcula a vazão pela eficiência média da célula, que erra quando as fatias estão em feixes diferentes. A regra com medidas (Fase 2, docs/05 §9) usa o que cada fatia já recebeu com outros tetos. Nas execuções gravadas ela corrige o erro, mas foi feita a partir dessas mesmas execuções. Falta vê-la em sementes novas e numa carga que não serviu ao desenvolvimento.

**Pergunta.** A regra com medidas melhora as cargas em que os UEs estão em feixes diferentes, sem piorar as outras?

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| xApps | as quatro do pré-registro 15: `qslice`, `embb_throughput`, `isac_radar` e `ranslicer`, com os parâmetros de fábrica |
| Braços | `N12R`: RDL-N1 e RDL-N2 com a regra em uso. `N12RM`: o mesmo, com a regra com medidas (`regra_medida`) |
| Cargas | `S8`, `S8B`, `S8C` e `S8D`, do pré-registro 15, e `S8E`, nova |
| Sementes | 18101 a 18105, pareadas, com a ordem dos braços alternada: 50 execuções |
| Validação antes | semente 18100, fora da comparação: `S8D` e `S8E` no braço `N12RM` |
| Duração | cerca de 3 h 45 min, pelo ritmo das 60 execuções do pré-registro 15 (4 h 30 min) |

Os dois braços têm o mesmo roteador, o mesmo KPM e as mesmas opções. Muda só a conta da regra. O modelo e a RDL-N1 sozinha não entram: a pergunta é entre as duas regras.

| Carga | eMBB | URLLC | Posição dos UEs | Papel |
| :-- | :-- | :-- | :-- | :-- |
| S8 | 1 UE, 300 Mb/s | 300 Mb/s | mesma direção, distâncias diferentes | não piorar |
| S8B | 1 UE, 300 Mb/s | 100 Mb/s | mesma direção, distâncias diferentes | não piorar |
| S8C | 3 UEs, 80 Mb/s cada | 60 Mb/s | mesmo ponto, um feixe só | não piorar: o certo é recusar os 40 % |
| S8D | 3 UEs, 80 Mb/s cada | 60 Mb/s | quatro pontos, três direções da eMBB | caso em que a regra em uso errou |
| S8E | 2 UEs, 150 Mb/s cada | 90 Mb/s | três direções | carga que não serviu ao desenvolvimento |

A S8E nunca rodou no NORI. Posições e ofertas foram escolhidas sem simular, só para diferir da S8D.

## Medida e critério

**Medida:** a do pré-registro 15. Satisfação ponderada = 0,6 × URLLC + 0,4 × eMBB, do segundo 2 ao fim. Junto, sem decidir nada: vazão por fatia, segundos em cada teto, número de controles e quem decidiu cada disputa.

**Comparação, por carga,** com a diferença `N12RM` − `N12R` em cada semente:

| Veredito | Condição |
| :-- | :-- |
| melhor | média acima de 0,02 e nenhuma semente abaixo de −0,02 |
| pior | média abaixo de −0,02 e nenhuma semente acima de 0,02 |
| misto | há semente acima de 0,02 e semente abaixo de −0,02 |
| igual | os demais casos |

O critério não exige o mesmo sinal nas cinco sementes, como o do pré-registro 15. As duas regras só diferem quando a em uso erra, então o empate em parte das sementes é esperado.

| Resultado | Conclusão |
| :-- | :-- |
| Melhor na S8D ou na S8E, e nenhuma carga com "pior" ou "misto" | propor a regra com medidas |
| Alguma carga com "pior" ou "misto" | manter a regra em uso |
| Nem melhor na S8D ou na S8E, nem pior em outra | manter a regra em uso, por falta de ganho |
| Falta execução válida, ou a RDL-N2 não decidiu nenhuma disputa em alguma execução | sem resposta |

Se o ganho aparecer só na S8D, o resultado será dito assim: a regra corrige o caso conhecido, e não há prova de que ajude em outros.

A conta está em `scripts/closed_loop/comparar_s8_regras.py`, com testes, escrita antes das execuções. Nenhuma conclusão muda o que está em uso sozinha: a troca depende do autor (decisão no fim do documento).

## O que se espera

- **S8 e S8B:** empate. Nas execuções gravadas as duas regras fazem as mesmas escolhas.
- **S8C:** empate ou ganho pequeno. Nas gravadas, a regra com medidas escolheu 64 % no lugar de 56 % em parte das disputas.
- **S8D:** ganho nas sementes em que a regra em uso mantiver 90 %. Nas gravadas, 90 % deu de 0,40 a 0,47, e 40 %, de 0,57 a 0,62.
- **S8D, risco:** quando o rádio estiver bom, como na semente 17901, a regra com medidas pode baixar o teto cedo, no segundo 6. Esse efeito nunca foi medido e pode dar "misto".
- **S8E:** sem previsão. O modelo de célula da Fase 2 não tem feixes.

**Já conferido fora do cluster:** as 20 execuções gravadas do braço `N12R` passaram pelo mesmo código que roda no pod. Com a regra em uso, a primeira disputa que chega à RDL-N2 saiu igual à gravada nas 20. Com a regra com medidas, só mudou em quatro sementes da S8D.

## Limites conhecidos antes de rodar

- No S8, na S8B e na S8C as sementes quase não variam a rede. As cinco repetem o mesmo caso.
- Uma célula, UEs parados e uma família de conflito. O resultado não vale para mobilidade nem para várias células.
- A regra com medidas depende de outros tetos já terem vigorado há menos de 30 s. No S8 isso sempre ocorre, porque as xApps mudam o teto no começo.
- O código não é o do pré-registro 15: este ramo recebeu as correções do `feat/nori-v3` (achados 92 a 102). Por isso os dois braços rodam de novo, e os números dos dois testes não se comparam.
- A validação confere só se as execuções são válidas e se a RDL-N2 decide. A nota dela não muda o desenho. Se a S8E não servir por motivo técnico, a mudança entra por emenda antes da comparação.
- Uma execução inválida é repetida uma vez; a inválida fica guardada e é informada.

## Registro antes da comparação

**2026-12-17, validação interrompida por falha da bancada.** As primeiras tentativas com a semente 18100 (`S8Dx04` e `S8Ex04`) pararam no E2 Setup, sem nenhuma janela decidida: o E2Term não tinha aceitado a tabela de rotas do RtMgr (achado 105). Nenhum resultado foi visto. Mudou só a infraestrutura: a conferência e a recuperação da bancada, e uma opção do chart para RAN real, que fica vazia aqui. Braços, cargas, sementes e critério são os mesmos. A validação recomeça com a mesma semente.

**2026-12-17, 16:57, desvio: terceira tentativa da `s8rm_S8_N12RM_seed18104`.** O notebook suspendeu das 14:43 às 15:46 (tampa ou botão) e a simulação abortou na janela de 38 s, sem resposta em 30 s. A repetição prevista terminou, mas só 2 das 39 janelas foram decididas: um KPM atrasado da execução morta entrou nela como primeira janela, e a sonda recusou as anteriores (achado 106, no ramo `feat/etapa1-escala`). A conferência reprovou as duas, e elas ficam guardadas em `runs_failed`.

O desenho permite repetir uma vez só. O autor aprovou **uma tentativa a mais, e só uma**, para essa execução: carga S8, braço `N12RM`, semente 18104. A causa foi a máquina, e não o braço. A decisão foi tomada com o teste em andamento e sem nenhuma comparação entre os braços feita ou consultada. Ela roda depois das outras 49, fora da ordem alternada, com o mesmo código, sem a correção do achado 106. Se sair inválida, o teste fica sem resposta, como previsto. A análise que o roteiro faz ao terminar as outras não vale, por ter uma execução a menos. O resultado será informado com este desvio.

## Resultado (2026-12-17)

**Pelo critério: propor a regra com medidas (`N12RM`).** Ela superou a regra em uso na S8D, caso em que esta errava, e na S8E, carga nova que não serviu ao desenvolvimento. Nenhuma carga piorou. As 50 execuções contadas são válidas, uma delas por desvio (acima). A RDL-N2 decidiu em todas. A troca depende do autor.

| Carga | Regra em uso (`N12R`) | Regra com medidas (`N12RM`) | Veredito | Diferença por semente, 18101 a 18105 |
| :-- | --: | --: | :-- | :-- |
| S8 | 0,44 (142 / 127) | 0,47 (141 / 139) | melhor (+0,02) | 0,00; 0,00; 0,00; 0,12; 0,00 |
| S8B | 0,74 (141 / 91) | 0,73 (141 / 91) | igual (0,00) | 0,00; 0,00; −0,01; 0,00; 0,00 |
| S8C | 0,97 (221 / 60) | 0,97 (222 / 60) | igual (0,00) | 0,00; 0,00; 0,00; 0,01; 0,00 |
| S8D | 0,48 (142 / 24) | 0,60 (88 / 45) | melhor (+0,12) | 0,16; 0,15; 0,15; 0,11; 0,02 |
| S8E | 0,46 (152 / 38) | 0,55 (98 / 62) | melhor (+0,09) | 0,00; 0,17; 0,17; 0,00; 0,10 |

Descrição: satisfação ponderada média das cinco sementes e, entre parênteses, vazão da eMBB / da URLLC em Mb/s. No veredito, a diferença média. Fonte: [`experiments/s8_regra_medidas/resultado.json`](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/dados-brutos/experiments/s8_regra_medidas/resultado.json), de `scripts/closed_loop/comparar_s8_regras.py`.

| Semente | S8D, em uso | S8D, com medidas | S8E, em uso | S8E, com medidas |
| :-: | --: | --: | --: | --: |
| 18101 | 0,49 (90 %) | 0,65 (40 %) | 0,48 (40 %) | 0,48 (40 %) |
| 18102 | 0,45 (90 %) | 0,60 (40 %) | 0,33 (90 %) | 0,49 (40 %) |
| 18103 | 0,44 (90 %) | 0,59 (40 %) | 0,57 (90 %) | 0,74 (40 %) |
| 18104 | 0,49 (90 %) | 0,59 (40 %) | 0,48 (40 %) | 0,48 (40 %) |
| 18105 | 0,54 (85 %) | 0,56 (40 %) | 0,43 (90 %) | 0,53 (40 %) |

Descrição: satisfação ponderada e, entre parênteses, o teto que ficou mais tempo em vigor.

**1. O ganho vem de baixar o teto.** Na S8D, a regra em uso manteve um teto de 85 % ou mais nas cinco sementes, e a URLLC recebeu 41 % do que pedia. A regra com medidas foi a 40 %, e a URLLC passou a 75 %. Na S8E aconteceu o mesmo nas três sementes em que a regra em uso não baixou sozinha; nas outras duas, as duas regras fizeram a mesma escolha.

**2. A eMBB paga a conta.** Na S8D, ela caiu de 142 para 88 Mb/s, e a vazão total, 20 %. Na S8E, caiu de 152 para 98, e a total, 16 %. O ganho existe porque a medida dá peso 0,6 à URLLC e 0,4 à eMBB, como fixado antes. Para quem quer a maior vazão total, o resultado seria o contrário.

**3. O "melhor" do S8 depende de uma semente só, a 18104.** Nela, a regra em uso manteve 79 % e a nova foi a 40 %. É também a semente da execução repetida por desvio. Sem ela, o S8 fica igual (média 0,001), e a S8D e a S8E continuam melhores, sem carga pior: a conclusão não muda. A tentativa interrompida pela suspensão tinha feito as mesmas escolhas de teto que a válida até parar.

**Limites.**

- Uma terceira tentativa foi feita fora do que o desenho previa, com aprovação do autor e registro antes da análise. Seguido à risca, o teste ficaria sem resposta.
- O roteiro fez uma análise com 49 execuções às 17:24, antes da repetição. Ela não foi consultada e foi substituída.
- Uma célula, UEs parados e uma família de conflito. Nada se conclui para mobilidade nem para várias células.
- Na S8D e na S8E, a URLLC ainda fica com 69 a 75 % do que pede. A regra escolhe entre os tetos propostos pelas xApps e não cria outros.
- Em parte das sementes, as duas regras empatam porque a rede quase não varia (S8, S8B e S8C).

## Decisão do autor (2026-12-17)

A regra com medidas passa a decidir a disputa de teto de PRB na RDL-N2, no lugar da regra fixa do pré-registro 15. No Helm, o valor é `rdl.familiaA: regra_medida`; `regra` desfaz a troca. Neste documento, "regra em uso" é a anterior (`N12R`).

Daqui em diante, o braço `N12` usa a regra com medidas. Para comparar com a anterior, use o braço `N12R`, e confira `family_a` em `rdl_n2` antes de juntar execuções de datas diferentes.

Entram em uso junto o grafo de estado da rede ([02 §4.5.1](../02_modelo_de_decisao_h_rdl.md#451-grafo-de-estado-da-rede)) e a etapa 1 da escala ([01 §C.8.1](../01_componentes_e_fluxos.md)), que não mudam as decisões.

**Conferência no cluster local.** Uma execução da S8D no braço `N12` (semente 18200, commits `551acaba` da Fase 1 e `57a6a35` da Fase 2) foi válida. Das 8 disputas, a regra com medidas decidiu 7 e a RDL-N1, 1. As 39 janelas foram decididas e nenhuma voltou à RDL-N1 por falha. É só uma verificação de funcionamento; a nota não entra em comparação.

## Execução

Em primeiro plano, com a bancada em ordem e sem commits nos clones do WSL até o fim:

```bash
bash cluster-leve/regras_s8.sh conferir    # só lê
bash cluster-leve/regras_s8.sh preparar    # implanta a RDL de teste e as quatro xApps; confere os cenários
bash cluster-leve/regras_s8.sh validar     # semente 18100
bash cluster-leve/regras_s8.sh rodar       # 50 execuções
bash cluster-leve/regras_s8.sh analisar    # medidas e critério
bash cluster-leve/regras_s8.sh restaurar   # volta à regra em uso e às xApps do S5
```
