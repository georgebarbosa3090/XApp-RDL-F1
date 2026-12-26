# 24. Margem do A3: o que muda na rede quando ela baixa?

> Renumerado de 21 para 24 em 2026-12-26, ao juntar o ramo na `main`, onde o 21 já eram as [dependências medidas para o B3L](21_dependencias_medidas_b3l.md). As hipóteses H21.x passaram a H24.x. Critérios, dados e resultados não mudaram; o JSON e as execuções mantêm os nomes originais (`pr21`, H21.x).

Registrado em 2026-12-25, antes de qualquer execução. Substitui a emenda 1 do [pré-registro 25](25_dependencias_aprendidas_b3l.md).

**Por que esta coleta.** A tabela fixa da RDL-N1 diz que `A3_OFFSET` move vazão e uso de PRB. As 180 execuções do pré-registro 25 só tinham 5 controles utilizáveis dela, porque a xApp MRO muda a margem de 0 a 4 vezes por execução. O autor pediu dados até bastar.

**Pergunta.** Baixar a margem muda vazão, uso de PRB, SINR ou atraso em até 1 s?

**Por que só a descida.** Quando a margem baixa, o usuário que já via a vizinha melhor troca de célula no relato seguinte (240 ms). Quando ela sobe, nada acontece na hora: apenas se evitam trocas futuras. Sobre o efeito da subida, esta coleta não diz nada.

## O que se sabia ao escrever

- **Poucos usuários dependem da margem.** Em 5 execuções do S5 e 5 do S6E, com margem inicial de 3 dB, há em média de 0 a 1,2 usuário por vez, na rede inteira, em cada uma das faixas de 1 a 3 dB e de 3 a 6 dB de vantagem da vizinha. Por isso a margem muda em todas as células ao mesmo tempo, e não numa só.
- **O método do pré-registro 25 tinha dois defeitos**, corrigidos aqui: excluía o KPI que não varia fora dos controles e só exigia isolamento na própria célula.
- **Nenhum efeito da margem foi calculado.** Das execuções antigas saíram só as contagens acima.

## Coleta

| Item | Valor |
| :-- | :-- |
| Onde | RIC real, NORI v3.00, braço B3 (RDL-N1), rApps e A1 no ar |
| Cenários | S5 e S6E, com a rede, o tráfego e a mobilidade de sempre: `S5x00` e `S6Ex00` |
| xApp | só a de teste, `A3Probe`; as do cenário ficam fora |
| Validação | semente 21100, uma por cenário, fora da análise |
| Bloco 1 | sementes 21101 a 21105, 10 execuções |
| Bloco 2 | sementes 21106 a 21110, 10 execuções, **só se o bloco 1 não bastar** |
| Repetição | execução inválida é repetida uma vez; a terceira tentativa exige emenda |

**Exceção à regra de rodar com todas as xApps.** As outras xApps mexeriam em potência, cota e handover ao mesmo tempo, e o efeito não seria só da margem. A RDL, o E2 e o RIC são os mesmos.

**O que a xApp faz**, igual em todas as células:

1. com 1 s de simulação, sobe a margem para 6 dB;
2. espera de 3 a 5 s, tempo sorteado, enquanto se acumulam usuários com a vizinha melhor;
3. baixa para 1 dB por 1,6 s, volta a 6 dB e repete.

Nenhum KPI influi nos instantes. Cabem cerca de 5 descidas por execução, ou 50 por bloco.

**Quando parar.** Depois do bloco 1, roda-se `analisar_a3.py --contar`, que mostra só quantas descidas e grupos há por medida, sem efeito nenhum. Basta quando as oito medidas têm 30 descidas, 8 grupos e 3 grupos em cada cenário. Se alguma não tiver, roda-se o bloco 2 inteiro. Depois dele não há outro: o que faltar fica "sem dados".

## Medida

**Grupo:** cenário e semente. **Indicadores:** vazão, uso de PRB, SINR e atraso.

**Níveis:**

