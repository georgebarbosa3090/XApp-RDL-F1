# 34. S6 com o simulador corrigido: sementes 27008 e 27018

Registrado em 2026-12-31, antes de qualquer execução nova. Pedido do autor: refazer com o defeito corrigido, com alta prioridade.

**Pergunta.** Quanto teriam atendido o `B3F` em 27008 e o `B3FR` em 27018 sem o defeito do simulador?

## Limitação do simulador e correção

| | |
| :-- | :-- |
| **Limitação** | No 5G-LENA v5.1, o contador das conexões comuns vai até 254 e invade os números de acesso 52 a 63, reservados ao handover. Dois UEs ficam com a mesma identidade, e o que já estava conectado para de receber dados. |
| **Quando aparece** | Só depois de um handover, quando há muitas reconexões: são precisas mais de 52 entradas na rede. |
| **Correção** | Patch [`0011`](../../docker/nori/patches-nr/0011-nr-preambulo-fora-da-reserva.patch), no `NrUeMac::SendRaPreamble`: o contador volta a zero ao chegar em 52. O número é o que a célula anuncia, e não uma constante nova. |
| **O que não muda** | O próprio código já sorteava um número de 0 a 51 e o descartava em seguida. Nenhum sorteio é criado ou retirado. |
| **Estado** | Em compilação em 2026-12-31. Ainda não comprovada; este registro é a prova. |

A causa, com a conferência em 100 execuções, está no [pré-registro 32](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/feat/pr32-ate-30-sementes/docs/preregistros/32_ate_30_sementes.md).

- **A reserva esquecida continua lá.** Com o contador limitado, nenhuma conexão comum chega a ela, e por isso não foi preciso mexer nela.
- **As campanhas em andamento não recebem o patch.** Pré-registros 26, 30 (N12A), 31 e 33 seguem com o simulador em que foram registrados. Adotar a correção é outra decisão do autor.

## Desenho

| Item | Valor |
| :-- | :-- |
| Cenário | S6 sem SRS, igual ao dos pré-registros 27 e 32 |
| Sementes | 27008 e 27018 |
| Regras | `B2`, `B3F`, `B3FR` e `B3FRD` |
| Código da RDL | `babb894f`, o do bloco 31, que tem as quatro regras |
| Simulador | imagem `v3.00-rdl.1`; só o módulo `nr` é recompilado, com o patch 0011 |
| Onde | servidor remoto, só na fila 1, uma execução por vez |

1. **Controle com o simulador original:** `B3F` e `B3FR`, 4 execuções, prefixo `pr34o`. As execuções publicadas são do notebook, com outra compilação. Isto mostra se o servidor repete os mesmos números.
2. **Simulador corrigido:** as quatro regras, 8 execuções, prefixo `pr34c`.
3. **Volta ao simulador original,** conferida por hash, antes de o S4 do pré-registro 26 continuar.

**O S4 do pré-registro 26 cede a fila 1** e segue na fila 2. As duas filas têm RIC, xApps e simulador próprios. Dois fatos de 2026-12-31, da preparação deste registro:

- **26015 (`B2`)** ficou sem valor às 08:52: a compilação sobrecarregou a máquina, e a RDL não respondeu a uma janela. Será repetida, como o pré-registro 26 prevê.
- **26017 (`B2`)** começou na fila 1 no instante da pausa e foi interrompida com menos de 2 min. Roda inteira depois e não conta como tentativa.

## O que confirma a correção

| | Esperado | Medida |
| :-: | :-- | :-- |
| C34.1 | o defeito aparece no controle | UEs parados em `B3F` 27008 e em `B3FR` 27018 |
| C34.2 | o defeito some com o patch | nenhum UE previsto pelo defeito fica parado nas mesmas execuções |
| C34.3 | o patch não muda o que não tinha o defeito | `B2` e `B3FRD` com a mesma vazão por UE de antes, por hash, se o servidor repetir o notebook |

- **Se C34.1 falhar,** as execuções corrigidas não medem o efeito do patch, e isso é dito.
- **Se C34.2 falhar,** a correção não serve e não é proposta.
- **"Parado"** é ficar 1 s ou mais sem receber nada, como em `preambulo_ues.py`. Conta: `scripts/closed_loop/comparar_pr34.py`, publicado antes das execuções; nas 8 publicadas, ele repete os valores conhecidos (0,589 e 0,690).

## Como os números entram

- Os resultados publicados do pré-registro 32 **não são trocados**. Os refeitos entram ao lado, marcados como refeitos.
- As quatro regras rodam, e não só as duas prejudicadas, para que a comparação dentro de cada semente use o mesmo simulador.
- A conta do bloco 31 com os valores refeitos nas duas sementes é descritiva. São sementes escolhidas por terem o defeito, e não uma amostra nova.
- Execução inválida é repetida uma vez, com a mesma semente.

