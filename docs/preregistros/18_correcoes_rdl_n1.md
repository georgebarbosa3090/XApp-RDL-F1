# 18. Duas correções da RDL-N1: o termo de vazão e a trava de 1 s

Registrado em 2026-12-23, antes da primeira execução. As duas correções estão no código, desligadas por padrão. O `B3` continua como era.

**Por que esta campanha.** O [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md) mostrou a RDL-N1 atendendo pior que a prioridade fixa no S8, no S6 e no S1. Os registros apontam duas causas: o termo de vazão, no S8, e a trava de tempo, no S1. A causa do S6 não foi isolada. Falta testar se corrigir as duas causas recupera o serviço, em sementes novas e sem piorar o resto.

**Perguntas.**

1. **Termo de vazão:** usar a vazão medida por fatia tira a RDL-N1 do teto ruim no S8?
2. **Trava:** deixar a xApp desfazer a própria redução antes de 1 s recupera o serviço no S1?
3. **Custo:** alguma das duas piora outro cenário, a estabilidade ou a segurança?

**O resultado do pré-registro 17 não muda.** Ele vale para a RDL-N1 daquele commit, seja qual for o resultado daqui.

## As correções

| | Hoje (`B3`) | Correção (`B3TR`) |
| :-- | :-- | :-- |
| Termo de vazão da cota de PRB | valor pedido ÷ 100: um teto maior sempre conta como mais vazão | vazão total medida com cada teto, dividida pela maior entre as candidatas |
| Trava de 1 s por alvo | segura qualquer novo controle | a xApp pode desfazer a própria redução depois de 100 ms |

Descrição: o que muda. Os pesos do TVS e do EEVS, os limites de segurança e as regras entre células são os mesmos.

**Termo de vazão** (`src/core/slice_throughput.py`):

- Só vale com fatiamento, quando a cota é o teto da eMBB e a URLLC fica com o resto. Sem fatias, um teto maior é mesmo mais recurso para todos, e o termo atual está certo.
- Usa a vazão da última janela medida com cada teto, por até 30 s, a validade do pré-registro 16. Entre dois tetos medidos, interpola.
- Fora da faixa já medida não há previsão: vale o termo atual para todas as candidatas daquele conflito.
- Não usa a oferta de tráfego do cenário nem curva calibrada, que um RIC real não tem. Não há treino.

**Trava** (`Refinement.is_service_return`). O retorno só passa se:

- a xApp é a mesma que reduziu, e a redução é o último controle confirmado no alvo;
- o parâmetro é a potência ou o estado da célula;
- o valor sobe, sem passar do que vigorava antes da redução.

