# Pré-registro 13 — ablação do conhecimento da RDL-N1

Registrado em 2026-12-15, **antes** das execuções descritas aqui, no mesmo commit que cria os braços B3I, B3C e B3K. Qualquer desvio será relatado junto com os resultados, sem alterar o que está fixado. O número 12 fica reservado para a campanha de energia ([10 §A.11](../10_testbed_greenran_energia_fatiamento.md)).

## 1. Pergunta

A RDL-N1 decide com dois tipos de conhecimento declarado:

- **dependências:** a tabela parâmetro → KPIs, que define o conflito indireto;
- **regras entre células:** topologia e incompatibilidades entre células (handover para célula desligada ou com potência reduzida, ping-pong, vizinhas dormindo).

Quanto cada um muda a decisão, e o que isso faz na RAN?

O histórico gravado no grafo de conhecimento não entra aqui: a decisão por janela da RDL-N1 não o consulta. O uso dele no envio à RDL-N2 é a hipótese H12.5 do pré-registro 11.

## 2. Braços

| Braço | Dependências | Regras entre células |
| :-- | :-: | :-: |
| B3 | sim | sim |
| B3I | não | sim |
| B3C | sim | não |
| B3K | não | não |

O resto do pipeline é igual: conflito direto (TVS), Safety Guard, Refinement e EEVS aditivo. A ablação existe só no executor de experimentos (`ablate_knowledge`); a xApp não ganhou opção para desligar proteções.

## 3. O que já se sabe (decisões, sem ns-3)

**Catálogo, malha aberta, 18 cenários.**

- **B3I = B3 em todos.** A tabela de dependências detecta conflitos indiretos, mas nenhuma ação muda.
- **B3K = B3C em todos.**
- **B3C difere do B3 em sete:**

| Cenário | Ações no B3 | Ações no B3C | O que passa sem as regras |
| :-- | --: | --: | :-- |
| S4 | 1 | 10 | redução de potência da célula que recebeu o handover |
| S5 | 4 | 8 | handovers de volta |
| S9 | 1 | 10 | desligamento da célula que recebeu o handover |
| S10 | 1 | 10 | redução de potência da célula que recebeu o handover |
| S11 | 4 | 8 | handovers de volta |
| S13 | 2 | 11 | desligamento da segunda célula |
| G2 | 10 | 19 | desligamento da segunda célula |

**Execuções reais em malha fechada** (`scripts/closed_loop/refazer_decisoes.py`). As propostas gravadas de 53 execuções do B3 foram decididas de novo: S9 a S15 da `cl_s9s15`, G1 e G2 do piloto, e S0 a S5 da `cl_pr11`, sementes 17001 e 17002. O B3 refeito é idêntico ao registro em 52; a outra (`cl_piloto_G2_B3_completo_seed16901`) fica fora.

| Braço | Execuções com alguma decisão diferente (de 52) | Onde |
| :-- | --: | :-- |
| B3I | 1 | S13 (1) |
| B3C | 10 | S15 (5 de 5), S11 (2 de 5), S13 (1 de 5), S4 (1 de 2), G2 (1 de 2) |
| B3K | 11 | as do B3C e mais uma do S13 |

Resultado completo: [`ablacao_conhecimento_replay_20261215.json`](../../reports/avaliacao/ablacao_conhecimento_replay_20261215.json). Só a primeira divergência de cada execução é exata, porque depois dela a rede reagiria de outro modo. Da `cl_pr11` foram lidas só as decisões do B3; nenhuma hipótese do pré-registro 11 foi avaliada.

**Efeito na RAN já conhecido.** Campanhas anteriores mediram o B3 contra B0 a B2 nesses cenários, e em S5 e S11 o cronograma do B3C é igual ao do B1. Por isso a direção esperada abaixo não é uma previsão às cegas: em G2, S13, S11 e S5 o B3 foi melhor; em S9 e S10 teve atraso cerca de 3 vezes maior; no S4, vazão menor. A campanha mede esse efeito com a única diferença sendo o conhecimento, em sementes novas.

## 4. Desenho

Braços B3 e B3C, sementes 18001 a 18005, nunca rodadas, as mesmas para os dois braços.