## Emenda 1

2026-12-31, depois da primeira execução de controle e antes das outras. O `B3F` 27008, refeito aqui com o simulador **original**, não repetiu o notebook: satisfação de 0,755, e não de 0,589, com nenhum UE parado.

**Causa.** Em malha fechada, a mesma semente não garante a mesma execução. As políticas A1 dos rApps chegam no tempo do relógio, e não no da simulação. Aos 1,6 s, os pesos já eram outros:

| Aos 1,6 s | Peso do SLA | Peso da energia |
| :-- | --: | --: |
| Notebook | 0,75 | 0,10 |
| Servidor | 0,35 | 0,45 |

O rádio foi idêntico até 3,7 s, logo depois dos primeiros handovers, que saíram em ordem um pouco diferente.

**O que muda.** Só as execuções em malha fechada não provam a correção: um resultado melhor pode vir de outra sequência de decisões. Entra uma **repetição sem RIC**:

- Os comandos gravados de cada execução publicada são reaplicados no mesmo instante e na mesma ordem.
- Cada uma das 8 execuções roda com o módulo original e com o corrigido. A única diferença é o patch 0011.

| | Esperado na repetição | Medida |
| :-: | :-- | :-- |
| R1 | o módulo original repete a execução publicada | mesmo hash de `rdl_kpi_por_ue.csv` |
| R2 | a correção acaba com os UEs parados | nenhum UE sem dados no fim em `B3F` 27008 e `B3FR` 27018 |
| R3 | a correção não muda as outras seis | mesmo hash com os dois módulos, onde não há previsão de defeito |

- **C34.1 a C34.3** passam a ser respondidas por R1 a R3. As execuções em malha fechada continuam, como planejado, e são descritivas.
- **Limite:** na repetição corrigida, os comandos são os que a RDL escolheu vendo os UEs parados. Sem o defeito, ela poderia ter escolhido outros.

### Correção da emenda 1

2026-12-31, antes das repetições. A causa escrita acima está errada para a 27008. A política A1 chegou 0,4 s depois no servidor, mas os comandos de 0,4 a 3,6 s foram os mesmos nas duas máquinas, e os handovers saíram na mesma ordem. O rádio se separou aos 3,7 s: nove UEs que perderam a célula 2 voltaram pela 1 no notebook e pela 3 no servidor. **A causa não foi identificada** ([achado 125](../07_certificacao_e_achados.md)). O plano das repetições não muda; se R1 falhar, a diferença vem do simulador, e não do RIC.

## Emenda 2

2026-12-31, depois das 16 repetições do S6 e antes das do S2.

**R1 falhou nas duas execuções que tinham o defeito.** Com os mesmos comandos e o módulo original, a 27008 `B3F` e a 27018 `B3FR` não repetiram o notebook, e o defeito não apareceu. Como não apareceu sem a correção, a ausência dele com a correção não prova nada.

**O que se soube no caminho.** Quatro rodadas de 4 s da 27008 `B3F` deram o mesmo resultado, byte a byte. O simulador se repete na mesma máquina e na mesma compilação; entre a do notebook e a da imagem, não.

**A prova passa para execuções feitas neste servidor, com o mesmo simulador.** Entre as que têm o defeito previsto e UEs parados, entram duas do S2 do pré-registro 26:

| Execução | UEs previstos | Previstos e parados | Primeiro instante |
| :-- | --: | --: | --: |
| `pr26_S2_B2_seed26009` | 8 | 6 | 11,9 s |
| `pr26_S2_B2_seed26001` | 3 | 3 | 12,5 s |

| | Esperado | Medida |
| :-: | :-- | :-- |
| P1 | o módulo original repete a execução | mesmo hash de `rdl_kpi_por_ue.csv` |
| P2 | com o corrigido, os UEs previstos deixam de parar pelo defeito | UEs parados nas duas rodadas |
| P3 | até a primeira colisão, a correção não muda nada | instante da primeira diferença |

A correção só é dada como comprovada se P1 e P2 valerem nas duas. Só os UEs parados são contados: a satisfação do pré-registro 26 segue fechada até o fim dele.

## Resultado no S6 (2026-12-31)

Foram 12 execuções em malha fechada, todas válidas, e 16 repetições sem o RIC. **Nenhum UE terminou sem dados em nenhuma das 28.** Como isso também vale para o simulador original, o S6 não prova a correção.

### Refeitas em malha fechada

Satisfação e, entre parênteses, UEs sem dados no fim.

