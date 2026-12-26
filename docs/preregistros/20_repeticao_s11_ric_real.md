# 20. O S11 se repete com a mesma semente no RIC real?

Registrado em 2026-12-24, antes da primeira execução.

**Por que este teste.** Na parte B do [pré-registro 13](13_ablacao_conhecimento_rdl_n1.md#10-resultados-da-parte-b-2026-12-23), o atraso no S11 foi 10,7 % maior com as regras entre células, acima do limite de 10 %. Mas nenhuma regra agiu ali, e a rede já diferia antes da primeira decisão diferente. Falta medir quanto o S11 varia **sem mudar nada**.

**O que não muda.** A H14.4 continua refutada, seja qual for o resultado daqui.

## Desenho

| Item | Valor |
| :-- | :-- |
| Cenário e braço | S11, só o `B3` |
| Sementes | 18001 a 18005, as mesmas da parte B |
| Repetições | duas por semente, `r1` e `r2`, uma logo depois da outra |
| Execuções | 10, cerca de 1 h 45 min (10 min cada na parte B) |
| Caminho | o da parte B: NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1, fila 1 do cluster local |
| Código | `src/`, `deploy/` e `simulations/` iguais aos do commit `8feac535`, o da parte B |
| Quando | depois das 135 execuções do [pré-registro 18](18_correcoes_rdl_n1.md) |

Não há execução de validação: o caminho e o cenário são os da parte B. O roteiro só ganhou o número da repetição no nome.

## Medidas, hipóteses e critério

Vazão e atraso médios de 15 a 25 s, a janela do catálogo, com a mesma conta da parte B. A diferença é `r2` menos `r1`, por semente. Duas execuções são **idênticas** quando os arquivos `raw/rdl_kpi_por_ue.csv` são iguais.

| | Hipótese | Confirmada se |
| :-: | :-- | :-- |
| H20.1 | o S11 não se repete | pelo menos um dos cinco pares não é idêntico |
| H20.2 | só a variação entre repetições já alcança o limite de atraso da H14.4 | a média dos módulos das cinco diferenças de atraso é de pelo menos 10 % do atraso médio das dez execuções |
| H20.3 | a rede só muda depois que algo chega em outra ordem | em todo par não idêntico, a ordem de chegada ao simulador já diferia antes, nas assinaturas ou nos comandos de ação, e o conteúdo dos comandos ainda era o mesmo |

**Por que a média dos módulos.** Sem diferença entre os braços, o sinal de cada diferença é sorte. A média dos módulos é a maior diferença média que as cinco sementes dariam se todos os sinais coincidissem. Se nem ela chega a 10 %, a variação medida aqui não explica os 10,7 %. Se chega, explica que o valor é possível, e não que ele seja provável. Por isso o relato traz também o desvio padrão das diferenças e a meia largura do IC de 95 %.

| Resultado | Conclusão |
| :-- | :-- |
| H20.2 confirmada | com cinco sementes, o S11 no RIC real não separa um efeito de 10 % da variação própria; uma comparação nele precisa de mais repetições |
| H20.2 refutada | a variação medida não explica os 10,7 %; a causa continua aberta |
| H20.1 refutada (cinco pares idênticos) | a diferença da parte B não vem de repetir a execução; H20.2 refutada e H20.3 sem resposta |
| Falta execução válida | sem resposta |

**Descritivo, fora do critério:** a mesma vazão e o mesmo atraso contra a execução `B3` da parte B, em cada semente, e a conta da H20.2 para a vazão (limite de 5 %).

## O que já se sabia

A H20.3 nasceu dos dados da parte B, vistos em 24/12, antes deste registro. Entre `B3` e `B3C`, no S11:

| Semente | A rede difere em | O que chegou em outra ordem antes |
| :-: | --: | :-- |
| 18001 | 12,5 s | os handovers dos 12,2 s, e as assinaturas |
| 18002 | 13,3 s | os handovers dos 13,0 s, e as assinaturas |
| 18003 | 1,2 s | as assinaturas |
| 18004 | 10,9 s | os handovers dos 10,6 s, e as assinaturas |
| 18005 | 1,9 s | as assinaturas |

Descrição: os pedidos foram os mesmos até esse instante; só a ordem mudou. No simulador, os comandos são aplicados na ordem de chegada, e cada gNB começa a relatar quando a assinatura chega.

## Limites conhecidos antes de rodar

- **A H20.3 mostra ordem no tempo, e não causa.** Provar a causa exige fixar a ordem de chegada no simulador, o que mudaria o NORI e fica fora daqui.
- **A parte das assinaturas é fraca.** A ordem delas quase sempre difere entre execuções. No S13, ordens diferentes deram redes idênticas.
- **Endereços de memória também podem mudar a ordem interna do simulador** a cada execução. Este teste não separa essa causa.
- **Vale só para o S11.** A variação dos cenários dos pré-registros 17 e 18 não é medida aqui.
- **São cinco pares.** A estimativa da variação é grosseira.

## Regras de execução

- Bancada em ordem antes de cada execução, como na parte B, e nenhuma outra campanha na mesma fila.
- Execução inválida: repetida uma vez, com a mesma semente; a primeira fica em `runs_failed` e é informada.
- Durante a campanha só se veem validade, tempo e disco. A análise roda uma vez, no fim.

## Execução

```bash
bash scripts/campanha_pr20.sh comparar      # as 10; rodar de novo retoma de onde parou
python scripts/closed_loop/comparar_pr20.py --json resultado.json \
  experiments/runs/pr20r[12]_S11_B3_seed1800[1-5] experiments/runs/pr13b_S11_B3_seed1800[1-5]
```

## Resultados (2026-12-24)

As dez execuções são válidas. Uma tentativa sem valor foi repetida com a mesma semente (`r1` da 18002: a simulação parou na espera da decisão, com 9 janelas). A análise rodou uma vez, no fim. Valores completos: [JSON da análise](../../reports/avaliacao/rdl_n1_pr20_resultado_20261224.json).

| | Resultado | Medido |
| :-: | :-- | :-- |
| H20.1 | **confirmada** | 3 dos 5 pares não são idênticos (18001, 18002 e 18003) |
| H20.2 | **refutada** | média dos módulos de 5,7 % do atraso médio, contra os 10 % exigidos |
| H20.3 | **confirmada**, mas não ajuda a explicar | a ordem das assinaturas já diferia nos 3 pares; diferia também nos 2 pares idênticos |

**Conclusão fixada antes, para a H20.2 refutada:** a variação medida não explica os 10,7 % da parte B, e a causa continua aberta. A H14.4 continua refutada.

| Semente | Atraso `r1` / `r2` (ms) | Diferença | A rede difere em |
| :-: | :-: | --: | --: |
| 18001 | 7,6 / 8,5 | +0,9 | 12,5 s |
| 18002 | 12,0 / 11,1 | −0,9 | 2,6 s |
| 18003 | 12,4 / 13,8 | +1,4 | 1,2 s |
| 18004 | 7,9 / 7,9 | 0 | idênticas |
| 18005 | 14,8 / 14,8 | 0 | idênticas |

O desvio padrão das diferenças é de 0,9 ms, e a meia largura do IC de 95 % é de 9,8 % do atraso médio. Na vazão, a média dos módulos é de 0,2 %, contra o limite de 5 %.

### Descritivo, fora do critério

**Contra a parte B.** O mesmo `B3` teve atraso médio de 12,3 ms em 23/12, e de 10,9 e 11,2 ms agora. Quase toda a distância vem da semente 18003: 19,6 ms antes, 12,4 e 13,8 ms agora. O código da RDL, das xApps e do cenário é o mesmo.

**Com e sem as regras, a mesma rede (visto depois dos dados).** Em quatro das cinco sementes (18001, 18002, 18003 e 18005), a `r2`, com as regras entre células, gerou um `raw/rdl_kpi_por_ue.csv` idêntico, byte a byte, ao do `B3C` da parte B, sem as regras. Isso mostra que as regras não mudam a rede nessas quatro sementes. A diferença de 10,7 % veio de como o `B3` caiu naquele dia. Não estava previsto aqui, e por isso não muda nenhum veredito.

**Pedidos.** As xApps fizeram 61 pedidos de handover nas dez execuções. A RDL aceitou todos, sem conflito nem recusa.

### Correção de um texto deste registro

A tabela de "O que já se sabia" diz que, em 18001, 18002 e 18004, os handovers chegaram em outra ordem. **Não foi assim.** Os handovers chegaram na mesma ordem. O que mudou de lugar entre eles foram os avisos de fim de decisão das outras células. O script da análise também conta esses avisos (`acoes_em_outra_ordem_em_s`), aqui em 18001, 18004 e 18005; nenhum handover trocou de ordem. O veredito da H20.3 não depende disso, porque a ordem das assinaturas diferia em todos os pares.

### O que se pode afirmar

- Com a mesma semente, o S11 no RIC real não se repete sempre igual.
- Antes de a rede mudar, nenhuma ação chegou em outra ordem. A ordem das assinaturas muda em todos os pares, com ou sem efeito na rede: sozinha, ela não basta para explicar a mudança.
- Cinco pares, rodados um logo depois do outro, mostraram uma variação menor que a vista entre dois dias. Uma comparação de atraso no S11 precisa de repetições em momentos diferentes.

Grafo e gráfico: [06 §4.6](../06_metodologia_e_resultados.md#46-conhecer-a-célula-vizinha-piora-a-rede-com-o-ric-real).
