# 21. Medir por fatia e por usuário revela o que cada controle move?

Registrado em 2026-12-24, antes de calcular qualquer efeito. É uma análise de execuções que já existem; nada é simulado.

**Por que este teste.** O braço B3L trocaria a tabela fixa de dependências (parâmetro → indicador) por uma aprendida dos registros. Em 17/12, a primeira tentativa não aprovou nenhuma dependência, e o B3L seria igual ao B3. Uma explicação possível é a medida: ela olhava a média da célula inteira e só o tamanho da mudança. Uma cota que ajuda uma fatia e prejudica a outra some nessa média.

## O que muda na medida

| | Antes | Agora |
| :-- | :-- | :-- |
| Quem é medido | a célula inteira | cada fatia (cota de PRB) e cada grupo de usuários (handover: quem mudou, quem ficou e quem já estava no destino) |
| Sentido | só o tamanho da mudança | mudança com o sinal do controle: subir conta como +1, descer como −1 |
| O que conta como amostra | cada controle | a mediana de cada par cenário e semente; braços e repetições da mesma semente valem por um |
| Outro controle por perto | nenhum na mesma célula a até 1 s | nenhum em célula alguma a até 1 s |
| Controle negativo | não havia | a mesma conta em instantes sem controle |
| Limiar | 1,5 | **1,5, sem mudança** |

Descrição: comparação entre a medida de 17/12 e a deste registro.

## Dados

As 175 execuções no RIC real já com as correções: 30 da parte B do [pré-registro 13](13_ablacao_conhecimento_rdl_n1.md), 135 do [18](18_correcoes_rdl_n1.md) e 10 do [20](20_repeticao_s11_ric_real.md). As execuções anteriores às correções ficam fora. As 160 do pré-registro 17 rodaram em outro cluster, e os registros por janela não estão neste repositório.

Antes de registrar, contei os controles que servem, sem calcular efeito:

| Parâmetro | Controles isolados | Cenários (sementes) | Dá para responder? |
| :-- | --: | :-- | :-- |
| `PRB_QUOTA` | 156 | S8, S8B, S8C e S8D (5 cada) | sim |
| `TX_POWER` | 63 | S7 (5), S13 (5), S1 (2), S6 (2) | sim na célula; na vizinha, só 3 sementes: não |
| `HANDOVER` | 50 | S11 (5), G2 (3) | sim |
| `CELL_STATE` | 2 | G2 (1) | não |
| `SCHEDULER_WEIGHT`, `A3_OFFSET` | 0 | — | não: precisa de execuções próprias |

Descrição: controles que mudam o valor, sem outro controle a até 1 s, depois de 2 s de simulação. Parte deles pode cair por falta de instantes calmos (o S6 não tem nenhum).

## Medida

- **Efeito:** indicador de 0,2 a 1,0 s depois do controle, menos o de 0,8 s antes, vezes o sinal do controle.
- **z:** efeito dividido pelo desvio padrão da mesma diferença, no mesmo grupo e na mesma execução, em pelo menos 10 instantes a mais de 1 s de qualquer controle. O desvio tem piso de 1 % do nível do indicador (0,1 dB no SINR), para um sinal quase constante não gerar z enorme.
- **Indicadores:** vazão, atraso, SINR e uso de PRB. O uso de PRB só existe por célula.
- **Vizinha:** usuários de outra célula que escutam a controlada a até 6 dB da sua; no handover, os que já estavam no destino.

**Uma dependência passa** quando tudo isto vale:

1. há pelo menos 5 sementes;
2. a mediana de z, entre os pares cenário e semente, tem módulo de pelo menos 1,5;
3. pelo menos 80 % dos pares têm o mesmo sentido;
4. os itens 2 e 3 continuam valendo ao tirar qualquer uma das sementes;
5. no controle negativo (200 sorteios de instantes calmos), ela passaria em no máximo 5 % dos sorteios. Acima disso, o resultado é "método inválido aqui".

Com menos de 5 sementes, o resultado é "sem resposta".

## Hipóteses

| | Hipótese | Confirmada se |
| :-: | :-- | :-- |
| H21.1 | medir por fatia ou por usuário revela dependência que a célula esconde | pelo menos uma passa por fatia ou usuário e não passa na célula, com o mesmo critério |
| H21.2 | subir o teto da eMBB dá vazão a ela e tira da URLLC | as duas passam, com esses sentidos |
| H21.3 | algum controle move um indicador da célula vizinha | pelo menos uma dependência na vizinha passa |

## O que acontece depois

| Resultado | Decisão |
| :-- | :-- |
| Nenhuma dependência passa | o B3L continua igual ao B3; não há campanha |
| Passam só as que a tabela fixa já tem, e nenhuma na vizinha | a tabela fixa ganha apoio nos dados; não há campanha, porque nenhuma decisão mudaria |
| Passa alguma que a tabela não tem, ou alguma na vizinha | refazer as decisões registradas com o B3 e com o B3L, sem simular. Só se propõe campanha se a decisão mudar em pelo menos 4 de 5 sementes de um mesmo cenário |

Uma campanha exige outro pré-registro, com sementes que não estejam aqui, e aprovação do autor. A tabela usada numa execução nunca pode conter a semente dela.

## O que já se sabia

- Do pré-registro 13: desligar a tabela fixa mudou a decisão em 1 de 52 execuções. **Uma tabela melhor pode explicar melhor o conflito sem mudar a rede.**
- Dos pré-registros 17 e 18: no S8, o teto alto da eMBB deixa a URLLC com menos vazão. A H21.2 é, por isso, uma conferência da medida, e não uma descoberta.
- Os resultados por cenário destas 175 execuções já foram lidos. O efeito de cada controle, nesta medida, ainda não.