| Parte | Cenários | Execuções | CPU estimada |
| :-- | :-- | --: | --: |
| A. Malha aberta | S4, S5, S9, S10, S11, S13, G2 | 70 | ≈ 11 h |
| B. Malha fechada (`--xapps completo`) | S11, S13, S15, G2 | 40 | ≈ 7 h |

A estimativa usa as medianas já medidas por cenário; com duas filas, seriam cerca de 9 h de relógio. G2 em malha fechada foi estimado pela malha aberta.

- **B3I e B3K não são simulados na parte A:** o cronograma é idêntico ao do B3 e ao do B3C.
- **Na parte B também não:** o B3I mudou a decisão em 1 de 52 execuções. Isso é relatado como resultado.
- **S4 fica fora da parte B pelo custo:** cerca de 3 h por execução, 30 h no total.
- **Quando:** depois do fim da `cl_pr11`, na mesma pilha (ns-3.48 `d2add90`, 5G-LENA v5.1 `cedcead`).

```bash
# SDL: DBAAS_SERVICE_HOST e DBAAS_SERVICE_PORT apontando para o DBaaS do RIC
# Parte A
bash scripts/run_native_campaign.sh --scenarios "S4 S5 S9 S10 S11 S13 G2" --baselines "B3 B3C" --seeds 18001-18005 --jobs 2
# Parte B
for s in 18001 18002 18003 18004 18005; do
  bash scripts/run_closed_loop_pilot.sh --scenarios "S15 G2 S11 S13" --baselines "B3 B3C" --seed $s --prefix cl_pr13
done
```

## 5. Hipóteses e critérios

Comparação pareada por semente, na janela de conflito do catálogo, com as métricas de `scripts/certification/analyze_conflict_runs.py`. "Confirmada" exige pelo menos 4 das 5 sementes em cada cenário citado.

| Hipótese | Parte | Critério |
| :-- | :-: | :-- |
| **H14.1** Decisão | A | em todas as execuções, o número de ações é o da tabela da seção 3 |
| **H14.2** Benefício das regras | A | em G2, S13, S11 e S5, `thp_conflict` maior no B3 que no B3C |
| **H14.3** Custo das regras | A | em S9 e S10, `delay_conflict_ms` maior no B3 que no B3C |
| **H14.4** Malha fechada | B | em cada cenário, a média pareada de `thp_conflict` do B3 não fica mais de 5 % abaixo da do B3C, e a de `delay_conflict_ms` não fica mais de 10 % acima |

**Descritivo, sem hipótese:** S4; IC 95 %; vazão depois do conflito; handovers; na parte B, em quantas janelas uma regra entre células recusou ação.

## 6. Regras de relato

- H14.2 e H14.3 são relatadas juntas. O benefício não aparece sem o custo.
- A contribuição da tabela de dependências é descrita como **detecção e explicação** do conflito, e não como mudança de decisão, salvo se a parte B trouxer evidência contrária.
- "Decisão orientada por conhecimento" só é afirmado para as regras entre células, e só se H14.2 for confirmada em pelo menos 3 dos 4 cenários.
- Sementes com resultado idêntico contam como uma observação, e isso é dito no texto (achado 70 de [07](../07_certificacao_e_achados.md)).
- Execução com falha do ns-3 é repetida uma vez com a mesma semente; se falhar de novo, entra como falha.
- Nada fixado aqui muda depois de ver os dados. Uma correção da regra que ignora a capacidade da célula de destino (S9 e S10) exige outro pré-registro.

## 7. Emenda 1 (2026-12-18), antes de qualquer execução

Registrada antes de qualquer execução deste pré-registro: em 2026-12-18 não há no repositório nenhuma execução com as sementes 18001 a 18005.

