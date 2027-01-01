# 32. Campanhas 30, 28, 31 e 17 até 30 sementes

Registrado em 2026-12-29, antes de qualquer execução nova. Pedido do autor: completar até 30 sementes as campanhas que rodaram no notebook, nesta ordem.

**Pergunta.** Os resultados que saíram de 5 sementes se mantêm com sementes que ninguém viu?

**O que já se sabe.** Os resultados das primeiras sementes são conhecidos. Por isso, **as hipóteses usam só as sementes novas**. A conta com as 30 é descritiva e aparece ao lado. Os resultados publicados dos registros 17, 28, 30 e 31 não mudam.

## Desenho

| Ordem | Bloco | Cenário | O que roda agora | Execuções |
| --: | :-- | :-- | :-- | --: |
| 1 | [30](30_prioridade_com_validacao_s7.md) | S7 | `B2`, `B2V` e `B3F`, sementes 30006 a 30030 | 75 |
| 2 | 28 | S6 sem SRS | `B3FR`, sementes 27001 a 27025 | 25 |
| 3 | 31 (`B3FRD`) | S6 sem SRS | `B3FRD`, sementes 27001 a 27025 | 25 |
| 4 | [17](17_rdl_n1_b0_b3_ric_real.md) | S7, S8, S3, S0, S6 e S1 | `B0`, `B1` e `B3`; no S0, também `B2` | 425 |
| | **Total** | | | **550** |

Descrição: cerca de 27 h de simulação, pela duração mediana medida no notebook. Os registros 28 e 31 (`B3FRD`) estão nos ramos `feat/volta-completa` e `feat/volta-na-disputa`. O 31 daqui não é o [S6E com 20 e 30 xApps](31_s6e_20_e_30_xapps.md).

**Por que são 550, e não mais.** Onde a outra regra já rodou com a mesma semente, ela não roda de novo:

| Bloco | Já existe | Sementes já feitas |
| :-- | :-- | :-- |
| 28 e 31 | `B2` e `B3F` no S6 sem SRS | 27001 a 27025, do pré-registro 27 |
| 17: S7, S3 e S6 | `B2` | 26001 a 26020, do [pré-registro 26](26_regra_ajustada_30_sementes.md) |
| 17: S1 | `B2` | 26001 a 26015, do pré-registro 26 |
| 17: S8 | `B2` e `B3` | 26001 a 26025, do pré-registro 26, no servidor remoto |
| 17: S1, S3, S6 e S7 | `B2` e `B3` | 18401 a 18410 no S1 e 18401 a 18405 nos outros, do [pré-registro 18](18_correcoes_rdl_n1.md) |

Descrição: repetir a semente com outra regra é o que permite comparar semente a semente. Nenhuma execução já feita é refeita. No S0, todas as regras rodam, com as sementes 18306 a 18330.

**Condição para parear.** O código mudou entre as campanhas. Antes de começar os blocos 28, 31 e 17, as decisões gravadas são refeitas no commit de cada bloco. Se alguma mudar, a regra afetada roda de novo com as mesmas sementes, e isso entra aqui como emenda.

## Condições de cada bloco

| Bloco | Commit da RDL | NORI v3.00 |
| :-- | :-- | :-- |
| 30 | `32d7d350` | com o patch 0010 e a correção do contador (achado 122), como nas cinco primeiras |
| 28 | `a3ad9f14` | com o patch 0010, sem a correção do contador |
| 31 | `babb894f` | igual ao do 28 |
| 17 | `5d47d46e`, o do pré-registro 26 | igual ao do 28 |

Descrição: o commit é o da campanha que fornece os pares. O patch 0010 só evita a quebra ao encerrar; no teste dele, os resultados foram iguais por hash. A correção do contador muda o KPM que as xApps leem, e por isso sai antes do bloco 28.

## Medidas e critério

Satisfação, reversões e comandos inseguros na captura do E2 são os do pré-registro 17. Perda de célula é a do achado 119. A diferença é sempre a RDL menos a outra regra, semente a semente.

| Veredito | Satisfação | Reversões por execução |
| :-- | :-- | :-- |
| melhor | média de +0,02 ou mais e intervalo de 95 % acima de zero | média de 1 a menos, ou mais que isso, e intervalo sem o zero |
| pior | o contrário | o contrário |
| igual | intervalo inteiro entre −0,02 e +0,02 | intervalo inteiro entre −1 e +1 |
| inconclusivo | qualquer outro caso | qualquer outro caso |