| Semente | Regra | Publicada (notebook) | Refeita, simulador original | Refeita, simulador corrigido |
| :-- | :-- | --: | --: | --: |
| 27008 | `B2` | 0,735 (0) | – | 0,735 (0) |
| 27008 | `B3F` | **0,589 (12)** | 0,755 (0) | 0,753 (0) |
| 27008 | `B3FR` | 0,687 (0) | 0,738 (0) | 0,738 (0) |
| 27008 | `B3FRD` | 0,698 (0) | – | 0,762 (0) |
| 27018 | `B2` | 0,721 (0) | – | 0,721 (0) |
| 27018 | `B3F` | 0,710 (0) | 0,706 (0) | 0,712 (0) |
| 27018 | `B3FR` | **0,690 (10)** | 0,705 (0) | 0,698 (0) |
| 27018 | `B3FRD` | 0,716 (0) | – | 0,716 (0) |

Descrição: uma linha por execução, com reversões, comandos, handovers e tempo de decisão, em [`rdl_n1_pr34_execucoes_20261231.csv`](../../reports/avaliacao/rdl_n1_pr34_execucoes_20261231.csv).

- **Dentro do mesmo simulador, a correção quase não muda a nota:** no máximo 0,008 de diferença entre o original e o corrigido.
- **A diferença grande é entre o notebook e o servidor,** e não entre o original e o corrigido. Ela não pode ser creditada à correção.
- **Na 27008, a `B3F` fica acima da `B2`** neste simulador (+0,019). Na publicada, com os 12 UEs parados, ficava abaixo (−0,145).
- São duas sementes escolhidas por terem o defeito. Os resultados publicados do pré-registro 32 não mudam.

### Repetição dos comandos gravados

| | Resultado |
| :-: | :-- |
| R1 | **falhou:** três das oito repetem o notebook byte a byte; as cinco restantes se separam entre 3,7 e 18,5 s |
| R2 | sem valor como prova: o original também não teve UE parado |
| R3 | o módulo corrigido dá o mesmo resultado em cinco das oito; nas outras três (`B3F` 27008, `B3F` 27018 e `B3FR` 27018), todas com handovers, a diferença aparece a partir de 10,3 s e muda a nota em até 0,009 |

**De onde vem a diferença entre as máquinas.** Os comandos eram os mesmos, e não havia RIC. Logo, ela vem do simulador. Na 27008, nove UEs perdem a célula 2 aos 3,6 s; no notebook voltam pela 1, e aqui, sempre pela 3. As duas compilações diferem no perfil e no conjunto de patches, e não sei qual dos dois pesa.

Dados: `experiments/runs/pr34*`, `experiments/repeticoes/pr34/` e `experiments/campanhas_nori3/pr34/`.

## Resultado no S2 e emenda 3 (2026-12-31)

| | Resultado |
| :-: | :-- |
| P1 | **falhou nas duas:** a repetição sem o RIC se separa da execução ao vivo aos 1,1 s, com o mesmo simulador (mesmos hashes) e o mesmo cenário |
| P2 | **sem valor como prova:** a medida não separa o defeito |
| P3 | o original e o corrigido só se separam aos 7,7 s (26009) e aos 8,1 s (26001) |

**Por que a P2 não serve.** No S2, de 16 a 22 dos 30 UEs passam 1 s ou mais sem dados em qualquer rodada, com ou sem a correção. Coincidir com um UE previsto, então, não mostra que a causa foi o defeito.

**A prova passa a ser direta.** O programa de teste ganha duas linhas de registro, sem mudar decisões: o UE escreve o número com que entra e o tipo da entrada (comum ou por handover); a célula escreve se o número já estava reservado.

| | Esperado | Medida |
| :-: | :-- | :-- |
| D1 | com o original, entradas comuns usam números de 52 a 63 e a célula entrega a identidade reservada a outro UE | pelo menos um caso por execução |
| D2 | com o corrigido, nenhuma entrada comum passa de 51 | zero casos |
| D3 | com o corrigido, as entradas por handover seguem com números de 52 a 63 | todas |

São as mesmas duas execuções do S2. A correção só é dada como comprovada se D1, D2 e D3 valerem nas duas.

## Emenda 4 (2026-12-31)

**Por que a P1 falhou: o relatório de medidas do E2 muda a simulação.** Para informar o sinal de cada UE, a terminação E2 consulta o modelo de propagação (`E2Interface::XappRdlUeRadio`, patch 0005). O modelo sorteia quando é consultado. Sem o RIC não há consulta, e os sorteios seguintes mudam.

O teste foi feito na 26009, até 2,7 s:

| Repetição | Linhas diferentes da execução ao vivo |
| :-- | --: |
| sem as consultas do E2 | 386 de 780 |
| com as mesmas consultas, a cada 0,2 s | **0 de 780** |

