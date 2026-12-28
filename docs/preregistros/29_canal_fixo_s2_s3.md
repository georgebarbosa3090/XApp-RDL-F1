# 29. S2 e S3 com o canal fixo

Registrado em 2026-12-27, antes de qualquer execução.

**Por que esta campanha.** No S2, com todos os UEs parados, a RSRP muda em cerca de metade das janelas. O arquivo do cenário manda o ns-3 sortear de novo, a cada 100 ms, se cada UE tem visada de cada célula. A janela da RDL é de 200 ms, então a xApp escolhe a célula por um sinal que já mudou (achado 121, no documento 07). O S3 tem o mesmo ajuste.

**Pergunta.** Com o canal fixo, o S2 e o S3 ainda têm conflito para a RDL resolver, e a comparação com a prioridade estática se mantém?

**O resultado do [pré-registro 26](26_regra_ajustada_30_sementes.md) não muda.** Nele, S2 e S3 continuam com o canal sorteado.

## O que muda

| Item | Hoje | Neste pré-registro |
| :-- | :-- | :-- |
| `ThreeGppChannelConditionModel::UpdatePeriod` em `S2.json` e `S3.json` | 100 ms | sem o ajuste: vale o padrão do ns-3, que sorteia uma vez e não atualiza |

Descrição: é a única mudança na rede. O sorteio inicial, o sombreamento, as posições e o tráfego seguem as mesmas regras. O outro ajuste de 100 ms (`ThreeGppChannelModel::UpdatePeriod`) fica: ele atualiza o desvanecimento, e não a perda de percurso de que a RSRP do KPM é feita.

## O que já se viu

**A variação do sinal,** em execuções do S2 com o canal sorteado: a RSRP muda em 50,6 % das janelas, com desvio mediano de 11 dB por UE. Em S1, S8, S13 e G2, também com UEs parados e sem o ajuste, muda em 0 %.

**O conflito e a satisfação,** com o canal sorteado:

| Cenário | Pré-registro | Execuções da RDL-N1 com conflito resolvido | Satisfação contra o `B2` |
| :-- | :-: | :-: | :-- |
| S2 | 17 (`B3`) | 4 de 5 | +0,011, "igual" |
| S3 | 17 (`B3`) | 3 de 5 | +0,044, "melhor" |
| S3 | 18 (`B3`) | 1 de 5 | −0,010, "igual" |
| S3 | 26 (`B3F`) | 8 de 20 | não aberta |

Descrição: conflito resolvido é ao menos uma janela em que a RDL registrou uma resolução. Do S3 do pré-registro 26 foram vistas só as contagens de propostas, recusas e resoluções. No S3 do pré-registro 17, o ganho veio de duas das cinco sementes.

## Desenho

| Item | Valor |
| :-- | :-- |
| Cenários | S3 e S2, nesta ordem |
| Braços | `B2` (prioridade estática) e `B3F` (regra em uso) |
| Sementes | 29001 a 29005, nunca usadas |
| Execuções | 20, com os braços alternados por semente |
| Validação antes | semente 29000, `B3F`, nos dois cenários, fora da comparação |
| Código da RDL | o do pré-registro 26: o ramo parte de `5d47d46e` e não muda `src/` |
| Caminho | NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Onde e quando | no notebook, depois dos pré-registros 26, 28 e 27 |
| Duração prevista | cerca de 5 h 30 min: 26 a 32 min por execução do S2 e 3 min por execução do S3, mais a validação |

**Por que o mesmo código.** Trocar também a arbitragem impediria saber se a diferença para o pré-registro 26 vem do canal. As correções dos achados 117 e 118 ficam fora.

## Medidas, hipóteses e critério

Satisfação e reversões, com os vereditos (melhor, pior, misto e igual) e as margens, são as do [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md). A diferença é `B3F` menos `B2`, por semente. Cada cenário tem a própria resposta.

**Controle do método, no S2.** Em cada uma das dez execuções, a RSRP muda mais de 0,5 dB, descontada a potência, em no máximo 1 % das janelas. Se passar disso, a causa do achado 121 não era só esta, e as hipóteses do S2 ficam sem resposta. **No S3 não há esse controle:** o KPM dele não traz RSRP. Confere-se só que o ajuste não está no cenário gravado.

| | Hipótese | Confirmada se | Refutada se |
| :-: | :-- | :-- | :-- |
| H29.1 | o conflito continua com o canal fixo | a RDL resolve conflito em pelo menos 3 das 5 execuções do `B3F` no S2, e em pelo menos 2 das 5 no S3 | em menos que isso |
| H29.2 | a regra em uso não atende pior que a prioridade estática | satisfação "melhor" ou "igual" | "pior" |

Descrição: os mínimos da H29.1 seguem a frequência já vista com o canal sorteado, 4 de 5 no S2 e 8 de 20 no S3. Um "misto" na H29.2 é relatado como sem conclusão.