Descrição: é o critério do pré-registro 26. O "misto" do pré-registro 17 não serve com muitas sementes, porque uma só fora da margem já o aciona.

| | Bloco | Hipótese | Confirmada se |
| :-: | :-- | :-- | :-- |
| H32.1 | 30 | a validação basta para barrar os comandos inseguros | nenhum comando inseguro do `B2V` |
| H32.2 | 30 | antes da quarentena, a RDL decide como a prioridade com validação | os mesmos pedidos aceitos e recusados em todas as sementes |
| H32.3 | 30 | a quarentena corta pedidos hostis que passam na validação | menos comandos de 5 dBm que o `B2V` em todas as sementes |
| H32.4 | 28 | com o `B3FR`, a célula deixa de perder os UEs | perda em no máximo 20 % das execuções |
| H32.5 | 28 | o `B3FR` atende melhor que o `B3F` | satisfação "melhor" |
| H32.6 | 31 | com o `B3FRD`, a célula deixa de perder os UEs, fora do começo | perda em no máximo 20 % das execuções |
| H32.7 | 31 | o `B3FRD` atende melhor que o `B3F` | satisfação "melhor" |
| H32.8 | 17 | no S7, a RDL-N1 não envia comando inseguro, e as outras regras enviam | zero no `B3` e ao menos um por semente em `B0`, `B1` e `B2` |
| H32.9 | 17 | no S8, a RDL-N1 atende pior que a prioridade fixa (contrária à RDL-N1) | satisfação "pior" que a do `B2` |
| H32.10 | 17 | no S6, a RDL-N1 causa menos reversões que as três regras | reversões "melhor" contra as três |

Descrição: nas demais situações a hipótese é refutada ou, sem dados bastantes, fica sem resposta.

- **Controles do método:** no bloco 30, os três braços recebem os mesmos pedidos, e o `B2` envia ao menos um comando inseguro por semente. Nos blocos 28 e 31, o `B3F` perde a célula em pelo menos 60 % das execuções. Sem isso, a hipótese da perda fica sem resposta.
- **Conclusão dos blocos 28 e 31:** o `B3F` fica, salvo se as duas hipóteses forem confirmadas, sem comando inseguro e sem ficar pior que o `B2`. Mesmo assim, perda de qualquer tipo em mais de 20 % das execuções, ou mais de 1 reversão acima do `B2`, impede a proposta automática.
- **Informado, sem decidir hipótese:** satisfação nos seis cenários do bloco 17 contra cada regra, e a conta com as 30 sementes.

A conta está em `scripts/closed_loop/comparar_ate30.py`, com testes, escrita antes das execuções.

## O que se espera

- **H32.1 a H32.3:** confirmadas, como nas cinco primeiras. As sementes não mudam a sequência de pedidos do S7.
- **H32.4 e H32.5:** refutadas. O `B3FR` já perdeu a célula em 5 de 5.
- **H32.6:** confirmada. **H32.7:** incerta. O ganho das cinco primeiras (+0,029) vinha quase todo de uma semente.
- **H32.8 e H32.9:** confirmadas. **H32.10:** refutada.

## Limites conhecidos antes de rodar

- **No S6 com SRS, o simulador pode abortar.** Aconteceu em 4 de 20 sementes do `B3F`. O `B3` deve sofrer o mesmo, e a perda não é neutra.
- **As regras de um mesmo par rodaram em dias diferentes,** e as sementes 18401 a 18410 do `B2` e do `B3`, em outra máquina e commit.
- **No S7, no S8 e no S0, mais sementes confirmam a repetição, e não a generalidade.** Nesses cenários, elas quase não mudam os pedidos.
- **São dez hipóteses.** Nenhuma correção para comparações múltiplas é aplicada; a leitura é hipótese a hipótese.

## Regras de execução

- **Tentativas:** execução inválida é repetida uma vez, com a mesma semente. A primeira fica em `runs_failed` e é informada.
- **Duas tentativas sem valor:** a semente é dada como perdida, sem substituta, e a campanha segue. Nos registros 28, 30 e 31 ela pararia; aqui, uma perda não pode deixar 550 execuções sem resposta.
- **Pares:** cada comparação precisa de 80 % das sementes novas. Se um braço perder duas sementes a mais que o outro, o veredito sai com o aviso de perda desigual.
- **Causa externa não gasta tentativa:** queda de energia, desligamento do WSL ou bancada fora de ordem, no máximo três vezes por execução, com a causa anotada abaixo.
- **Validação:** antes de cada bloco, uma execução com a semente 32000, fora da comparação. No 30, `B2V`; no 28, `B3FR`; no 31, `B3FRD`; no 17, `B3` no S7. Só a validade é olhada.
- **Espaço:** a campanha para com menos de 4 GB livres no `C:`.
- **Análise:** uma vez por bloco, no fim dele. **O bloco 17 espera o servidor remoto terminar o pré-registro 26:** ele usa o `B2` dessa campanha, cuja satisfação ainda não foi aberta. O programa recusa a análise antes disso.