Outras três rodadas de 1,2 s, com a memória arrumada ou preenchida de outro jeito, saíram iguais à repetição comum. O simulador não depende da posição na memória.

**A prova é refeita com as consultas.** As rodadas da emenda 3 estavam em 1,7 e 3,4 s de 20 s e foram interrompidas, sem uso. Valem agora, nas mesmas duas execuções, com o registro dos acessos:

| | Esperado |
| :-: | :-- |
| P1 | o original repete a execução ao vivo: mesmo hash de `rdl_kpi_por_ue.csv` |
| D1 | com o original, pelo menos uma entrada comum recebe a identidade reservada a outro UE |
| D2 | com o corrigido, nenhuma entrada comum usa número acima de 51 |
| D3 | com o corrigido, as entradas por handover seguem com números de 52 a 63 |
| D4 | os dois só se separam a partir da primeira entrada comum acima de 51 |

A correção só é dada como comprovada se as cinco valerem nas duas execuções.

## Resultado da emenda 4 (2026-12-31)

**Pelo critério registrado, a correção não é dada como comprovada:** a P1 falhou nas duas execuções. As quatro verificações diretas valeram nas duas.

| | S2 `B2` 26009 | S2 `B2` 26001 |
| :-: | :-- | :-- |
| P1 | **falhou:** igual à execução ao vivo até 16,2 s; 804 de 5.970 linhas diferentes | **falhou:** igual até 6,3 s; 3.274 de 5.970 |
| D1 | vale: 2 identidades reservadas entregues a outro UE, aos 8,4 e 8,8 s | vale: 1, aos 8,3 s |
| D2 | vale: 0 de 86 entradas comuns acima de 51 (no original, 29 de 81) | vale: 0 de 79 (no original, 35 de 87) |
| D3 | vale: 33 handovers, com números de 52 a 63 | vale: 7 handovers, de 52 a 55 |
| D4 | vale: primeira entrada comum acima de 51 aos 7,1 s; separação aos 8,5 s | vale: aos 7,9 s; separação aos 8,3 s |

- **O que fica mostrado:** neste cenário, o simulador original entrega a um UE a identidade reservada a outro, e o corrigido não fez isso em nenhuma das duas rodadas.
- **O que não fica mostrado:** a repetição não é cópia exata da execução publicada, e a causa da diferença que sobra não é conhecida. Na 26009, os casos ocorrem antes de 16,2 s, quando as duas ainda são iguais; na 26001, ocorrem depois da separação.
- O critério não foi mudado depois dos dados. Adotar a correção na imagem das campanhas é outra decisão, ainda não tomada.
- As duas rodadas da 26001 ficaram em pausa enquanto a campanha ocupava a máquina, e a conexão do `kubectl` caiu após 4 h. Os processos seguiam vivos e foram retomados do mesmo ponto.

**Controle no S6.** As duas execuções da `B3F` refeitas neste servidor com o simulador original foram repetidas sem o RIC. O resultado foi idêntico nas duas (mesmo hash). O S6 não configura o canal, e por isso as medidas do E2 não o alteram.

Dados: `experiments/repeticoes/pr34/pr34m_*` e [`acessos_s2.json`](../../experiments/repeticoes/pr34/acessos_s2.json), com o avaliador [`acessos_pr34.py`](../../scripts/closed_loop/acessos_pr34.py). O programa de teste usa [`nori-nli-medidas-do-e2.patch`](../../docker/nori/patches-nr/nori-nli-medidas-do-e2.patch) e [`nr-registro-dos-acessos.patch`](../../docker/nori/patches-nr/nr-registro-dos-acessos.patch), que não entram na imagem das campanhas. Os testes curtos da emenda 4 e as quatro rodadas de 4 s estão em [`pr34_testes_curtos`](../../experiments/repeticoes/pr34_testes_curtos/README.md).

## Decisão do autor (2027-01-01): correção só nas campanhas futuras

- **Entra** em toda campanha ainda não preparada nesta data, em todas as regras comparadas. O pré-registro de cada uma declara o patch 0011 e que ele não foi comprovado pelo critério desta prova.
- **Não entra** nos pré-registros 26, 30, 31 e 33, já em curso ou armados. Eles seguem com o simulador original, como registrados.
- **Comparação:** execuções com e sem a correção não entram na mesma comparação entre regras.
- **Como:** [`trocar_nr.sh`](../../scripts/trocar_nr.sh) põe o módulo corrigido (sha256 `f13368ef…`) antes da campanha, e o manifesto de cada execução grava o patch. A imagem publicada não muda.
- **Falta:** o módulo foi compilado para a imagem deste servidor. Uma campanha no notebook precisa do patch compilado lá.
