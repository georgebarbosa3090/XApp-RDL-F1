# 22. O termo de SLA da cota medido por fatia

Registrado em 2026-12-24, antes de qualquer execução. A mudança está no código, desligada por padrão. O `B3` continua como era.

**Por que esta campanha.** Com a célula saturada (S8), a RDL-N1 atende pior que a prioridade fixa. O [pré-registro 18](18_correcoes_rdl_n1.md#resultados-2026-12-24) corrigiu o termo de vazão, e a escolha não mudou: quem decide é o termo de SLA ([achado 115](../07_certificacao_e_achados.md)). Ele dá nota alta a pedido de prioridade alta com teto alto, sem olhar a fatia que fica com o resto. O [pré-registro 21](21_dependencias_medidas_b3l.md#resultados-2026-12-24) mediu esse efeito: no S8, subir o teto dá 0,1 Mb/s à eMBB e tira 36,6 Mb/s da URLLC.

**Perguntas.**

1. **Ganho:** medir o atendimento de cada fatia tira a RDL-N1 do teto ruim no S8?
2. **Generalização:** o ganho aparece numa carga que a RDL-N1 nunca rodou no NORI?
3. **Custo:** alguma carga do S8 piora?
4. **Contra a regra simples:** a RDL-N1 deixa de perder para a prioridade fixa?

**Os resultados dos pré-registros 17 e 18 não mudam**, seja qual for o resultado daqui.

## A mudança

| | Hoje (`B3`) | Em teste (`B3F`) |
| :-- | :-- | :-- |
| Termo de SLA da cota de PRB | pela prioridade do pedido e pelo teto: 0,98 com prioridade 90 ou mais e teto a partir de 70 %; 0,65 a 0,85 nos outros | atendimento medido da fatia pior atendida com cada teto |
| Todo o resto | igual | igual |

Descrição: uma mudança só. Pesos, outros termos, guardas, trava de 1 s e regras entre células são os do `B3`. As duas correções do pré-registro 18 ficam desligadas.

Para cada teto `v` pedido:

```text
nota(v) = o menor entre  vazão da eMBB com v  ÷ maior vazão medida da eMBB
                    e    vazão da URLLC com v ÷ maior vazão medida da URLLC
```

- **De onde vem a vazão:** do KPM, na última janela medida com cada teto, por até 30 s. Entre dois tetos medidos, interpola. São as regras do pré-registro 18.
- **Sem medida:** se um dos tetos em disputa está fora da faixa já medida, vale o termo atual para todos.
- **Sentido e carga** entram pela própria medida: onde sobra capacidade, os tetos empatam; onde falta, perde o que tira mais de uma das fatias.
- **O que não entra:** a oferta de tráfego, curva calibrada, treino e a tabela de dependências do B3L, que só detecta conflito.
- **As fatias pesam igual.** A medida da campanha dá 0,6 à URLLC e 0,4 à eMBB. A nota não copia esses pesos, para não ser ajustada à régua.

Código: `SliceThroughput.service_scores` (`src/core/slice_throughput.py`).

## O que já se viu sem simular

As decisões gravadas de 90 execuções foram refeitas com o `B3F` ([resultado](../../reports/avaliacao/rdl_n1_pr22_decisoes_refeitas_20261224.json)). As 90 repetem o registro quando refeitas com o braço original.

| Cenário | Execuções com outra decisão | Primeira diferença |
| :-- | --: | :-- |
| S8 | 10 de 10 | aceita o teto de 40 %, que o `B3` recusa |
| S8B | 10 de 10 | `B3`: aceita 40 %; `B3TR`: mantém o teto em vigor, onde ele baixava para 40 % |
| S8C | 10 de 10 | mantém o teto alto, onde o `B3` baixa para 40 % |
| S8D | 6 de 10 | aceita o teto de 40 % |
| S1, S3, S6, S7, S11, S13 e G2 | 0 de 45 | nenhuma |

Descrição: no S8 e nas suas cargas, 5 execuções do `B3` e 5 do `B3TR` cada; nos outros, só do `B3`. Só a primeira diferença é exata: depois dela, a rede teria sido outra.

A fórmula foi escrita antes dessa conta e não mudou depois dela.

**Consequência para o desenho:** fora do fatiamento, o `B3F` decide igual ao `B3`. Por isso, só as cargas do S8 rodam.

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | o do pré-registro 18: NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Cluster | o local, só a fila 1, do começo ao fim |
| Braços | `B2` (prioridade fixa), `B3` (RDL-N1 em uso) e `B3F` |
| Sementes | 18501 a 18505, nunca usadas |
| Execuções | 75: 15 em cada carga |
| Ordem dos braços | em rodízio por semente |
| Validação antes | semente 18500, fora da comparação: `B3F` em S8 e S8E |
| Duração | cerca de 4 h 30 min, pelos tempos do pré-registro 18 |

| Ordem | Carga | Papel |
| :-: | :-- | :-- |
| 1 | S8 | célula saturada, onde o `B3` perde |
| 2 | S8E | carga nova para a RDL-N1 |
| 3 | S8C | controle: baixar o teto é errado |
| 4 | S8D | UEs em feixes diferentes |
| 5 | S8B | URLLC com carga menor, onde o `B3` também perde |

Descrição: ordem de execução e, do fim para o começo, de corte se faltar tempo.

**A S8E não é um teste cego.** Ela rodou no [pré-registro 16](16_s8_regra_com_medidas.md), com a RDL-N2, e lá baixar o teto ajudou. O que nunca se viu é a RDL-N1 nela, e nenhum dado dela entrou na fórmula.

## Medidas, hipóteses e critério

Medidas e vereditos (melhor, pior, misto e igual, com margem de 0,02 na satisfação e de 1 nas reversões) são os do pré-registro 17, por semente.

| | Carga | Hipótese | Confirmada se |
| :-: | :-- | :-- | :-- |
| H22.1 | S8 | o termo medido melhora o serviço | `B3F` "melhor" que o `B3` na satisfação |
| H22.2 | S8E | o ganho vale numa carga nova | `B3F` "melhor" que o `B3` na satisfação |
| H22.3 | as cinco | nada piora | contra o `B3`: satisfação sem "pior" nem "misto", no máximo uma reversão a mais por execução, em média, e nenhum comando inseguro do `B3F` na captura |
| H22.4 | S8 e S8B | a RDL-N1 deixa de perder para a prioridade fixa | `B3F` "igual" ou "melhor" que o `B2` na satisfação, nas duas |

**Por que uma reversão é tolerada:** sair do teto ruim já conta como uma (35 → 79 → 40 %).

| Condição | Decisão |
| :-- | :-- |
| H22.1, H22.2 e H22.3 confirmadas | propor o termo medido como padrão |
| Qualquer uma das três refutada | manter o `B3` |
| Falta execução válida, e nenhuma refutada | sem resposta |

A H22.4 não decide a troca. Ela diz se o artigo pode afirmar que a perda para a regra simples foi resolvida. A troca do padrão depende do autor. A conta está em `scripts/closed_loop/comparar_pr22.py`, com testes, escrita antes das execuções.

## O que se espera

- **S8 e S8B:** melhora. A satisfação deve se aproximar da do `B2` (no pré-registro 18, 0,46 contra 0,36 no S8 e 0,78 contra 0,67 no S8B).
- **S8C:** igual ou um pouco melhor, porque o teto alto se mantém.
- **S8D:** incerto. Nas decisões refeitas, a escolha muda em 3 das 5 sementes. A eMBB perde vazão quando o teto baixa.
- **S8E:** melhora provável, menor que a do S8.
- **Empate com o `B2`:** incerto. A RDL-N1 só troca de teto depois de medir dois, e esses segundos contam contra ela.

## Limites conhecidos antes de rodar

- **A mudança nasceu dos pré-registros 17, 18 e 21.** S8, S8B, S8C e S8D repetem os casos que a motivaram, com sementes novas. Só a S8E testa outra carga.
- **No S8, na S8B e na S8C as sementes quase não variam a rede.** As cinco repetem o mesmo caso.
- **As medidas vencem em 30 s, e a simulação dura até 40 s.** Quando a do teto antigo vence, volta o termo original, e o teto pode subir de novo no fim da execução.
- **A referência é a maior vazão já medida, e não a demanda.** Se nenhum teto testado atende uma fatia, a nota não mostra a falta.
- **O termo de vazão continua supondo que teto maior é mais vazão, e o de energia, que é mais consumo.** Muda um termo por vez.
- **A política A1 da GREENRAN continua mexendo no peso do SLA** (0,35 e depois 0,75), igual nos três braços. Se uma política de energia pode fazer isso é decisão do autor, e fica fora daqui.

## Regras de execução

São as do [pré-registro 18](18_correcoes_rdl_n1.md#regras-de-execução), com três diferenças:

- **Commit:** o mesmo do começo ao fim, anotado abaixo antes da semente 18501.
- **Se faltar tempo:** saem cargas inteiras, da última para a primeira. O mínimo é S8, S8E e S8C, com 45 execuções. Carga cortada conta como falta de execução.
- **Validação:** só se olha se a execução é válida e se o termo medido agiu. Vazão, atraso e satisfação não são abertos.

## Registro antes da comparação

Preenchido em 2026-12-24, depois da validação e antes da semente 18501.

| Item | Valor |
| :-- | :-- |
| Commit | `1be5c54f`, fixo do começo ao fim |
| Cluster | o local: Kubernetes v1.36.7 no WSL2, 4 núcleos, 9 GB |
| Simulador | ns-3.48, 5G-LENA v5.1, NORI v3.00 |
| Bancada | em ordem, com a correção do e2sim; endereços e rotas das duas filas isolados |
| Emendas | nenhuma |

| Validação (`B3F`, semente 18500) | Situação | Tempo | Disputas com o termo medido |
| :-- | :-- | --: | --: |
| S8 | válida | 4 min 4 s | 1 de 2 |
| S8E | válida | 3 min 33 s | 1 de 2 |

Descrição: as duas passaram na conferência, sem problemas, e todos os controles tiveram ACK. Na outra disputa valeu o termo original. Vazão, atraso e satisfação não foram abertos.

## Execução

```bash
bash scripts/campanha_pr22.sh validar       # semente 18500
bash scripts/campanha_pr22.sh comparar      # as 75, na ordem acima; rodar de novo retoma de onde parou
python scripts/closed_loop/comparar_pr22.py --json resultado.json experiments/runs/pr22_*_seed1850[1-5]
```

## Resultados (2026-12-24)

75 de 75 execuções válidas, no commit `1be5c54f`, sem nenhuma repetida. A análise rodou uma vez, no fim, com `comparar_pr22.py`.

**Pelo critério, o termo medido deve ser proposto como padrão.** Ele continua desligado: a troca depende do autor.

| | Hipótese | Resultado |
| :-: | :-- | :-- |
| H22.1 | melhora o S8 | **confirmada**: satisfação de 0,36 para 0,47, nas cinco sementes |
| H22.2 | melhora a S8E, carga nova para a RDL-N1 | **confirmada** pela regra registrada: de 0,41 para 0,47. O ganho vem de duas sementes (+0,12 e +0,17); nas outras três, nada mudou |
| H22.3 | nada piora | **confirmada**: nenhuma carga pior ou mista, no máximo 0,6 reversão a mais por execução, nenhum comando inseguro |
| H22.4 | não perde do `B2` no S8 e na S8B | **confirmada**: igual nas duas |

Médias por carga. O veredito compara o `B3F` com cada um dos outros:

| Carga | Satisfação B2 / B3 / B3F | contra B3 | contra B2 | Reversões B2 / B3 / B3F | contra B3 | contra B2 |
| :-- | :-: | :-: | :-: | :-: | :-: | :-: |
| S8 | 0,47 / 0,36 / 0,47 | melhor | igual | 0,0 / 0,0 / 0,6 | igual | igual |
| S8E | 0,50 / 0,41 / 0,47 | melhor | **pior** | 1,2 / 0,0 / 0,4 | igual | igual |
| S8C | 0,86 / 0,94 / 0,96 | melhor | melhor | 1,0 / 0,2 / 0,0 | igual | melhor |
| S8D | 0,59 / 0,51 / 0,60 | melhor | igual | 2,4 / 0,0 / 0,6 | igual | melhor |
| S8B | 0,78 / 0,68 / 0,78 | melhor | igual | 2,6 / 0,0 / 0,0 | igual | melhor |

Descrição: na S8E e na S8D, o intervalo de 95 % da diferença contra o `B3` inclui o zero, porque o ganho não aparece em todas as sementes. Valores por semente e intervalos: [JSON da análise](../../reports/avaliacao/rdl_n1_pr22_resultado_20261224.json).

### O que o ganho custa (descritivo, visto depois dos dados)

O ganho é da URLLC. Em duas cargas, a eMBB paga por ele:

| Carga | eMBB atendida B3 → B3F | URLLC atendida B3 → B3F | Vazão total B3 → B3F (Mb/s) |
| :-- | :-: | :-: | :-: |
| S8 | 49 → 49 % | 27 → 45 % | 228,9 → 282,7 |
| S8E | 57 → 47 % | 31 → 47 % | 199,2 → 183,3 |
| S8C | 84 → 91 % | 100 → 100 % | 261,5 → 277,7 |
| S8D | 63 → 52 % | 44 → 66 % | 177,2 → 163,7 |
| S8B | 49 → 49 % | 80 → 98 % | 227,3 → 244,8 |

Descrição: a satisfação dá 0,6 à URLLC e 0,4 à eMBB. Com pesos iguais, o `B3F` também ficaria acima do `B3` na S8E (0,47 contra 0,44) e na S8D (0,59 contra 0,53).

### Por que funcionou, e onde não (descritivo)

O termo medido agiu em 78 disputas, e a escolha seguiu a medida em 67. A nota refeita dá o vencedor registrado nas 78.

- **S8 e S8B:** a medida mostra que o teto de 79 % tira da URLLC e não dá nada à eMBB. A RDL-N1 baixa para 40 % aos 11 s e fica ali até o fim.
- **S8C:** a medida segura o teto alto por mais tempo. É o caso em que baixar é errado, e a RDL-N1 acertou.
- **S8E, sementes 18501 e 18502:** a medida apontou 40 % em 11 disputas e perdeu em todas. A diferença entre os tetos era pequena (0,42 contra 0,47), e o termo de vazão, que ainda supõe que teto maior é mais vazão, pesou mais. É daí que vem a perda para o `B2`. Na 18503, só houve um pedido de teto baixo, antes de existir medida.
- **Medida vencida ou ausente:** em 15 disputas depois da primeira valeu o termo original, e o teto alto venceu em 12. No S8 18503, isso subiu o teto de volta por 4 s e causou as três reversões da carga.

### Desvio na execução

A campanha parou às 19:13 (hora local), com 64 das 75 execuções prontas, e foi retomada um minuto depois, no mesmo commit. O log do RtMgr girou, e a conferência da bancada, que procura nele as confirmações de rota dos últimos 150 s, encontrou o arquivo novo vazio. As rotas estavam em ordem, e nada foi reparado. A execução barrada (`S8B B3F 18502`) não tinha começado e rodou na retomada.

### Previsões

- **Certas:** S8, S8B, S8C e o ganho menor na S8E.
- **Incertas que se resolveram:** a S8D melhorou, e o empate com o `B2` veio em três das cinco cargas.
- **Erradas:** nenhuma.

### O que se pode afirmar

- Medir o atendimento de cada fatia corrige a perda da RDL-N1 no S8 e na S8B.
- Nessas duas, a RDL-N1 passa a **empatar** com a regra simples, e não a superá-la. Ela a supera só na S8C, e ainda perde na S8E.
- O ganho em carga nova existe, mas se apoia em duas sementes.
- Nada foi medido fora do fatiamento: ali, as decisões refeitas foram iguais às do `B3`.
- O termo de vazão continua errado para a cota e agora é o que limita o resultado. Mudá-lo junto com este exige outro pré-registro, com sementes novas.

Grafos e gráficos: [06 §4.9](../06_metodologia_e_resultados.md#49-medir-o-atendimento-de-cada-fatia-corrige-o-s8).

## Decisão do autor (2026-12-24)

O termo de SLA medido passa a ser o padrão da RDL-N1. Nada acima muda.

- **No RIC, com decisão por janela:** sem braço pedido, a RDL roda como `B3F` (antes, `B3`).
- **Os nomes ficam:** `B3` continua com o termo original, e as campanhas publicadas podem ser repetidas. Os pré-registros que já nomeiam o `B3`, como o 19, rodam com ele.
- **Para voltar ao termo original:** braço `B3`, ou `RDL_SLICE_SERVICE=false` na xApp.
- **Limite:** só a decisão por janela recebe a vazão de cada fatia. Nos outros caminhos, o KPM chega sem a fatia, e vale o termo original.
- **RDL-N2:** não muda.