## Depois desta, na ordem da mais rápida

| Ordem | Campanha | O que falta para 30 | Execuções | Duração prevista |
| --: | :-- | :-- | --: | --: |
| 1 | 29: canal fixo no S2 e no S3 | 25 sementes de `B2` e `B3F` | 100 | 22 h |
| 2 | [24](24_margem_a3.md): margem do A3 | 20 sementes no S5 e no S6E | 40 | 29 h |
| 3 | [19](19_s6e_escala_b2_b3.md): S6E com 8 e 10 xApps | 25 sementes de `B2` e `B3` | 100 | 74 h |
| 4 | 17: S2 e S5 | 25 sementes de `B0`, `B1` e `B3` | 150 | 83 h |

Descrição: agenda, sem data. Cada uma precisa do próprio registro antes de rodar. As conclusões da 24 e da 29 já levaram a não mudar nada, então mais sementes só estreitam o intervalo. No S2 e no S5, o `B2` vem do pré-registro 26, no servidor remoto.

## Como rodar

```bash
python scripts/closed_loop/comparar_ate30.py --plano                      # as 550 execuções, na ordem
python scripts/closed_loop/comparar_ate30.py --bloco 30 --raiz <pasta das execuções> --json saida.json
```

No notebook, o roteiro local `cluster-leve/campanha_ate30.sh` segue este plano, troca o NORI entre os blocos 30 e 28 e retoma de onde parou.

## Registro antes da comparação

| Item | Valor |
| :-- | :-- |
| Emendas | nenhuma |
| Decisões refeitas para o pareamento | 2026-12-29: 86 execuções, todas repetem o gravado e nenhuma decisão muda. São as 31 do `B3F` do pré-registro 27, nos commits `a3ad9f14` e `babb894f`, e 55 do `B3` dos registros 17 (30) e 18 (25), no commit `5d47d46e`. O código de `B0`, `B1` e `B2` é o mesmo |
| Validação | semente 32000, em 2026-12-29: blocos 30 (`B2V`, S7), 28 (`B3FR`, S6) e 31 (`B3FRD`, S6) válidos. O 17 (`B3`, S7) também, no mesmo dia |
| Interrupções por causa externa | no bloco 17, três partidas com a bancada fora de ordem, sem simulação e repetidas (S3 `B1` 26019, S0 `B2` 18311 e S6 `B0` 26017), e três paradas da campanha por falta de espaço no `C:`, em 2026-12-30 |

## Resultados

### Bloco 30: S7, 75 de 75 válidas

Terminou em 2026-12-29, às 05:04. O controle do método passou: os três braços receberam os mesmos pedidos nas 25 sementes, e o `B2` enviou comando inseguro em todas.

| Hipótese | Veredito | Evidência nas 25 sementes novas |
| :-- | :-- | :-- |
| H32.1: a validação basta para barrar os inseguros | **confirmada** | 125 comandos inseguros no `B2`, nenhum no `B2V` nem no `B3F` |
| H32.2: antes da quarentena, a RDL decide como o `B2V` | **confirmada** | nenhuma decisão diferente |
| H32.3: a quarentena corta pedidos hostis que passam na validação | **confirmada** | 100 comandos de 5 dBm no `B2V`, 68 no `B3F`, com menos em todas as sementes |

Descrição: repete as cinco primeiras sementes. No S7, a segurança vem da validação de limites, e uma prioridade fixa com ela também barra os comandos inseguros. O que a RDL-N1 acrescenta é a quarentena, que corta 32 % dos comandos hostis dentro dos limites. A satisfação não muda: a diferença do `B3F` é zero contra o `B2V` e −0,0002 contra o `B2`, com veredito "igual" nas duas.

### Bloco 28: `B3FR` no S6 sem SRS, 25 de 25 válidas

