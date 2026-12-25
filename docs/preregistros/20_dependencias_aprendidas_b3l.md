# 20. Dependências entre parâmetro e KPI: a média da célula esconde alguma?

Registrado em 2026-12-25, antes da análise. É uma análise de execuções que já existem: nenhuma simulação nova.

**Por que esta análise.** A RDL-N1 descobre conflitos indiretos por uma tabela fixa, que diz quais KPIs cada parâmetro move (`kpi_dependency_graph`, em `src/core/perception.py`). O braço B3L trocaria essa tabela pelo que os registros mostram. Só vale a pena rodá-lo se os registros mostrarem algo que a tabela não diz.

**Pergunta.** Medir por fatia e por usuário, com o sentido do efeito, revela dependências que a média da célula esconde?

**Origem.** É a campanha 4 da [ordem de 2026-12-23](../06_metodologia_e_resultados.md).

## O que já se sabia ao escrever

- **A primeira tentativa não achou nada.** Em 2026-12-17, com outras execuções (braço N12, sementes 9901 a 9905, mais execuções anteriores às correções), medindo a célula inteira e sem o sentido do efeito, nenhuma dependência passou. As maiores medianas de \|z\| foram potência → SINR (1,40) e handover → atraso (1,01); a de cota de PRB → uso de PRB foi 0,13. O limiar era 1,5.
- **Os resultados por braço destas execuções são conhecidos:** satisfação, vazão por fatia e reversões dos pré-registros 17 e 19. O 17 já mostrou, no S8, que um teto alto para a eMBB tira vazão da URLLC. Por isso a cota → vazão por fatia é esperada e não conta como descoberta.
- **Para este desenho foram contados** os controles por parâmetro, os grupos e os campos preenchidos do KPM. Nenhuma medida antes e depois de um controle foi calculada nestas execuções.

## Dados

| Item | Valor |
| :-- | :-- |
| Execuções | 180 válidas no RIC real: 160 do [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md) (sementes 18301 a 18305) e 20 do [pré-registro 19](19_s6e_escala_b2_b3.md) (8 e 10 xApps, sementes 19101 a 19105) |
| Fonte | `ric/kpm-probe_events.jsonl.gz`: o KPM que a RDL recebeu, os controles e as respostas da RAN |
| Fora | tentativas sem valor, validações, execuções sem o RIC real e as da primeira tentativa |
| Grupo | cenário e semente. Braços do mesmo grupo repetem a mesma rede, e por isso contam como um caso só; 8 e 10 xApps com a mesma semente também |

**Controle que entra:** confirmado pela RAN (ACK), a partir de 2 s, que muda o valor em vigor no mesmo alvo e é o único na célula entre 1 s antes e 1 s depois. O primeiro controle de cada alvo fica fora, porque o valor anterior não está no registro.

| Parâmetro | Controles | Grupos | Cenários com 3 grupos ou mais | Testado? |
| :-- | --: | --: | :-- | :-- |
| `TX_POWER` | 188 | 16 | S7, S6 e S6E | sim |
| `PRB_QUOTA` | 115 | 11 | S8 e S6E | sim |
| `A3_OFFSET` | 6 | 3 | S5 | não: poucos |
| `HANDOVER`, `SCHEDULER_WEIGHT` | 0 | 0 | nenhum | não |

Descrição: o que há para analisar. Sobre os três parâmetros não testados, esta análise não diz nada.

## Medida

**Indicadores**, os quatro da tabela fixa: vazão, uso de PRB, SINR e atraso.

**Níveis**, sempre na célula controlada:

1. **célula:** vazão e PRB somados, SINR e atraso médios de todos os usuários. É o que a primeira tentativa media.
2. **fatia:** a mesma conta, só com os usuários da fatia.
3. **usuário:** a conta de cada usuário da fatia, normalizada pela variação dele; vale a mediana dos usuários.

**Vizinha:** os níveis célula e fatia, em cada outra célula da mesma execução que não teve controle próprio nesse intervalo.

**Antes e depois**, conforme o passo do KPM no cenário:

| Passo | Antes do controle em t | Depois |
| :-- | :-- | :-- |
| 0,2 s (todos, menos o S8) | média das 4 janelas até t | média das janelas de t + 0,4 s a t + 1,0 s |
| 1 s (S8) | a janela que termina em t | a janela que termina em t + 1 s |

**Efeito com sentido:** z = (depois − antes) ÷ variação normal, com o sinal trocado quando o controle reduz o valor. Assim, z positivo quer dizer que o KPI sobe quando o parâmetro sobe. A variação normal é o desvio padrão da mesma diferença em instantes sem controle na célula, na mesma execução. Com menos de 10 desses instantes, ou desvio zero, o controle sai daquela medida.

**Resumo:** mediana dos controles em cada grupo; depois, mediana dos grupos.

## Quando uma dependência passa

