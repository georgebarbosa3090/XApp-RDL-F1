# 28. S6 com a volta da potência livre da trava de 1 s

Registrado em 2026-12-27, antes de qualquer execução.

**Por que esta campanha.** No S6, a RDL-N1 atende pior que a prioridade estática (`B2`). Os registros apontam a trava de 1 s: ela segura a volta da potência por 2 s, e a célula perde todos os UEs ([achado 119](../07_certificacao_e_achados.md#41-achado-119-a-trava-de-1-s-e-a-queda-das-células-no-s6)).

**Pergunta.** Se a trava deixar a potência voltar logo, a célula para de perder os UEs e o serviço melhora?

## O que muda

| Pedido de potência | `B3F` (em uso) | `B3FR` (em teste) |
| :-- | :-- | :-- |
| novo corte | espera 1 s | espera 1 s |
| volta até o valor de antes do corte | espera 1 s em cada passo | aceita a cada 100 ms, em quantos passos for preciso |
| acima do valor de antes do corte | espera 1 s | espera 1 s |

Descrição: diferença entre os dois braços. Vale também para religar uma célula. A cota de PRB não muda. A volta pode ser pedida por qualquer xApp e ainda precisa vencer a disputa e passar pelos limites físicos.

A opção é `release_full_return` (`RDL_RELEASE_FULL_RETURN`), desligada por padrão ([02 §4.4](../02_modelo_de_decisao_h_rdl.md)).

## O que já se viu

- **A causa vem destes mesmos registros.** As perdas aparecem em 31 de 32 execuções da RDL e em 2 de 29 do `B2`.
- **O `B3TR` do [pré-registro 18](18_correcoes_rdl_n1.md)** solta só o primeiro passo da volta. No S6 dele, em 5 sementes: satisfação de 0,729, contra 0,712 do `B3` e 0,725 do `B2`; reversões de 19,0, contra 9,2 e 14,2. As perdas de célula continuaram nas cinco.
- **Decisões refeitas com o `B3FR`, sem simular,** sobre 76 execuções do `B3F`:

| Cenário | Execuções | Com outra decisão |
| :-- | --: | --: |
| S6 | 16 | 15 |
| S1 | 7 | 4 |
| S3 | 20 | 1 |
| S7, S8 e S8E | 33 | 0 |

Descrição: em todas, a primeira diferença é um passo da volta. A única do S6 sem diferença (semente 26015) é também a única sem perda de célula. Só a primeira diferença é exata, porque dali em diante a rede seria outra. Em 60 execuções do `B3` ([JSON](../../reports/avaliacao/rdl_n1_b3fr_refeitas_20261227.json)), a volta também aparece no S13 (5 de 5).

## Desenho

| Item | Valor |
| :-- | :-- |
| Cenário | S6 com o SRS desligado, como no [pré-registro 27](27_s6_sem_srs.md) |
| Braços | `B2` (prioridade estática), `B3F` (em uso) e `B3FR` |
| Sementes | 28001 a 28005, nunca usadas |
| Execuções | 15, com os três braços em cada semente e a ordem alternada |
| Validação antes | semente 28000, `B3FR`, fora da comparação |
| Caminho | NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Código da RDL | um commit só, igual nos três braços, com as correções dos achados 117 e 118 |
| Onde e quando | no notebook, depois do pré-registro 26 |
| Duração prevista | cerca de 2 h, pelos tempos do S6 no pré-registro 26 |

**Por que sem SRS.** Com ele, o 5G-LENA abortou em 4 de 20 sementes do `B3F`, e a comparação ficaria incompleta. Os números daqui não se misturam com os do S6 com SRS.

**Por que o `B3F` roda de novo.** O SRS e o código mudaram. Ele também mostra se as perdas de célula ainda acontecem nessas condições.

## Medidas, hipóteses e critério

Satisfação e reversões, com os vereditos (melhor, pior, misto e igual) e as margens, são as do [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md). Perda de célula é a do achado 119: a célula tinha UEs e fica sem nenhum, sem `HANDOVER` no segundo anterior.

| | Hipótese | Confirmada se | Refutada se |
| :-: | :-- | :-- | :-- |
| H28.1 | com a volta livre, a célula deixa de perder os UEs | o `B3FR` tem perda em no máximo 1 das 5 execuções | tem em 2 ou mais |
| H28.2 | a RDL atende melhor que hoje | satisfação "melhor" que a do `B3F` | qualquer outro veredito |
| H28.3 | não fica pior que a prioridade estática nem menos segura | satisfação não "pior" que a do `B2` e nenhum comando inseguro do `B3FR` na captura | satisfação "pior" ou algum comando inseguro |

**Controle do método.** A H28.1 só vale se o `B3F` tiver perda em pelo menos 3 das 5 execuções. Sem isso, o problema não apareceu, e ela fica sem resposta.

**Decisão:**

| Condição | Conclusão |
| :-- | :-- |
| as três confirmadas, e no máximo 1 reversão por execução a mais que o `B2`, em média | propor a campanha do `B3FR` nos outros cenários |
| as três confirmadas, com mais reversões que isso | levar ao autor: atende melhor, mas oscila mais |
| alguma refutada ou sem resposta | manter o `B3F` |
| falta execução válida | sem resposta |

**O padrão não muda com esta campanha.** O S1, o S3 e o S13 também teriam outras decisões, e precisam ser medidos antes.

**Informado, sem decidir nada:** reversões contra o `B3F`, vazão, atraso, tempo de cada volta e quantas voltas foram aceitas dentro de 1 s.

A conta está em `scripts/closed_loop/comparar_pr28.py`, com testes, escrita antes das execuções. Ela recusa execução com o SRS ligado e volta livre num braço que não a tem.

## O que se espera

- **H28.1:** confirmada, se a causa for a do achado.
- **H28.2:** confirmada, com ganho parecido com a diferença atual para o `B2` (0,01 a 0,05). Pode sair "misto", porque o ganho é próximo da margem de 0,02.
- **H28.3:** confirmada.
- **Reversões:** mais que no `B3F`, e talvez mais que no `B2`. No `B3TR`, soltar a volta dobrou o número, porque a xApp recupera a potência antes e pode cortar de novo antes.

## Limites conhecidos antes de rodar

- **A correção nasceu do S6 e é testada no S6.** Um bom resultado confirma a causa, e não um ganho geral.
- **Cinco sementes** mostram efeito grande; um ganho perto da margem pode ficar sem conclusão clara.
- **A queda do enlace continua sem registro no NORI.** O que se mede é a célula ficar vazia.
- **A volta livre também passa por cima do intervalo pedido por A1** (`cooling_lockout_ms`), como no `B3TR`. As rApps daqui não o pedem. Antes de virar padrão, é preciso decidir se a política do operador prevalece.

## Regras de execução

São as do [pré-registro 27](27_s6_sem_srs.md#regras-de-execução): causa externa não gasta tentativa, e a campanha para se uma execução gastar as duas tentativas. A validação precisa ser válida, com o SRS desligado e ao menos uma volta aceita dentro de 1 s; satisfação e reversões dela não são abertas. A análise roda uma vez, com a campanha encerrada.

## Registro antes da comparação

| Item | Valor |
| :-- | :-- |
| Commit | anotado ao validar |
| Emendas | nenhuma |
| Interrupções por causa externa | nenhuma |

## Execução

```bash
python scripts/closed_loop/comparar_pr28.py --plano      # as 15, na ordem: <cenário> <braço> <semente>
bash scripts/run_nori3.sh S6 <braço> <semente> pr28      # uma execução
python scripts/closed_loop/comparar_pr28.py --json resultado.json experiments/runs/pr28_S6_*
```