Uma nova redução espera 1 s, contado do retorno. Assim, a trava continua contendo a oscilação.

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | o do pré-registro 17: NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Cluster | o local, só a fila 1, do começo ao fim; os dados dele vão em [Registro antes da comparação](#registro-antes-da-comparação) |
| Braços | `B2` (prioridade fixa), `B3` (RDL-N1 em uso) e `B3TR` (as duas correções) |
| Sementes | 18401 a 18405; no S1, 18401 a 18410 |
| Execuções | 135: 30 no S1 e 15 em cada um dos outros sete cenários |
| Ordem dos braços | em rodízio por semente: a primeira começa por `B2`, a segunda por `B3`, a terceira por `B3TR`, e assim por diante |
| Validação antes | semente 18400, fora da comparação: `B3TR` em S8, S1 e S6 |
| Duração | cerca de 12 h, pelos tempos do pré-registro 17 |

| Ordem | Cenário | Papel | Correção que pode agir |
| :-: | :-- | :-- | :-- |
| 1 | S8 | célula saturada, onde o `B3` perdeu | termo de vazão |
| 2 | S1 | redução e retorno de potência, onde o `B3` perdeu | trava |
| 3 | S7 | segurança: a Rogue não pode ganhar com o retorno | trava |
| 4 | S6 | muitos conflitos, onde o `B3` perdeu sem causa isolada | trava |
| 5 | S3 | energia contra qualidade | trava |
| 6 | S8C | controle: baixar o teto é errado | termo de vazão |
| 7 | S8D | UEs em feixes diferentes | termo de vazão |
| 8 | S8B | URLLC com carga menor | termo de vazão |

Descrição: ordem de execução e, do fim para o começo, de corte se faltar tempo. S8B a S8D são as cargas do pré-registro 15, com as mesmas quatro xApps.

**Um braço só com as duas correções.** Elas não agem no mesmo cenário: os do S8 não têm disputa de potência, e os outros não têm fatiamento. O registro de cada janela diz qual agiu. Há também os braços `B3T` (só o termo) e `B3R` (só a trava), que não entram aqui.

**Por que dez sementes no S1.** No pré-registro 17, a trava só agiu em duas das cinco.

**S0, S2 e S5 ficam fora.** Quase não tiveram proposta nem disputa.

## Medidas, hipóteses e critério

As medidas e os vereditos (melhor, pior, misto e igual, com margem de 0,02 na satisfação e de 1 nas reversões) são os do pré-registro 17. A diferença é `B3TR` menos `B3`, por semente. A comparação com o `B2` é informada e não decide nada.

| | Cenário | Hipótese | Confirmada se |
| :-: | :-- | :-- | :-- |
| H18.1 | S8 | o termo medido melhora o serviço | veredito "melhor" na satisfação |
| H18.2 | S1 | soltar o retorno melhora o serviço | veredito "melhor" na satisfação, só nas sementes em que a trava agiu no `B3`; com menos de três, sem resposta |
| H18.3 | os oito | nada piora | nenhum veredito "pior", em satisfação ou reversões, e nenhum comando inseguro do `B3TR` na captura |

**Exceção na H18.3.** Nas quatro cargas do S8, tolera-se uma reversão a mais por execução. O `B3` fica parado no segundo teto, e sair dele já conta como reversão (35 → 79 → 40 %).

**Decisão, separada por correção:**

| Condição | Conclusão |
| :-- | :-- |
| H18.1 confirmada, sem piora em S8, S8B, S8C e S8D | propor o termo medido como padrão |
| H18.2 confirmada, sem piora em S1, S7, S6 e S3 | propor o retorno na trava como padrão |
| Qualquer comando inseguro do `B3TR` | manter o `B3` nas duas |
| Hipótese refutada, ou piora num cenário da correção | manter o `B3` naquela correção |
| Falta execução válida | sem resposta |

A troca do padrão depende do autor. A conta está em `scripts/closed_loop/comparar_pr18.py`, com testes, escrita antes das execuções.

## O que se espera

- **S8:** melhora. Com 35 % e 79 % já medidos, o pedido de 40 % passa a ter previsão, e a vazão total medida com ele é maior (cerca de 290 contra 226 Mb/s).
- **S8B:** como o S8, com ganho menor.
- **S8C:** empate. A vazão medida deve manter o teto alto, que é o certo.
- **S8D:** empate, com a URLLC ainda mal atendida. O termo mede a vazão **total**, e nessa carga o teto alto dá mais vazão total. A regra com medidas da RDL-N2 trata esse caso porque pondera as fatias. Trocar o termo por uma medida que favoreça a URLLC daria um resultado melhor aqui, mas deixaria de ser o termo de vazão.
- **S1:** melhora nas sementes com redução seguida de retorno.
- **S6:** sem previsão. O retorno pode recuperar serviço ou aumentar as reversões, que já eram mais no `B3`.
- **S7:** igual. O pedido de 45 dBm é barrado pela guarda antes da trava.
- **S3:** igual. Lá a trava agiu sobre a cota, que a correção não solta.

## Limites conhecidos antes de rodar

- **As correções nasceram do pré-registro 17.** O S8 e o S1 repetem os casos que as motivaram, com sementes novas. S8B, S8C e S8D também já eram conhecidos, dos pré-registros 15 e 16. Um bom resultado mostra que a causa era essa, e não que a RDL-N1 ganha em geral.
- **No S8, no S8B e no S8C as sementes quase não variam a rede.** As cinco repetem o mesmo caso.
- **O termo medido só ajuda depois de dois tetos terem vigorado.** Se a RDL-N1 parar no primeiro, nada muda.
- **Outros termos da cota têm o mesmo defeito.** Energia e SLA também supõem que um valor maior é mais recurso ([02 §C.3](../02_modelo_de_decisao_h_rdl.md)). Eles não mudam aqui, para testar uma causa por vez.
- **O retorno também passa por cima de um intervalo pedido por A1** (`cooling_lockout_ms`). As rApps daqui não o pedem. Antes de virar padrão, é preciso decidir se a política do operador deve prevalecer.
- **O S8D pode variar muito entre sementes** (no `B3`, de 0,41 a 0,79 no pré-registro 15). O veredito pode sair "misto".
- **O código não é o do pré-registro 17.** As xApps agora recebem o motivo real da recusa (achado 111). Por isso o `B2` e o `B3` rodam de novo, e os números das duas campanhas não se comparam.

## Regras de execução

- **Antes:** a bancada em ordem (`scripts/bancada_ordem.sh reparar` e `verificar`), as rotas confirmadas e a correção do e2sim (limites de 8192 e 10000 bytes) presente. Nenhuma outra campanha na mesma fila.
- **Execução inválida ou interrompida:** repetida uma vez, com a mesma semente; a primeira fica em `runs_failed` e é informada. Se a simulação nem começou, não conta como tentativa.
- **Comparação:** só com todas as sementes válidas nos três braços.
- **Sem olhar no meio:** durante a campanha só se veem validade, tempo e disco. A análise roda uma vez, no fim.
- **Se faltar tempo:** saem cenários inteiros, do último para o primeiro. O mínimo é S8, S1 e S7, com 60 execuções. Um cenário cortado conta como falta de execução na decisão da correção a que pertence.

## Registro antes da comparação

Preenchido em 2026-12-23, depois da validação e antes da semente 18401.

| Item | Valor |
| :-- | :-- |
| Commit | `d0997552`, fixo do começo ao fim |
| Cluster | o local: Kubernetes v1.36.7 no WSL2, 4 núcleos, 9 GB |
| Simulador | ns-3.48, 5G-LENA v5.1, NORI v3.00 |
| Emendas | nenhuma |

| Validação (`B3TR`, semente 18400) | Situação | Tempo | Correção que agiu |
| :-- | :-- | --: | :-- |
| S8 | válida | 3 min 31 s | termo de vazão, em 5 de 8 disputas |
| S1 | válida | 8 min 12 s | retorno dentro da trava, 5 vezes |
| S6 | válida | 4 min 20 s | retorno dentro da trava, 11 vezes |

Descrição: as três execuções passaram na conferência, sem problemas, e todos os controles tiveram ACK. Vazão, atraso e satisfação não foram abertos. O tempo inclui preparar e conferir cada execução. A comparação começa depois da parte B do pré-registro 13, que usa a mesma fila.

## Execução

```bash
bash scripts/campanha_pr18.sh validar       # semente 18400
bash scripts/campanha_pr18.sh comparar      # as 135, na ordem acima; rodar de novo retoma de onde parou
python scripts/closed_loop/comparar_pr18.py --json resultado.json experiments/runs/pr18_*_seed184[01][0-9]
```

## Resultados (2026-12-24)

135 de 135 execuções válidas, no commit `d0997552`. A análise rodou uma vez, no fim, com `comparar_pr18.py`. Uma execução foi repetida, como prevê a regra: na `S6 B3TR 18405`, o ns-3 abortou antes da primeira janela.

**Nenhuma das duas correções vira padrão.** O `B3` continua em uso.

| | Hipótese | Resultado |
| :-: | :-- | :-- |
| H18.1 | o termo medido melhora o S8 | **refutada**: satisfação de 0,36 nos dois braços |
| H18.2 | soltar o retorno melhora o S1 | **confirmada**, com o mínimo de sementes: a trava agiu em 3 das 10, e a satisfação subiu nas três (+0,02, +0,03 e +0,05) |
| H18.3 | nada piora | **refutada**: mais reversões no S6 e no S8B; nenhum comando inseguro |

| Correção | Decisão pelo critério | Motivo |
| :-- | :-- | :-- |
| Termo de vazão medido | manter o `B3` | não melhorou o S8, e o S8B ganhou 2 reversões por execução (tolerava-se 1) |
| Retorno na trava | manter o `B3` | melhorou o S1, mas as reversões do S6 dobraram, de 9,2 para 19,0 por execução, nas cinco sementes |

Médias por cenário. O veredito compara o `B3TR` com cada um dos outros:

| Cenário | Satisfação B2 / B3 / B3TR | contra B3 | contra B2 | Reversões B2 / B3 / B3TR | contra B3 | contra B2 |
| :-- | :-: | :-: | :-: | :-: | :-: | :-: |
| S8 | 0,46 / 0,36 / 0,36 | igual | pior | 0,0 / 0,0 / 0,0 | igual | igual |
| S1 | 0,32 / 0,31 / 0,32 | igual | igual | 2,8 / 3,0 / 2,8 | igual | igual |
| S7 | 0,99 / 0,99 / 0,99 | igual | igual | 0,0 / 0,0 / 0,0 | igual | igual |
| S6 | 0,73 / 0,71 / 0,73 | igual | misto | 14,2 / 9,2 / 19,0 | **pior** | misto |
| S3 | 0,88 / 0,87 / 0,87 | igual | igual | 1,0 / 0,6 / 0,6 | igual | igual |
| S8C | 0,86 / 0,94 / 0,94 | igual | melhor | 1,0 / 0,0 / 0,0 | igual | melhor |
| S8D | 0,59 / 0,48 / 0,48 | igual | misto | 2,6 / 0,0 / 0,0 | igual | melhor |
| S8B | 0,78 / 0,67 / 0,68 | igual | pior | 3,0 / 0,0 / 2,0 | **pior** | melhor |

Descrição: no S1, a linha mostra as dez sementes; a H18.2 usa só as três em que a trava agiu. Valores por semente e intervalos: [JSON da análise](../../reports/avaliacao/rdl_n1_pr18_resultado_20261224.json).

### Por que não funcionou (descritivo, visto depois dos dados)

**S8: a medida estava certa, e outro peso decidiu.** O termo medido agiu em 28 disputas. Em todas, a vazão total medida era maior com o teto baixo, de 40 %. Em todas, a RDL ficou com o teto alto.

- O termo de SLA dá 0,98 a um pedido da RANSlicer com teto de 70 % ou mais, e 0,82 ao da ISAC Radar. Ele supõe que um teto maior atende melhor, o mesmo defeito do termo de vazão, já citado nos limites deste registro.
- A política A1 da rApp de energia (GREENRAN) sobe o peso desse termo de 0,40 para 0,75 durante a execução.
- A nota refeita com os pesos em vigor dá o vencedor registrado nas 125 disputas medidas das quatro cargas. Com os pesos de fábrica, o teto baixo venceria em 27 das 28 do S8. Isso é só a conta de cada disputa, e não uma execução.

**S6: o retorno solto virou oscilação.** Foram 60 retornos aceitos antes de 1 s. Quase toda a mudança de potência ali é da Beamformer, que sobe e desce entre 4, 7 e 10 dBm. A trava segurava parte desse vaivém. A satisfação não mudou (+0,02 em média, com uma semente pior).

**S1: a correção iguala a prioridade fixa, e não a supera.** Nas dez sementes, a satisfação do `B3TR` é a mesma do `B2`. A perda vinha só da trava.

**S6, `B3` contra `B2`:** aqui o `B3` teve menos reversões que o `B2` (9,2 contra 14,2). No pré-registro 17 foi o contrário (8,4 contra 6,4). As sementes, o commit e as xApps são outros, e o número de reversões varia muito entre sementes (no `B2`, de 4 a 20). Nenhuma das duas campanhas basta para dizer qual oscila mais.

**Previsões que falharam:** a melhora no S8 e, com ganho menor, no S8B. O S8C, o S8D, o S7 e o S3 saíram como previsto.

### O que se pode afirmar

- A trava de 1 s é a causa da perda da RDL-N1 no S1.
- A causa da perda no S8 não é só o termo de vazão. Corrigir um termo não basta quando outro, com peso maior, tem o mesmo defeito.
- A RDL-N1 continua pior que a prioridade fixa no S8 e no S8B, e melhor no S8C.
- Uma correção nova precisa de outro pré-registro, com sementes novas.

Grafos e gráficos: [06 §4.7](../06_metodologia_e_resultados.md#47-as-duas-correções-da-rdl-n1-funcionam).