**Decisão, por cenário:**

| Condição | Conclusão |
| :-- | :-- |
| H29.1 confirmada | propor ao autor o cenário com o canal fixo, para as próximas campanhas |
| H29.1 refutada | não adotar: sem conflito, o cenário precisa ser redesenhado, com outro registro |
| controle do método falhou | não adotar e procurar a outra causa |
| falta execução válida | sem resposta |

**A H29.2 não decide a adoção.** Escolher o canal pelo resultado da RDL seria escolher o cenário que a favorece.

**Informado, sem decidir nada:** as diferenças com o canal sorteado, ao lado; as trocas de célula e quantas a rede desfaz em 2 s; no S2, o erro entre a RSRP prevista e a medida depois da troca, e quantas trocas a regra de cobertura do achado 120 recusaria, com as decisões refeitas sem simular; e os comandos inseguros na captura.

A conta está em `scripts/closed_loop/comparar_pr29.py`, com testes, escrita antes das execuções. Ela recusa execução com o canal sorteado.

## O que se espera

- **Controle do método:** passa. Nos quatro cenários com UEs parados e sem o ajuste, a RSRP não muda.
- **H29.1:** confirmada no S2, em que as propostas não dependem só do sinal. No S3, incerta: mesmo com o canal sorteado, mais da metade das sementes não teve conflito.
- **H29.2:** confirmada no S2, com diferença perto de zero. No S3 não há previsão: a diferença anterior veio de poucas sementes.
- **O nível de satisfação deve mudar** nos dois braços, sem direção prevista: um UE sem visada fica assim até o fim.

## Limites conhecidos antes de rodar

- **As sementes daqui não são as do pré-registro 26.** A comparação entre os dois canais é entre conjuntos diferentes, e só descritiva.
- **Cinco sementes** mostram efeito grande. Com o canal fixo, cada semente sorteia a visada uma vez só, e a diferença entre sementes pode aumentar.
- **Canal fixo também é uma simplificação.** Numa rede real, o canal de um UE parado muda, mas não troca de visada a cada 100 ms de forma independente.
- **O resultado vale para a RDL-N1 sem as correções dos achados 117 e 118**, que já estão na `main`.

## Regras de execução

