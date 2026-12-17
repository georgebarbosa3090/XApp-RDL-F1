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

A conta está em `scripts/closed_loop/comparar_s8_regras.py`, com testes, escrita antes das execuções. Nenhuma conclusão muda o que está em uso: a troca depende do autor.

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