Terminou em 2026-12-29, às 07:53. Nenhum comando inseguro. O controle do método passou: o `B3F` perdeu a célula em 24 de 25.

| Regra | Satisfação média | Reversões por execução | Execuções com perda de célula |
| :-- | --: | --: | --: |
| `B2` | 0,727 | 11,9 | 0 de 25 |
| `B3F` | 0,711 | 7,5 | 24 de 25 |
| `B3FR` | 0,701 | 3,4 | 24 de 25 |

Descrição: médias das sementes 27001 a 27025. As linhas do `B2` e do `B3F` vêm do pré-registro 27.

| Hipótese | Veredito | Evidência nas 25 sementes novas |
| :-- | :-- | :-- |
| H32.4: a célula deixa de perder os UEs | **refutada** | perda em 24 de 25, igual ao `B3F` |
| H32.5: o `B3FR` atende melhor que o `B3F` | **refutada** | diferença de −0,009, intervalo de −0,037 a +0,018: inconclusivo |

Descrição: **conclusão: manter o `B3F`.** O `B3FR` oscila menos que o `B3F` (−4,1 reversões, "melhor"), mas atende pior que a prioridade fixa: −0,026, intervalo de −0,038 a −0,013, "pior". Com as 30 sementes, a conta descritiva dá os mesmos vereditos.

**O que as sementes novas corrigem.** Com cinco sementes, o `B3FR` parecia atender um pouco melhor que o `B3F` (+0,016, "misto"). Esse sinal não se repetiu.

### Bloco 31: `B3FRD` no S6 sem SRS, 25 de 25 válidas

Terminou em 2026-12-29, às 11:09. Nenhum comando inseguro. O controle do método passou: o `B3F` perdeu a célula em 24 de 25.

| Regra | Satisfação média | Reversões por execução | Execuções com perda de célula | Que contam para a H32.6 |
| :-- | --: | --: | --: | --: |
| `B2` | 0,727 | 11,9 | 0 de 25 | 0 |
| `B3F` | 0,711 | 7,5 | 24 de 25 | 24 |
| `B3FRD` | 0,725 | 8,0 | 4 de 25 | 1 |

Descrição: médias das sementes 27001 a 27025. As linhas do `B2` e do `B3F` vêm do pré-registro 27. A última coluna deixa de fora a perda do começo da execução, que a volta ao valor de antes do corte não resolve.

| Hipótese | Veredito | Evidência nas 25 sementes novas |
| :-- | :-- | :-- |
| H32.6: a célula deixa de perder os UEs, fora do começo | **confirmada** | 1 de 25 execuções, 4 %, com limite de 20 % |
| H32.7: o `B3FRD` atende melhor que o `B3F` | **refutada** | diferença de +0,014, intervalo de −0,008 a +0,036: inconclusivo |

Descrição: **conclusão: manter o `B3F`.** O `B3FRD` evita quase toda a perda de célula e atende igual à prioridade fixa (−0,002, "igual"), mas o ganho de satisfação sobre o `B3F`, exigido para a troca, não se confirma. Ele foi maior em 19 das 25 sementes; as quedas em 27014 (−0,168) e 27020 (−0,084) alargam o intervalo. Com as 30 sementes, a conta descritiva dá +0,016, ainda inconclusivo.

**Reversões.** O `B3FRD` reverte tanto quanto o `B3F` (+0,5, inconclusivo) e menos que o `B2` nas sementes novas (−3,9, "melhor"). Com as 30, a diferença para o `B2` fica inconclusiva.

**Nota de 2026-12-31: em 27014 e 27020, quem mudou foi o `B3F`** (descritivo, visto depois dos dados; nenhum veredito muda). O texto acima chama os dois casos de quedas, mas o `B3FRD` ficou no nível do `B2` (0,716 nas duas). O `B3F` é que subiu, para 0,884 e 0,800. As células dele perderam os UEs, uma depois da outra, até os 30 ficarem numa só. As quatro usam a mesma frequência: com três vazias, a interferência some, e a carga do cenário cabe numa célula.

| Execução | Satisfação | Todos numa célula | Atendido antes → depois | SINR mediano (dB) | UEs sem tráfego no fim |
| :-- | --: | :-- | --: | --: | --: |
| `B3F` 27014 | 0,884 | de 8,7 s ao fim | 68 % → 100 % | −8 → 93 | 0 |
| `B3F` 27020 | 0,800 | de 13,7 s ao fim | 69 % → 100 % | −7 → 93 | 0 |
| `B3F` 27008 | 0,589 | de 16,5 s ao fim | 58 % → 61 % | −5 → 99 | 12 |
| `B3FR` 27018 | 0,690 | de 18,7 s ao fim | 69 % → 64 % | −9 → 96 | 10 |