São as do [pré-registro 27](27_s6_sem_srs.md#regras-de-execução), com estas diferenças:

- **Validação:** as duas execuções precisam ser válidas e sem o ajuste no cenário gravado, e a do S2 precisa passar no controle do método. Se não passar, a campanha não começa. Satisfação e reversões não são abertas.
- **Parada antecipada:** se uma execução gastar as duas tentativas, para só o cenário dela.
- **Análise:** se um cenário parar antes do fim, ela só roda por comando, depois de se decidir que a causa não foi externa.
- **Os arquivos de S2 e S3 só entram na `main` depois do pré-registro 26,** que usa os dois.

## Registro antes da comparação

| Item | Valor |
| :-- | :-- |
| Commit | `f88e45c6` |
| Validação | semente 29000, `B3F`, S2 e S3, em 2026-12-28: as duas válidas, e o S2 passou no controle do método |
| Emendas | 1, abaixo, de 2026-12-28, antes de qualquer execução |
| Interrupções por causa externa | nenhuma |

### Emenda 1 (2026-12-28, antes de qualquer execução): NORI com o patch 0010

- **O que muda:** as 20 execuções e a validação usam o NORI v3.00 com o patch 0010, além dos patches 0002, 0003, 0005, 0006, 0007 e 0008. Ele corrige a quebra do ns-3 ao encerrar (achado 110).
- **Por que não muda a comparação:** os dois braços usam o mesmo programa, do começo ao fim. No teste do patch, feito no S6, cinco execuções com a semente 31000 deram os mesmos resultados do NORI sem ele, por hash.
- **O que não muda:** hipóteses, critério, sementes, braços, cenários e regras de execução.
- **Patch:** ramo `fix/nori-quebra-ao-encerrar`, sha256 `f1c620de4833ebbb27aa186ca06ef338e653b486be9dd5555c34c35432140421`.

## Resultado (2026-12-28)

20 de 20 execuções válidas, todas na primeira tentativa, no commit `f88e45c6`. A análise rodou uma vez, no fim.

**Com o canal fixo, quase não há conflito para a RDL resolver.** Pelo critério, o canal fixo não é adotado: o S2 e o S3 precisam ser redesenhados, com outro registro.

| | Hipótese | S3 | S2 |
| :-: | :-- | :-- | :-- |
| – | controle do método | não se aplica | **passou**: a RSRP mudou em 0 % das janelas, nas dez execuções |
| H29.1 | o conflito continua | **refutada**: 1 de 5 execuções, e precisava de 2 | **refutada**: 0 de 5, e precisava de 3 |
| H29.2 | a regra em uso não atende pior que a prioridade estática | **confirmada**: "igual", +0,007 | **confirmada**: "igual", +0,002 |

| Média das 5 sementes | S3 `B2` | S3 `B3F` | S2 `B2` | S2 `B3F` |
| :-- | --: | --: | --: | --: |
| Satisfação | 0,870 | 0,877 | 0,484 | 0,486 |
| Reversões por execução | 0,2 | 0,2 | 4,0 | 4,4 |
| Comandos inseguros, no total | 0 | 0 | 0 | 0 |
| Trocas de célula, no total | 0 | 0 | 35 | 35 |

Descrição: valores por semente no [JSON da análise](../../reports/avaliacao/rdl_n1_pr29_resultado_20261228.json). As trocas de célula são as vistas no KPM, com ou sem pedido de xApp.

**A H29.2 quer dizer pouco aqui.** Sem conflito, os dois braços fazem quase a mesma coisa: em oito das dez sementes, a satisfação saiu idêntica.

### Por que há tão pouco conflito (descritivo, visto depois dos dados)

- **No S2, os pedidos não coincidem mais.** Com o sinal parado, a `traffic_steering` pede no máximo uma troca por execução, aos 0,2 s: três pedidos nas cinco sementes. A `qslice` só começa em 1,2 s.
- **No S3, falta pedido.** Em duas das cinco sementes, nenhuma xApp pediu nada. Em outras duas, houve um pedido de cada xApp, sem conflito. Só na 29003 a `qslice` e a `energysaver_greenran` disputaram a mesma célula. Com o canal sorteado o conflito já era raro no S3 (de 1 a 3 de 5 execuções, e 8 de 20), então aqui não dá para dizer que o canal fixo o reduziu.
- **O que isso diz do S2 anterior.** Com o canal sorteado, 4 de 5 execuções tinham conflito. A diferença sugere que boa parte dele vinha do sorteio a cada 100 ms, e não da carga ou da posição dos UEs. As sementes são outras, então a comparação é só descritiva.

### Informado, sem decidir nada

- **RSRP prevista e medida depois da troca:** iguais nas 70 trocas do S2, somados os dois braços. Com o canal sorteado, o sinal do destino mudava antes de o UE chegar. Isso confirma a causa do achado 121.
- **Trocas desfeitas em 2 s:** nenhuma.
- **Regra de cobertura do destino (achado 120):** com as decisões refeitas nas cinco execuções do `B3F` no S2, que repetem o gravado, ela deixaria na origem 2 dos 9 UEs movidos pela `traffic_steering`, nas sementes 29003 e 29005. O sinal do destino era de −135,1 e −115,5 dBm. A rede não devolveu nenhum dos dois em 2 s, e a vazão deles ficou quase nula, antes e depois (de 0 a 0,4 Mb/s). São casos de menos para avaliar a regra ([JSON](../../reports/avaliacao/rdl_n1_pr29_cobertura_20261228.json)).
- **Diferenças com o canal sorteado:** estão na tabela de [O que já se viu](#o-que-já-se-viu).

### Limites que apareceram

- **O KPM do S2 tem vazão zero falsa** (achado 122): 22,7 % das medidas de vazão, nos dois braços, em UEs que perderam o enlace e voltaram. O atraso deles também sai menor que o real, e a `qslice` decide pelo atraso. Satisfação e vazão deste resultado vêm da medida fim a fim e não têm o erro.
- **O disco do notebook quase encheu às 19:34,** no fim da simulação `B2` 29005 do S2. A execução passou em todas as conferências, e o espaço voltou em seguida.

## Execução

O roteiro do notebook é o `cluster-leve/campanha_canal.sh`. Foi ensaiado fora do cluster, com execuções fictícias: espera, falha, causa externa, retomada e prazo.

```bash
bash cluster-leve/campanha_canal.sh conferir     # só lê: commit, cenários, plano, sementes e campanhas anteriores
bash cluster-leve/campanha_canal.sh tudo         # espera os pré-registros 26, 28 e 27, valida, roda as 20 e analisa
bash cluster-leve/campanha_canal.sh situacao     # execuções válidas por cenário
```

Descrição: para o roteiro, os pré-registros 28 e 27 terminam com o `resultado.json` da análise ou, se pararam antes, com um `encerrada.txt` que diz o motivo. As etapas, uma a uma:

```bash
python scripts/closed_loop/comparar_pr29.py --plano      # as 20, na ordem: <cenário> <braço> <semente>
bash scripts/run_nori3.sh <cenário> <braço> <semente> pr29   # uma execução
python scripts/closed_loop/variacao_rsrp.py experiments/runs/pr29_S2_B3F_seed29000   # controle do método, na validação
python scripts/closed_loop/comparar_pr29.py --json resultado.json experiments/runs/pr29_S[23]_*
```