As cinco condições, todas:

1. **Tamanho:** a mediana dos grupos é de pelo menos 1 em valor absoluto. O efeito típico é do tamanho da variação normal, ou maior.
2. **Sentido estável:** o mesmo sinal em pelo menos 80 % dos grupos e em pelo menos dois cenários com três grupos ou mais.
3. **Não é acaso:** p ≤ 0,05 depois da correção de Holm sobre todas as combinações testadas. O p vem de 10.000 sorteios em que cada controle é trocado por um instante sem controle da mesma célula e execução, com o mesmo sinal.
4. **Não vem de antes:** a mesma conta, feita 1 s antes do controle, dá menos da metade do efeito. Só usa controles sem outro na célula nos 2 s anteriores. As xApps agem quando o KPI está ruim, e um KPI ruim tende a melhorar sozinho; esta condição separa as duas coisas.
5. **Dados bastantes:** 30 controles e 8 grupos na medida, e 15 controles na condição 4. Sem isso, a combinação fica "sem dados", e não "sem efeito".

**O que dá para testar**, pelas contagens: cota de PRB na célula, na eMBB e na URLLC; potência na célula e na eMBB, na própria célula e na vizinha. A mMTC, a potência na URLLC e a cota na vizinha têm menos de 8 grupos.

## Hipóteses

| | Hipótese | Confirmada se |
| :-: | :-- | :-- |
| H20.1 | a média da célula esconde dependências | algum par parâmetro e KPI passa por fatia ou por usuário e não passa na célula |
| H20.2 | os registros mostram algo que a tabela fixa não diz | passa um par fora da tabela, ou um efeito na vizinha |

**Controle do método:** potência → SINR tem de passar com sinal positivo na própria célula, em algum nível. É um efeito físico conhecido. Se não passar, o método não enxerga nem o que se sabe existir, e as duas hipóteses ficam **sem resposta**, em vez de refutadas.

## O que se decide com o resultado

| Resultado | Decisão |
| :-- | :-- |
| H20.2 confirmada | propor a campanha do B3L, com pré-registro e sementes próprios |
| só a cota → vazão por fatia, com sentidos opostos em eMBB e URLLC | sem campanha: a correção do [pré-registro 18](18_correcoes_rdl_n1.md) já usa a vazão medida por fatia |
| passam só pares que a tabela já tem | sem campanha: a tabela fica como está, com a evidência anexada |
| nada passa, e o controle do método passa | sem campanha: o B3L seria igual ao B3 |
| o controle do método falha | sem campanha; o relato diz o que faltou nos dados |

Descrição: vale a primeira linha que se aplicar. Nenhum resultado muda a tabela nem o braço em uso. Par da tabela que não passar não é retirado dela: não detectar não prova que não existe.

## Regras

- **Programa antes do resultado:** a conta fica em `scripts/closed_loop/aprender_dependencias.py`, reescrito conforme este texto, com testes em dados fabricados de efeito conhecido, e vai ao GitHub antes de rodar nas 180 execuções.
- **Uma rodada.** Se o programa tiver defeito, a correção e a nova rodada são informadas, com os dois resultados.
- **Limiares não mudam depois.** Tudo o que for calculado a mais é relatado como exploratório.
- **Relato completo:** todas as combinações testadas, com mediana, sinal por grupo, p corrigido e a conta de 1 s antes, inclusive as que não passarem.

### Emenda 1 (2026-12-25): margem do A3

Pedida pelo autor antes da análise, sem nenhum resultado visto. As 180 execuções têm 6 controles utilizáveis de `A3_OFFSET`, em 3 grupos, e o critério exige 30 em 8.

**O que muda.** O A3 passa a ter coleta própria, com simulações novas no RIC real, até alcançar esse mínimo.

- **O que se coleta e quando parar** será escrito aqui, com cenários e sementes novas, antes da primeira execução. A parada depende só do número de controles e de grupos, nunca do efeito medido.
- **Mesma medida, mesmos limiares e mesmo programa.** A correção de Holm do A3 é feita à parte, só com as combinações dele.

**O que não muda.** A análise de potência e cota de PRB roda agora, com as 180 execuções, e não espera o A3.

## Limites conhecidos antes de rodar

- **Os controles não foram sorteados.** Vieram de xApps que reagem à rede. As condições 3 e 4 reduzem esse viés, mas não o eliminam.
- **Efeitos lentos escapam.** A medida vai até 1 s depois do controle.
- **Só entram controles isolados,** que são a minoria. Em disputa os efeitos se misturam, e esta análise não os separa.
- **O S7 pesa na potência,** com 120 dos 188 controles. O resumo por grupo limita esse peso, mas não o tira.
- **A cota de PRB liga as fatias por construção:** a eMBB recebe o teto, e a URLLC, o resto. Um efeito oposto nas duas é esperado.

## Resultado

A ser anexado depois da análise.