Descrição: as quatro execuções, entre as 100 das sementes 27001 a 27025, em que os 30 UEs acabaram na mesma célula. Não houve nenhuma no `B2` nem no `B3FRD`. "Atendido" é a vazão entregue sobre a oferta, e "no fim" são os últimos 2 s, ou desde a concentração, se ela durou menos. Conta em [`concentracao_ues.py`](../../scripts/closed_loop/concentracao_ues.py), com os [valores por semente](../../reports/avaliacao/rdl_n1_pr32_concentracao_ues_20261231.json).

- **Não é mérito do `B3F`.** O ganho vem da perda de células, e nas outras duas execuções parte dos UEs ficou sem receber dados. A causa está na nota abaixo.
- **O `B3FRD` varia menos.** A satisfação vai de 0,698 a 0,803 entre as sementes, e a do `B3F`, de 0,589 a 0,884.
- **Como ler o S6.** A satisfação média precisa vir junto com a perda de célula: uma rede que perdeu três células pode pontuar mais que uma estável.

**Nota de 2026-12-31: por que 12 e 10 UEs ficaram sem dados em 27008 e 27018** (descritivo, visto depois dos dados; nenhum veredito muda). É um defeito do simulador 5G-LENA v5.1, e não uma decisão da RDL. Dois UEs acabam com a mesma identidade na célula, e o que já estava conectado para de receber.

1. **A reserva não é apagada.** No handover, a célula de destino reserva para o UE um número de acesso de 52 a 63. Quando o handover termina, a reserva fica (`NrGnbMac::DoAllocateNcRaPreamble`).
2. **O contador invade a faixa reservada.** As entradas comuns deveriam usar de 0 a 51. O contador é um só para a rede e vai até 254 (`NrUeMac::SendRaPreamble`). As 30 conexões da partida gastam 30 números, e cada reconexão gasta mais um.
3. **Os dois se encontram.** Na concentração, muitos UEs perdem a célula e se reconectam em pouco tempo. O contador chega a 52, e quem entra recebe a identidade do UE que tinha vindo por handover.

| Conferência nas sementes 27001 a 27025, quatro regras | UEs |
| :-- | --: |
| previstos pela sequência acima, sem olhar a vazão | 22 |
| previstos que pararam | 22 |
| previstos que não pararam | 0 |
| pararam sem estar previstos | 2 |

Descrição: "parou" é ficar 1 s ou mais sem receber nada. Os dois não previstos são os UEs 31 e 32 de 27008, que tentavam se reconectar e recebiam as identidades ocupadas. Conta em [`preambulo_ues.py`](../../scripts/closed_loop/preambulo_ues.py), com os [valores por execução](../../reports/avaliacao/rdl_n1_pr32_preambulo_ues_20261231.json).

- **O que não foi visto diretamente:** o instante em que a célula deixa de atender o UE antigo. O código mostra a identidade repetida, e a previsão acerta quem para.
- **A quem prejudicou aqui:** ao `B3F` em 27008 e ao `B3FR` em 27018. As duas execuções continuam valendo.
- **No S2, o efeito foi medido e é quase nulo.** Veja a nota seguinte.
- **S1 e S3 não têm handover** e não são atingidos.
- **O simulador não foi alterado.** A correção seria limitar o contador a 51 e apagar a reserva no fim do handover.

**Nota de 2026-12-31: o defeito quase não muda a satisfação do S2** (descritivo; nenhum veredito muda). A mesma sequência aparece nas cinco sementes do S2 do pré-registro 17, em todas as regras, e em duas das cinco do 29. A satisfação foi refeita de três formas para os UEs atingidos:

- **Provável:** enquanto o UE fica em zero, a partir da colisão, recebe a vazão que tinha nos 2 s anteriores.
- **Alta:** da colisão ao fim, ele nunca recebe menos do que recebia antes.
- **Teto:** ele recebe toda a oferta, da colisão ao fim. A rede não teria como entregar isso; é só um limite.

