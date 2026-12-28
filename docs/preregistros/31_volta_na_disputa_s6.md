# 31. S6 com a volta da potência livre da trava e da disputa

Registrado em 2026-12-28, antes de qualquer execução.

**Por que esta campanha.** No [pré-registro 28](28_volta_da_potencia_s6.md#resultado-2026-12-28), soltar a trava de 1 s não impediu que as células do S6 perdessem os UEs. Quem passou a segurar a volta da potência foi a disputa com o passo já em vigor, de outra xApp ([achado 119](../07_certificacao_e_achados.md#41-achado-119-a-trava-de-1-s-e-a-queda-das-células-no-s6)).

**Pergunta.** Se esse passo também sair da disputa, a célula para de perder os UEs e o serviço melhora?

## O que muda

| Pedido de potência | `B3F` (em uso) | `B3FRD` (em teste) |
| :-- | :-- | :-- |
| novo corte | espera 1 s e disputa com o valor em vigor | igual ao `B3F` |
| volta até o valor de antes do corte | espera 1 s em cada passo e disputa com o passo em vigor | aceita a cada 100 ms, sem disputar com o passo em vigor |
| volta com um corte em vigor | disputa com o corte | disputa com o corte, sem esperar 1 s |
| acima do valor de antes do corte | espera 1 s e disputa | igual ao `B3F` |

Descrição: diferença entre os dois braços. Se um pedido da janela para a célula não for de volta, a disputa é a do `B3F`. Limites físicos e conflitos com outros controles valem nos dois. O `B3FRD` é o `B3FR` do pré-registro 28 com a mudança da disputa.

A opção é `release_return_dispute` (`RDL_RELEASE_RETURN_DISPUTE`), desligada por padrão ([02 §4.4](../02_modelo_de_decisao_h_rdl.md)).

## O que já se viu

- **A causa vem dos registros do pré-registro 28.** No `B3FR`, a disputa recusou 141 pedidos de volta, e a trava, nenhum.
- **Decisões refeitas com o `B3FRD`, sem simular.** Ele muda alguma decisão em 30 de 31 execuções do S6. Só a primeira diferença de cada execução é exata ([JSON](../../reports/avaliacao/rdl_n1_b3frd_refeitas_20261228.json)).
- **Alcance estimado** nas nove perdas do `B3FR`: seis seriam evitadas, duas não, e uma é indefinida ([JSON](../../reports/avaliacao/rdl_n1_b3frd_alcance_20261228.json)).
- **As duas não alcançadas são do começo da execução.** A célula parte de 7 dBm, e a volta livre só vai até o valor de antes do corte, abaixo das vizinhas.

## Desenho

| Item | Valor |
| :-- | :-- |
| Cenário | S6 com o SRS desligado, como no pré-registro 28 |
| Braços | `B2` (prioridade estática), `B3F` (em uso) e `B3FRD` |
| Sementes | 31001 a 31005, nunca usadas |
| Execuções | 15, com os três braços em cada semente e a ordem alternada |
| Validação antes | semente 31000, `B3FRD`, fora da comparação |
| Caminho | NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Código da RDL | um commit só, igual nos três braços, com as correções dos achados 117 e 118 |
| Onde | no notebook |
| Duração prevista | cerca de 2 h, pelo tempo do pré-registro 28 |

**Por que o `B2` e o `B3F` rodam de novo.** As sementes mudaram, e a comparação é feita semente a semente. O `B3F` também mostra se as perdas ainda acontecem.

**Por que o `B3FR` não roda.** Ele já foi reprovado. O efeito separado da trava e da disputa fica sem medida.

## Medidas, hipóteses e critério

Satisfação e reversões, com os vereditos (melhor, pior, misto e igual) e as margens, são as do [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md). Perda de célula é a do achado 119: a célula tinha UEs e fica sem nenhum, sem `HANDOVER` no segundo anterior.

**Perda do começo da execução:** nos 2,2 s anteriores houve um corte, e o valor de antes dele já era menor que a potência da vizinha mais forte. Voltar a esse valor não bastaria. Perda sem corte nos 2,2 s conta contra o braço.

| | Hipótese | Confirmada se | Refutada se |
| :-: | :-- | :-- | :-- |
| H31.1 | com a volta livre, a célula deixa de perder os UEs | o `B3FRD` tem perda, fora do começo, em no máximo 1 das 5 execuções | tem em 2 ou mais |
| H31.2 | a RDL atende melhor que hoje | satisfação "melhor" que a do `B3F` | qualquer outro veredito |
| H31.3 | não fica pior que a prioridade estática nem menos segura | satisfação não "pior" que a do `B2` e nenhum comando inseguro do `B3FRD` na captura | satisfação "pior" ou algum comando inseguro |

**Controle do método.** A H31.1 só vale se o `B3F` tiver perda, fora do começo, em pelo menos 3 das 5 execuções. Sem isso, ela fica sem resposta.

**A separação do começo não esconde as outras perdas.** Aplicada às 55 execuções do S6 dos pré-registros 18, 26 e 28, ela separa 3 de 67 perdas, todas aos 3,6 s. Ela só vale para a H31.1: a decisão abaixo olha também o total.

**Decisão,** pela primeira linha que valer:

| Condição | Conclusão |
| :-- | :-- |
| falta execução válida | sem resposta |
| H31.1 ou H31.3 não confirmada, ou satisfação "pior" que a do `B3F` | manter o `B3F` |
| `B3FRD` com perda, de qualquer tipo, em 2 ou mais execuções | manter o `B3F` e tratar antes a perda do começo |
| mais de 1 reversão por execução acima do `B2`, em média | levar ao autor: a célula não perde os UEs, mas a RDL oscila mais |
| H31.2 confirmada | propor a campanha do `B3FRD` nos outros cenários |
| H31.2 refutada | propor mais sementes no S6, para medir o ganho |

**O padrão não muda com esta campanha.** O S1, o S3 e o S13 também teriam outras decisões, e precisam ser medidos antes.

**Informado, sem decidir nada:** reversões contra o `B3F`, vazão, atraso, tempo de cada volta, voltas aceitas dentro de 1 s e passos que saíram da disputa.

A conta está em `scripts/closed_loop/comparar_pr31.py`, com testes, escrita antes das execuções. Ela recusa execução com o SRS ligado e volta livre num braço que não a tem.

## O que se espera

- **H31.1:** confirmada, se a causa for a do achado 119.
- **H31.2:** incerta. O `B3FR` deu +0,016 com as perdas presentes, perto da margem de 0,02, e pode sair "misto" de novo.
- **H31.3:** confirmada.
- **Perda do começo:** em 1 ou 2 das 5 execuções, o que pode levar à terceira linha da decisão.
- **Reversões:** sem previsão. Voltar antes permite cortar de novo antes, mas no `B3FR` elas caíram.

## Limites conhecidos antes de rodar

- **A correção nasceu do S6 e é testada no S6.** Um bom resultado confirma a causa, e não um ganho geral.
- **Cinco sementes** mostram efeito grande; um ganho perto da margem pode ficar sem conclusão clara.
- **A queda do enlace continua sem registro no NORI.** O que se mede é a célula ficar vazia.
- **A prioridade vale menos na volta.** O passo de uma xApp mais prioritária deixa de segurar o de outra, só para devolver o que foi cortado.
- **A volta livre também passa por cima do intervalo pedido por A1** (`cooling_lockout_ms`), como no pré-registro 28. As rApps daqui não o pedem.

## Regras de execução

São as do [pré-registro 27](27_s6_sem_srs.md#regras-de-execução): causa externa não gasta tentativa, e a campanha para se uma execução gastar as duas tentativas. A validação precisa ser válida, com o SRS desligado e ao menos um passo fora da disputa; sem isso, a campanha não começa. Satisfação e reversões dela não são abertas. A análise roda uma vez, com a campanha encerrada.

## Registro antes da comparação

| Item | Valor |
| :-- | :-- |
| Commit | `babb894f` |
| Emendas | nenhuma |
| Validação | semente 31000, válida, com 10 voltas dentro de 1 s e 2 passos fora da disputa |
| Interrupções por causa externa | nenhuma |
| Tentativas sem valor | duas, `B2` 31001 e `B3FRD` 31001: simularam os 20 s, e o ns-3 quebrou ao encerrar ([achado 110](../07_certificacao_e_achados.md)). Cada uma gastou uma tentativa, e as repetições foram válidas, com os mesmos resultados (por hash) |

## Resultado (2026-12-28)

15 de 15 execuções válidas, no commit `babb894f`. A análise rodou uma vez, no fim.

**Pelo critério, o `B3F` fica, e a perda do começo da execução vem antes.** As três hipóteses foram confirmadas, mas o `B3FRD` ainda perdeu uma célula em 2 das 5 execuções, e a decisão tolerava 1.

| | Hipótese | Resultado |
| :-: | :-- | :-- |
| H31.1 | a célula deixa de perder os UEs, fora do começo | **confirmada**: nenhuma perda no `B3FRD`; o controle vale, com 5 de 5 no `B3F` |
| H31.2 | atende melhor que o `B3F` | **confirmada**: "melhor", +0,029 em média |
| H31.3 | não atende pior que o `B2` e é segura | **confirmada**: "igual" (+0,003) e nenhum comando inseguro |

| Média das 5 sementes | `B2` | `B3F` | `B3FRD` |
| :-- | --: | --: | --: |
| Satisfação | 0,722 | 0,696 | 0,725 |
| Vazão (Mb/s) | 17,7 | 17,1 | 17,8 |
| Atraso médio (ms) | 143 | 161 | 146 |
| Reversões por execução | 6,2 | 9,8 | 14,6 |
| Perdas de célula, no total | 1 | 11 | 2 |

Descrição: valores por semente no [JSON da análise](../../reports/avaliacao/rdl_n1_pr31_resultado_20261228.json).

| Diferença de satisfação | 31001 | 31002 | 31003 | 31004 | 31005 | IC 95 % da média |
| :-- | --: | --: | --: | --: | --: | :-- |
| `B3FRD` − `B3F` | −0,002 | +0,009 | +0,095 | +0,030 | +0,012 | −0,020 a 0,077 |
| `B3FRD` − `B2` | +0,002 | −0,001 | −0,008 | +0,028 | −0,005 | −0,015 a 0,021 |

Descrição: diferença semente a semente, com o cenário igual nos braços.

### O alcance de cada veredito

- **O ganho sobre o `B3F` depende muito da semente 31003,** em que o `B3F` perdeu duas células cedo. Sem ela, a média cai para +0,012, abaixo da margem de 0,02. O intervalo de 95 % passa pelo zero.
- **O efeito sobre as perdas é o resultado mais firme:** de 11 para 2, e de 5 execuções para 2.
- **Contra o `B2`, é empate.** A RDL deixa de perder para a prioridade estática no S6, mas não a supera.
- **A RDL oscila mais.** São 8,4 reversões por execução acima do `B2`, com 39 numa só (31004). Mesmo sem a perda do começo, a linha seguinte da decisão levaria o caso ao autor.

### As duas perdas que sobraram (descritivo, visto depois dos dados)

São as mesmas do `B3F`: mesma semente, célula, instante e número de UEs.

| Execução | Célula | Aos 0,6 s | Aos 1,6 s | De 1,8 ou 2,0 s em diante | Volta a 10 dBm | Perda |
| :-- | :-: | :-- | :-- | :-- | --: | :-- |
| `B3FRD` 31003 | 1 | todas em 7 dBm | ela cai a 4; as vizinhas sobem a 10 | 7 dBm | 3,0 s | 3,6 s, 9 UEs |
| `B3FRD` 31004 | 3 | todas em 7 dBm | ela cai a 4; as vizinhas sobem a 10 | 7 dBm | 2,8 s | 3,6 s, 7 UEs |

Descrição: potência em vigor por janela. A volta a 7 dBm foi logo aceita. O pedido de 10 dBm passa do valor de antes do corte e esperou a trava de 1 s, como registrado.

**O motivo:** a volta livre usa como teto o valor de antes do corte. No começo, esse valor é o de partida (7 dBm), menor que o das vizinhas.

### O que recusou os pedidos de volta

| Pedido de volta, até o valor de antes do corte | `B3F` | `B3FRD` |
| :-- | --: | --: |
| aceito | 62 | 101 |
| recusado pela trava de 1 s | 219 | 0 |
| recusado na disputa, para um valor do CCO | 15 | 32 |

Descrição: pedidos de aumento de potência nas cinco execuções de cada braço. No `B3FR` do pré-registro 28, a disputa recusou 141. Conta em [`recusas_da_volta.py`](../../scripts/closed_loop/recusas_da_volta.py), com os [números por perda](../../reports/avaliacao/rdl_n1_pr31_recusas_da_volta_20261228.json).

**O que vem depois:** tratar a perda do começo exige outra mudança e outro pré-registro. O `B3FRD` continua desligado por padrão.

## Execução

```bash
python scripts/closed_loop/comparar_pr31.py --plano      # as 15, na ordem: <cenário> <braço> <semente>
bash scripts/run_nori3.sh S6 <braço> <semente> pr31      # uma execução
python scripts/closed_loop/comparar_pr31.py --json resultado.json experiments/runs/pr31_S6_*
```