- **rede:** vazão e PRB somados, SINR e atraso médios, de todos os usuários;
- **borda:** média da mudança de cada usuário que, na hora da descida, via a vizinha de 1 dB a menos de 6 dB melhor. São os únicos que a descida pode mandar trocar. Cada um é seguido também na célula nova.

**Antes e depois:** média das 4 janelas até t contra a média das janelas de t + 0,4 s a t + 1,0 s, como no pré-registro 25.

**Comparação:** instantes da mesma execução com a margem em 6 dB e sem mudança dela a até 1 s.

**Efeito:** z = (mudança na descida − média das mudanças na comparação) ÷ desvio padrão delas. Positivo quer dizer que o KPI sobe quando a margem baixa. O desvio nunca é menor que 5 % do valor médio do KPI, ou 0,5 dB na SINR; assim, KPI constante não é excluído. São exigidos 10 instantes de comparação.

**Resumo:** mediana das descidas em cada grupo; depois, mediana dos grupos.

## Quando um efeito passa

As cinco condições do pré-registro 25, com os mesmos limiares: mediana dos grupos de pelo menos 1 em valor absoluto; mesmo sinal em 80 % dos grupos e nos dois cenários; p ≤ 0,05 com Holm sobre as oito medidas e 10.000 sorteios; a mesma conta 1 s antes com menos da metade do efeito; e 30 descidas em 8 grupos.

**Controle do método:** baixar a margem tem de aumentar as trocas de célula no segundo seguinte. Exige diferença média positiva, p ≤ 0,05 e aumento em 80 % das execuções. Se falhar, as hipóteses ficam **sem resposta**.

## Hipóteses

| | Hipótese | Confirmada se |
| :-: | :-- | :-- |
| H24.1 | a margem move vazão ou uso de PRB, como diz a tabela | alguma das 4 medidas de vazão e PRB passa |
| H24.2 | a margem move SINR ou atraso, que a tabela não tem | alguma das 4 medidas de SINR e atraso passa |

Sem nenhuma aprovada, a hipótese é refutada se as 4 medidas dela tiverem dados, e fica sem resposta se faltar alguma.

## O que se decide com o resultado

| Resultado | Decisão |
| :-- | :-- |
| H24.1 confirmada | a tabela fica como está, com a evidência anexada |
| H24.1 refutada | a tabela fica como está; registra-se que o efeito não aparece em 1 s |
| H24.2 confirmada | propor ao autor incluir o KPI na tabela, em pré-registro próprio |
| controle do método falha | nenhuma mudança; o relato diz o que faltou |

Nenhum resultado muda a tabela, a MRO ou o braço em uso sem nova aprovação.

## Regras

- **Programas antes dos dados:** a xApp está em `src/xapps/proprias.py` (`A3Probe`) e a análise em `scripts/closed_loop/analisar_a3.py`, com testes em dados fabricados, publicados antes da primeira execução.
- **Uma análise.** Limiares não mudam depois; o que for calculado a mais é exploratório.
- **Validação olha só o funcionamento:** execução válida, descidas confirmadas por todas as células e quantas foram. Nenhum KPI.
- **Relato completo:** as oito medidas, inclusive as que não passarem.

## Limites conhecidos antes de rodar

- **O degrau é maior que o da MRO:** 5 dB aqui, 1 dB nela. O resultado diz se a margem move o KPI, e não quanto um passo da MRO moveria.
- **Pode faltar gente na borda.** Se poucos usuários estiverem na faixa, o nível rede tende a zero, e a borda pode ficar sem dados mesmo com dois blocos.
- **Efeitos depois de 1 s escapam**, como a volta do usuário à célula anterior.
- **Todas as células mudam juntas.** O resultado não separa o efeito de uma célula sobre a vizinha.
- **Os sorteios não se repetem com a semente:** vêm do relógio do pod. Os instantes ficam no registro da xApp e da RDL.

## Andamento

**Validação (2026-12-25, semente 21100):** S5 e S6E válidos, com 10 e 11 mudanças da margem confirmadas por todas as células e 5 descidas utilizáveis em cada um.