**Motivo.** A §4 diz que a ablação roda "depois do fim da `cl_pr11`". Essa campanha foi interrompida em 2026-12-15, sem chegar ao fim ([pré-registro 11, §7](11_campanha_malha_fechada_s0_s15.md#7-resultados)), e a campanha corrigida terá pré-registro próprio. A condição da §4 não vai acontecer.

**Mudanças.**

1. **Parte A (malha aberta): roda sem esperar outra campanha**, a partir desta emenda, na pilha da §4 (ns-3.48 `d2add90`, 5G-LENA v5.1 `cedcead`) e com o comando da §4. As propostas vêm do catálogo fixo, sem xApps, sem o Traffic Steering e sem rApps. Os dois defeitos que interromperam a `cl_pr11` (a porta RMR 4560 compartilhada entre as filas e a regra de SLA do rApp RO sem efeito; achados 87 e 88 de [07](../07_certificacao_e_achados.md)) não atingem esta parte.
2. **Parte B (malha fechada): continua suspensa** até existir uma campanha em malha fechada com o código corrigido (PR 25 em diante). A pilha dela, nativa ou NORI v3.00 com o RIC real, será fixada numa nova emenda antes da primeira execução. Desenho, cenários, sementes, H14.4 e critérios não mudam.
3. **Relato separado.** Os resultados da parte A (H14.1 a H14.3 e os descritivos) podem ser relatados antes da parte B, desde que o texto diga que H14.4 ainda não foi avaliada.
4. **Decisões da `cl_pr11` na §3.** As decisões refeitas de S0 a S5 (sementes 17001 e 17002) vêm de execuções anteriores às correções. Ficam como auditoria do que a ablação mudaria e não entram como resultado em relatório, artigo ou documento.

**O que não muda.** Braços (B3 e B3C), sementes 18001 a 18005, cenários de cada parte, hipóteses H14.1 a H14.4, critérios (§5) e regras de relato (§6). A ablação continua antes da coleta N12X da RDL-N2.

## 8. Emenda 2 (2026-12-23), antes de qualquer execução da parte B

Registrada antes de qualquer execução da parte B e sem analisar a parte A, que estava no fim. Cumpre o item 2 da emenda 1, que pedia fixar a pilha antes da primeira execução.

**Pilha.** NORI v3.00 com o Near-RT RIC e o Non-RT RIC reais, a mesma do [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md), no nível N1 (`RDL_LEVEL=N1`). As propostas vêm das xApps em execução, pela interface E2.

**Cenários.** S11, S13 e G2 foram portados com os parâmetros do catálogo, sem mudar o NORI: `simulations/nori/cenarios/`. **O S15 sai.** Ele usa satélite, com posições geográficas, e o montador de cenários do NORI só aceita posições em metros. Incluí-lo exigiria alterar e recompilar o simulador. A H14.4 fica **sem avaliação no S15**, o cenário em que as decisões refeitas mais mudaram (5 de 5, §3).

| Cenário | xApps em execução | Execuções |
| :-- | :-- | --: |
| G2 | EnergySaver e Traffic Steering | 10 |
| S13 | EnergySaver e Traffic Steering; a falha da primeira célula, aos 15 s, é um evento do catálogo | 10 |
| S11 | Load Balancer e Traffic Steering | 10 |

Descrição: 30 execuções, no lugar das 40 da §4. Braços B3 e B3C e sementes 18001 a 18005, sem mudança.

**Diferenças para a malha nativa da §4.**

- O Traffic Steering é a versão derivada (`ts-gr`), a mesma do pré-registro 17, porque a original não avisa o fim da janela. As decisões refeitas da §3 são da malha nativa e valem só como indício.
- A EnergySaver roda num pod só e cuida de todas as células. A regra "vizinhas dormindo" só vale entre xApps diferentes; no G2, portanto, ela não age, e resta a do handover para célula reduzida.

**Validação.** Semente 18000, fora da comparação: B3 nos três cenários e B3C no G2. Serve para conferir validade e tempo. Depois dela, só muda o que impedir a execução, com outra emenda. Rede, tráfego e limiares das xApps não são ajustados para produzir conflito.

**Critério.** O da H14.4, com a conta explícita:

- vazão: média das diferenças pareadas (B3 menos B3C) dividida pela média do B3C, de −5 % para cima;
- atraso: a mesma conta, até +10 %;
- **refutada** se um cenário não atender; **sem resposta** se faltar execução válida.

**Regra de relato acrescentada.** Se as decisões forem iguais nos dois braços em todas as sementes de um cenário, ele é relatado como "atende, sem efeito a medir", e não como evidência a favor das regras. Se for assim nos três, a H14.4 é relatada como "sem efeito a medir". Pela §3, isso é provável em parte das sementes.

**Alcance.** A H14.4 pergunta se as regras não pioram a rede. Confirmá-la não mostra ganho. Os números não se somam aos da parte A nem aos do pré-registro 17: a rede e os cenários são outros.

**Execução.** Depois da validação do pré-registro 18 e antes da comparação dele, na mesma fila. Execução inválida é repetida uma vez, com a mesma semente. Durante a campanha só se veem validade, tempo e disco; a análise roda uma vez, no fim.

```bash
bash scripts/campanha_pr13b.sh validar       # semente 18000
bash scripts/campanha_pr13b.sh comparar      # as 30; rodar de novo retoma de onde parou
python scripts/closed_loop/comparar_pr13b.py --json resultado.json experiments/runs/pr13b_*_seed1800[1-5]
```

## 9. Resultados da parte A (2026-12-23)

70 de 70 execuções válidas, sem repetição, no commit `10fd783d`, em malha aberta no ns-3 (propostas do catálogo, sem E2). Médias na janela de conflito:

| Cenário | Vazão B3 / B3C (Mb/s) | Sementes com B3 maior | Atraso B3 / B3C (ms) | Sementes com B3 maior | Hipótese |
| :-- | --: | :-: | --: | :-: | :-- |
| G2 | 1,8 / 0,2 | 5 de 5 | 4,8 / 16,3 | 0 de 5 | H14.2: atende |
| S13 | 28,0 / 23,2 | 5 de 5 | 5,9 / 10,4 | 0 de 5 | H14.2: atende |
| S5 | 9,8 / 9,1 | 5 de 5 | 8,7 / 31,8 | 0 de 5 | H14.2: atende |
| S11 | 19,8 / 19,7 | 3 de 5 | 15,6 / 21,4 | 0 de 5 | H14.2: não atende (exige 4) |
| S9 | 0,6 / 0,5 | 5 de 5 | 19,7 / 6,6 | 5 de 5 | H14.3: atende |
| S10 | 32,1 / 31,2 | 5 de 5 | 27,3 / 9,5 | 5 de 5 | H14.3: atende |
| S4 | 21,9 / 23,8 | 0 de 5 | 150,4 / 150,8 | 2 de 5 | sem hipótese |

Descrição: B3 tem as regras entre células; B3C não tem. Para vazão, maior é melhor; para atraso, menor é melhor. Diferenças por semente e intervalos saem do [JSON da análise](../../reports/avaliacao/ablacao_conhecimento_ns3_20261223.json).

| Hipótese | Resultado |
| :-- | :-- |
| **H14.1** Decisão | **confirmada**: o número de ações decididas é o da §3 nas 70 execuções |
| **H14.2** Benefício | **não confirmada por inteiro**: vale em G2, S13 e S5, não no S11 |
| **H14.3** Custo | **confirmada**: atraso maior no B3 em S9 (3,0 vezes) e S10 (2,9 vezes), nas cinco sementes |
| **H14.4** Malha fechada | não avaliada nesta parte; resultado na §10 |

**O que se pode afirmar.** Com 3 dos 4 cenários, a condição da §6 está cumprida: "decisão orientada por conhecimento" vale para as regras entre células, sempre junto com o custo em S9 e S10. A tabela de dependências continua descrita como detecção e explicação.

**Fora das hipóteses.**

- O atraso caiu nos quatro cenários da H14.2, nas cinco sementes, inclusive no S11.
- Em S9 e S10 a vazão na janela também foi maior no B3 (5 de 5).
- No S4 a vazão caiu 8,2 % com as regras (5 de 5).
- O atraso só conta pacotes entregues.
- Refeitas sem a lista de vizinhas, as decisões do B3 não mudam em nenhum dos sete cenários: bastou o destino do handover. Os grafos e gráficos estão em [06 §4.5](../06_metodologia_e_resultados.md#45-conhecer-a-célula-vizinha-melhora-ou-piora-a-rede).

**Sementes repetidas.** No S4, as cinco execuções do B3 são idênticas e contam como uma observação. No S5, o B3 tem três resultados distintos (18002 = 18003 e 18004 = 18005).

**Ações decididas e aplicadas.** Em S5 e S11, parte dos handovers decididos pelo B3 não teve efeito ou foi recusada pela RAN simulada. A H14.1 trata da decisão, como fixado.

## 10. Resultados da parte B (2026-12-24)

30 de 30 execuções válidas, sem repetição, no commit `8feac535`, no RIC real (NORI v3.00, xApps em execução, E2). A análise rodou uma vez, no fim, com o roteiro da §8. Médias na janela de conflito do catálogo (15 a 25 s):

| Cenário | Vazão B3 / B3C (Mb/s) | Diferença | Atraso B3 / B3C (ms) | Diferença | Sementes com decisão diferente | Resultado |
| :-- | --: | --: | --: | --: | :-: | :-- |
| G2 | 1,8 / 1,8 | −0,2 % | 4,9 / 4,6 | +5,1 % | 3 de 5 | atende |
| S13 | 27,5 / 27,5 | 0,0 % | 12,0 / 12,0 | 0,0 % | 0 de 5 | atende, sem efeito a medir |
| S11 | 20,1 / 20,2 | −0,7 % | 12,3 / 11,1 | **+10,7 %** | 5 de 5 | **não atende** (limite: +10 %) |

Descrição: diferença é B3 menos B3C, dividida pela média do B3C. IC 95 % do atraso no S11: −2,1 a 4,5 ms; no G2: −0,1 a 0,6 ms. Valores por semente: [JSON da análise](../../reports/avaliacao/ablacao_conhecimento_ric_real_20261223.json).

**H14.4: refutada**, pelo atraso no S11.

**O S11 não mede as regras.** Isto não muda o veredito, mas limita o que ele diz:

- Nenhuma regra entre células agiu no S11. Nas dez execuções, a RDL não recusou nenhum pedido, nos dois braços.
- A rede já era diferente entre os braços antes da primeira decisão diferente, nas cinco sementes. Em 18003 e 18005, já diferia no primeiro e no segundo segundo, e a primeira ação só veio aos 12 e aos 13 s.
- Logo, com a mesma semente, o S11 no RIC real não se repete de forma idêntica. A diferença de 1,2 ms vem daí, e não das regras. Quase toda ela vem da semente 18003 (+5,8 ms).
- A causa da falta de repetição não foi identificada (achado 114 de [07](../07_certificacao_e_achados.md)). No S13, as dez execuções formam cinco pares idênticos.

**Descritivo, fora do critério: no G2, a regra evitou uma queda.** Visto depois dos dados, e por isso não conta como hipótese confirmada.

- Nas três sementes com conflito (18003 a 18005), aos 5,4 s, a EnergySaver pediu para desligar uma célula e o Traffic Steering pediu para levar os usuários para ela.
- Sem a regra, os dois pedidos passaram. De 5,4 a 10 s, a vazão média foi de 1,0 Mb/s, contra 1,8 com a regra. A queda durou cerca de 2,5 s, e depois a rede se recuperou.
- A janela do catálogo começa aos 15 s, e por isso o critério não vê essa queda.
- O custo: com a regra, a célula não foi desligada nessas três execuções, e não houve economia de energia.

Conflitos entre células no B3: 7, todos no G2 (3 de "handover para célula reduzida" e 4 de "ping-pong"). No S13 e no S11, nenhum.

**O que se pode afirmar.** No RIC real, as regras agiram em 3 de 15 execuções. Onde agiram, atenderam ao critério e evitaram uma queda curta. Não há evidência de que piorem a rede no S11, nem de que melhorem os indicadores na janela registrada. O S15 continua sem avaliação.

**Arquivos.** As 30 execuções estão em `experiments/runs/pr13b_*`. Os arquivos gravados depois do fim da simulação (`ric/` e `raw/closed_loop_log.jsonl`) tiveram o hash acrescentado ao `hashes.sha256` na cópia, sem mudar as linhas originais. Gráficos e grafos: [06 §4.6](../06_metodologia_e_resultados.md#46-e-com-o-ric-real).
