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

**O que se soube no caminho.** Três rodadas de 4 s da 27008 `B3F` deram o mesmo resultado, byte a byte. O simulador se repete na mesma máquina e na mesma compilação; entre a do notebook e a da imagem, não.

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