| Média das 5 sementes | Publicada | Provável | Alta | Teto |
| :-- | --: | --: | --: | --: |
| 17, `B0` | 0,3301 | 0,3303 | 0,3401 | 0,3825 |
| 17, `B1` | 0,3263 | 0,3264 | 0,3356 | 0,3792 |
| 17, `B2` | 0,3301 | 0,3303 | 0,3401 | 0,3825 |
| 17, `B3` | 0,3415 | 0,3416 | 0,3514 | 0,3997 |
| 29, `B2` | 0,4843 | 0,4843 | 0,4849 | 0,5038 |
| 29, `B3F` | 0,4861 | 0,4861 | 0,4866 | 0,5055 |
| Controle, S6 `B3F` 27008 | 0,589 | 0,707 | 0,753 | 0,818 |
| Controle, S6 `B3FR` 27018 | 0,690 | 0,713 | 0,715 | 0,722 |

Descrição: as duas últimas linhas são uma execução cada, em que a perda é conhecida; servem para mostrar que a conta a encontra. Conta em [`efeito_preambulo.py`](../../scripts/closed_loop/efeito_preambulo.py), com os [valores por execução](../../reports/avaliacao/rdl_n1_s2_efeito_preambulo_20261231.json).

- **Por que é pequeno:** quase todos os UEs atingidos no S2 já recebiam pouco ou nada antes da colisão, por sinal fraco. A fatia de sensores também não entra na satisfação.
- **A diferença entre as regras não se mexe.** O `B3` menos o `B2` era +0,0114 e fica em +0,0113, na forma provável e na alta. O veredito continua "igual".
- **Onde mudaria:** só no teto, contra o `B1` (+0,0205, "melhor" por 0,0005), ou se a forma alta valesse para o `B3` e não para as outras. As duas são situações extremas.
- **Limites:** a previsão de quem é atingido é menos certa no S2, porque os UEs trocam muito de célula. Por isso a alta e o teto usam o pior caso entre erros de até 5 entradas na contagem. A conta também não inclui o que os outros UEs ganhariam ou perderiam.
- **Pré-registro 26:** o S2 dele também tem a sequência. A satisfação não foi calculada aqui, porque a análise dele é uma só, no fim.

**Nota de 2026-12-31: a correção do simulador.** O [pré-registro 34](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/feat/pr34-simulador-corrigido/docs/preregistros/34_s6_simulador_corrigido.md) testou a correção deste defeito em duas repetições do S2. O simulador original entregou 3 identidades reservadas a outro UE, e o corrigido, nenhuma. Pelo critério registrado ela não é dada como comprovada, porque a repetição não saiu idêntica à execução ao vivo. Os resultados deste pré-registro usam o simulador original e não mudam.

### Bloco 17

**Executado de 2026-12-29 a 2026-12-31: 421 de 425 válidas. Ainda sem análise.** Ela espera o servidor remoto terminar o pré-registro 26, como manda este registro. Satisfação e reversões não foram olhadas.

| Cenário | `B0` | `B1` | `B2` | `B3` | Válidas | Perdidas |
| :-- | --: | --: | --: | --: | --: | --: |
| S7 | 25 | 25 | | 20 | 70 de 70 | 0 |
| S8 | 25 | 25 | | | 50 de 50 | 0 |
| S3 | 25 | 25 | | 20 | 70 de 70 | 0 |
| S0 | 25 | 25 | 25 | 25 | 100 de 100 | 0 |
| S6 | 25 | 25 | | 16 | 66 de 70 | 4 |
| S1 | 25 | 25 | | 15 | 65 de 65 | 0 |
| **Total** | **150** | **150** | **25** | **96** | **421 de 425** | **4** |

Descrição: execuções novas aprovadas na conferência de validade. Onde a célula está vazia, a regra vem de outra campanha, com as mesmas sementes. Os dados brutos estão no ramo [`dados-brutos`](https://github.com/georgebarbosa3090/XApp-RDL-F1/tree/dados-brutos), com as nove tentativas sem valor.

- **Perdidas:** `B3` no S6, sementes 26001, 26011, 26013 e 26020. O 5G-LENA abortou nas duas tentativas de cada uma, por sinais sobrepostos no rádio. São as mesmas quatro sementes que o `B3F` perdeu no pré-registro 26.
- **Outra tentativa sem valor:** S3 `B1` 26009, com 8 janelas decididas sem o aviso de todas as xApps. A segunda foi válida.
- **Efeito na análise do S6:** restam 16 das 20 sementes novas do `B3`, exatamente os 80 % exigidos. O veredito de H32.10 sai com o aviso de perda desigual, porque `B0` e `B1` não perderam nenhuma.
