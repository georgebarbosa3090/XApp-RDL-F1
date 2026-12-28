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
| Commit | a anotar antes da validação |
| Emendas | nenhuma |
| Interrupções por causa externa | nenhuma |

## Resultado

A preencher depois da campanha.

## Execução

```bash
python scripts/closed_loop/comparar_pr31.py --plano      # as 15, na ordem: <cenário> <braço> <semente>
bash scripts/run_nori3.sh S6 <braço> <semente> pr31      # uma execução
python scripts/closed_loop/comparar_pr31.py --json resultado.json experiments/runs/pr31_S6_*
```