**Bloco 1 (2026-12-25):** 10 de 10 execuções válidas. O S5 21104 precisou da segunda tentativa: na primeira, simulou os 30 s e o ns-3 quebrou ao encerrar (achado 110).

| Nível | Medida | Descidas | Grupos | Basta? |
| :-- | :-- | --: | --: | :-- |
| rede | vazão, uso de PRB e SINR | 50 | 10 | sim |
| rede | atraso | 47 | 10 | sim |
| borda | vazão, uso de PRB, SINR e atraso | 22 | 9 | não: exige 30 descidas |

Descrição: contagem do `analisar_a3.py --contar`, sem nenhum efeito calculado. Como as quatro medidas da borda não bastam, a regra de parada manda rodar o bloco 2 inteiro antes da análise.

**Bloco 2 (2026-12-25 e 26):** 10 de 10 execuções válidas, todas na primeira tentativa. Antes dele, o WSL reiniciou e o RIC foi recriado duas vezes até o RtMgr confirmar as rotas; nenhuma simulação foi afetada. Com os dois blocos, as oito medidas bastam: 95 a 99 descidas em 20 grupos na rede, 41 a 42 em 16 grupos na borda.

## Resultado

Análise única em 2026-12-26, com as 20 execuções válidas. Números em [`rdl_n1_pr21_margem_a3_20261226.json`](../../reports/avaliacao/rdl_n1_pr21_margem_a3_20261226.json).

**Controle do método: passou.** Baixar a margem aumentou as trocas de célula no segundo seguinte nas 20 execuções, em média 0,91 troca a mais (p = 0,0001). O comando chega à rede e age.

| Nível | KPI | Descidas | Grupos | Efeito (z) | Mesmo sinal | p com Holm | 1 s antes | Passa? |
| :-- | :-- | --: | --: | --: | --: | --: | --: | :-: |
| rede | vazão | 99 | 20 | +0,06 | 55 % | 1,00 | −0,04 | não |
| rede | uso de PRB | 99 | 20 | −0,01 | 50 % | 1,00 | +0,11 | não |
| rede | SINR | 99 | 20 | +0,28 | 60 % | 0,16 | −0,16 | não |
| rede | atraso | 95 | 20 | −0,19 | 70 % | 0,16 | −0,02 | não |
| borda | vazão | 42 | 16 | +0,12 | 50 % | 1,00 | −0,38 | não |
| borda | uso de PRB | 42 | 16 | +0,12 | 63 % | 1,00 | +0,28 | não |
| borda | SINR | 42 | 16 | −0,00 | 50 % | 1,00 | −0,66 | não |
| borda | atraso | 41 | 16 | −0,39 | 69 % | 0,16 | +0,46 | não |

Descrição: efeito é a mediana dos grupos, em desvios padrão da comparação; positivo quer dizer que o KPI sobe quando a margem baixa. O maior tem 0,39, e o critério pede 1.

- **H24.1: refutada.** Vazão e uso de PRB não mudam de forma consistente em até 1 s.
- **H24.2: refutada.** SINR e atraso também não. O atraso cai um pouco nos dois níveis, mas não passa em tamanho, sinal nem acaso.

**Decisão, como registrada:** a tabela fixa fica como está, com a nota de que o efeito não aparece em 1 s. A MRO e o braço em uso não mudam.

**O que isto não diz:**

- Refutada quer dizer que nenhuma medida passou no critério, e não que o efeito é zero.
- Na borda, os grupos discordam muito entre si: a vazão vai de −2,3 a +14,2 desvios. A troca pode ajudar uns usuários e prejudicar outros, o que esta conta não separa.
- Um grupo da borda (S6E 21101) tem z de −385 no atraso, por ter variação quase nula na comparação. A mediana não depende dele, mas o valor não deve ser lido como tamanho de efeito.
- Efeitos depois de 1 s, da subida da margem ou de um passo menor não foram medidos.