## Limites conhecidos

- **A cota só é medida na família S8:** uma célula, dois usuários e carga constante. Não se sabe se vale em outras redes.
- **É associação, e não experimento.** As xApps agem por causa do estado da rede. Parte da mudança poderia vir desse estado, e o controle negativo não separa isso.
- **Janela de 1 s:** efeito mais lento não aparece.
- **São várias dependências testadas ao mesmo tempo.** O controle negativo limita o acaso em cada uma, e não no conjunto.

## Execução

```bash
python scripts/closed_loop/medir_dependencias.py --so-contagem experiments/runs/pr13b_* experiments/runs/pr18_* experiments/runs/pr20r*   # sem efeitos
python scripts/closed_loop/medir_dependencias.py --json resultado.json experiments/runs/pr13b_* experiments/runs/pr18_* experiments/runs/pr20r*
```

A análise roda uma vez, depois deste registro estar no GitHub.

## Resultados (2026-12-24)

A análise rodou uma vez, no commit `d3b34da5`, com as 175 execuções. O controle negativo não aprovou nenhuma dependência em nenhum dos 200 sorteios. Valores completos: [medidas](../../reports/avaliacao/rdl_n1_pr21_dependencias_20261224.json) e [decisões refeitas](../../reports/avaliacao/rdl_n1_pr21_decisoes_20261224.json).

| | Resultado | Medido |
| :-: | :-- | :-- |
| H21.1 | **confirmada** | 5 dependências passam por fatia ou por usuário e não passam na célula |
| H21.2 | **refutada** | a vazão não muda sempre no mesmo sentido: 65 % dos pares na eMBB e 55 % na URLLC, contra os 80 % exigidos |
| H21.3 | **confirmada** | o handover muda o SINR de quem já estava no destino (mediana de z de 9,6; mesmo sentido em todos os pares) |

**Decisão: não há campanha do B3L.** Passaram dependências que a tabela fixa não tem, então refiz as decisões das 70 execuções do B3. O B3 refeito repetiu o gravado em todas. **Com a tabela medida, nenhuma decisão mudou, em 880 janelas com pedido.** O mínimo para propor uma campanha era 4 de 5 sementes de um mesmo cenário.

### O que cada controle move

| Controle | Tabela fixa | Medido |
| :-- | :-- | :-- |
| `PRB_QUOTA` | vazão, uso de PRB | atraso e SINR, em sentidos opostos nas duas fatias |
| `TX_POWER` | SINR, vazão | SINR |
| `HANDOVER` | vazão, uso de PRB | vazão, uso de PRB, atraso e SINR; na vizinha, SINR |
| `CELL_STATE` | vazão, uso de PRB, SINR | sem resposta (2 controles) |
| `SCHEDULER_WEIGHT`, `A3_OFFSET` | — | sem resposta (nenhum controle isolado) |

Descrição: indicadores da tabela em uso e os que passaram no critério. "Não passou" não prova que o efeito não existe.

### Descritivo, fora do critério

**Por que a H21.2 falhou: o efeito da cota depende da carga.** Mudança na vazão quando o teto da eMBB sobe, em Mb/s (mediana dos controles):

| Cenário | eMBB | URLLC |
| :-- | --: | --: |
| S8 (as duas fatias cheias) | 0,1 | −36,6 |
| S8D (três UEs eMBB separados) | +43,6 | −7,4 |
| S8C (três UEs eMBB no mesmo ponto) | +59,0 | 0,0 |
| S8B (URLLC a um terço da carga) | 0,0 | 0,0 |

A tabela guarda só "a cota move a vazão". Ela não diz quem ganha, quem perde nem em que carga.

**Por que nenhuma decisão mudou.** A tabela serve para detectar conflito, e não para dar nota aos pedidos. Com a medida, os conflitos detectados foram de 948 para 924: menos no S1 (155 para 116), mais no G2 (7 para 11) e no S11 (0 para 11). Quem venceu foi sempre o mesmo. Isso combina com a parte A do pré-registro 13, em que desligar a tabela mudou 1 de 52 execuções.

**O efeito na vizinha é uma melhora.** O SINR de quem já estava no destino sobe depois do handover. O B3L atual não olha o sentido e trata isso como conflito; no S11, os 11 conflitos novos vêm daí.

### Desvio e correção de texto

- Dois controles de potência do S6 ficaram fora, por falta de instantes calmos: 61, e não 63.
- O limite "uma célula, dois usuários" vale para o S8 e o S8B. O S8C e o S8D têm quatro usuários.
- Na primeira passada, o B3 refeito não repetia o S7: o programa não repassava a quarentena da rApp GO. Corrigi e refiz as 70; nenhuma decisão mudava antes nem depois.

### O que se pode afirmar

- Medir por fatia e por usuário mostra efeitos que a média da célula esconde.
- Trocar a tabela fixa pela medida não muda as decisões da RDL-N1 nestas execuções. O B3L, como está, equivale ao B3.
- Para o conhecimento medido mudar uma decisão, ele precisa entrar na nota dos pedidos, com sentido e carga. Isso é outra hipótese e exige outro pré-registro.
- Nada aqui mede ganho na rede.

Grafos e gráficos: [06 §4.8](../06_metodologia_e_resultados.md#48-medir-o-que-cada-controle-move-muda-a-decisão).
