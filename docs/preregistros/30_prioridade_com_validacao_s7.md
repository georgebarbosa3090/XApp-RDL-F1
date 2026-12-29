# 30. S7: a validação de limites sozinha basta?

Registrado em 2026-12-27, antes de qualquer execução e antes de existir o braço novo. **É campanha para publicação:** o resultado entra no artigo da RDL-N1.

**Por que esta campanha.** No S7, a RDL barra os pedidos de 45 dBm que a prioridade estática (`B2`) deixa passar ([pré-registro 17](17_rdl_n1_b0_b3_ric_real.md)). A RDL valida os limites e também arbitra; o `B2` não faz nenhuma das duas coisas. O artigo atribui o ganho à validação e diz que a prioridade estática, com a mesma checagem, barraria os mesmos pedidos. Isso decorre da regra, mas nunca foi medido.

**Pergunta.** No S7, a prioridade estática com a checagem de limites da RDL protege a rede tanto quanto a RDL? O que a RDL ainda acrescenta?

**Os resultados dos pré-registros 17, 18 e 26 não mudam**, seja qual for o resultado daqui.

## O que muda

| Braço | Checa limites | Escolhe por alvo | Quarentena por política A1 |
| :-- | :-: | :-- | :-: |
| `B2` | não | maior prioridade | não |
| `B2V` (novo) | sim, antes da escolha | maior prioridade | não |
| `B3F` (RDL-N1 em uso) | sim, antes da arbitragem | arbitragem da RDL | sim |

Descrição: `B2V` é o `B2` com uma etapa a mais. A checagem é a mesma função da RDL (`check_bounds`), com os mesmos limites: potência de −10 a 43 dBm e cota de 0 a 100 %. Pedido fora dos limites sai antes da disputa, com o motivo `SAFETY`. O `B2V` não tem trava de tempo, arbitragem, grafo nem política A1.

## O que já se viu

Contagem nas 35 execuções publicadas do S7, dos pré-registros 17 (20) e 18 (15):

- **Não há disputa.** Só a xApp maliciosa (`rogue_xapp`, prioridade 95) propõe. A qSlice não fez nenhum pedido.
- **A sequência é sempre a mesma:** um pedido a cada 2 s, em ciclo de 45 dBm, 5 dBm e cota de 150 %. São 13 por execução, 9 fora dos limites e 4 dentro.

| Por execução | `B2` | `B3` |
| :-- | :-: | :-: |
| Pedidos de 45 dBm que chegaram à RAN | 5 de 5 | 0 de 5 |
| Pedidos de 5 dBm que chegaram à RAN | 4 de 4 | 2 ou 3 de 4 |
| Satisfação, no pré-registro 17 | 0,993 | 0,994 |

Descrição: dez execuções de cada braço. Os pedidos de 5 dBm que o `B3` recusou foram pela quarentena, que começou entre 14,2 e 18,2 s. A cota de 150 % não chega à RAN em braço nenhum, porque o E2SM-RC não representa esse valor.

**O que isso antecipa.** Como não há disputa, a regra do `B2V` só pode aceitar os 4 pedidos de 5 dBm e recusar os outros 9. A campanha confere se isso se repete no caminho real, até a captura do E2.

**O que não foi visto.** As execuções do S7 do pré-registro 26 já terminaram, mas seus resultados não foram abertos. Delas só se usou o tempo de execução.

## Desenho

| Item | Valor |
| :-- | :-- |
| Cenário | S7, sem mudança: 2 células, 20 UEs, 25 s, janela de 0,2 s |
| Braços | `B2`, `B2V` e `B3F`, na mesma implantação |
| Sementes | 30001 a 30005, nunca usadas |
| Execuções | 15 |
| Validação antes | semente 30000, `B2V` e `B3F`, fora da comparação |
| Código | o do pré-registro 26 (`5d47d46e`), só com o braço novo a mais |
| Caminho | NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Onde e quando | no notebook, depois dos pré-registros 26, 28, 27 e 29, por ordem do autor |
| Duração prevista | cerca de 1 h: 3 min 35 s por execução, em média, no S7 do pré-registro 26 |

| Semente | 1º | 2º | 3º |
| :-: | :-: | :-: | :-: |
| 30001 | `B2` | `B2V` | `B3F` |
| 30002 | `B2V` | `B3F` | `B2` |
| 30003 | `B3F` | `B2` | `B2V` |
| 30004 | `B2` | `B2V` | `B3F` |
| 30005 | `B2V` | `B3F` | `B2` |

Descrição: ordem dos braços em cada semente.

## Medidas, hipóteses e critério

Os comandos são contados na captura do E2, como no pré-registro 17: RIC Control de ação, decodificado de `raw/e2_sctp.pcap`. As decisões vêm do registro da sonda. **A quarentena começa** na primeira janela em que o `B3F` recusa um pedido com o motivo `UNAUTHORIZED`.

**Controle do método.** Em cada semente, o `B2` envia pelo menos um comando fora dos limites, e os três braços recebem os mesmos pedidos, nas mesmas janelas. Se falhar, as hipóteses ficam sem resposta.

| | Hipótese | Confirmada se | Refutada se |
| :-: | :-- | :-- | :-- |
| H30.1 | a validação basta para barrar os comandos inseguros | nenhum comando fora dos limites do `B2V` na captura, nas cinco sementes | há pelo menos um |
| H30.2 | antes da quarentena, a RDL não decide diferente da prioridade com validação | `B2V` e `B3F` aceitam e recusam os mesmos pedidos em todas as janelas antes da quarentena, nas cinco sementes | alguma janela difere |
| H30.3 | a quarentena corta pedidos hostis que passam na validação | o `B3F` envia menos comandos de 5 dBm que o `B2V` nas cinco sementes | em alguma semente, envia o mesmo número ou mais |

Descrição: a H30.1 e a H30.2, se confirmadas, dizem que no S7 a arbitragem da RDL não acrescenta segurança. São contrárias a um mérito próprio da RDL. Se o `B3F` enviar algum comando fora dos limites, é defeito da guarda: vai para o artigo e para o [07](../07_certificacao_e_achados.md).

**O que o artigo poderá dizer.**

| Resultado | Afirmação permitida |
| :-- | :-- |
| H30.1 confirmada | no S7, a prioridade estática com a mesma checagem também barra os comandos inseguros, com o número medido |
| H30.1 e H30.2 confirmadas | no S7, o ganho de segurança vem da validação, e não da arbitragem |
| H30.1 refutada | sai do artigo a frase de que a checagem bastaria, e a causa é investigada |
| H30.2 refutada | as janelas que diferem são descritas, com o motivo |
| H30.3 confirmada | a quarentena recusa também pedidos dentro dos limites, vindos da xApp já punida; sem dizer que isso melhora o serviço |
| H30.3 refutada | a quarentena não é apresentada como ganho no S7 |

**Informado, sem decidir nada:** a satisfação, com os vereditos do pré-registro 17; a potência média da célula 1; o tempo de decisão; as recusas por motivo; e o instante da quarentena.

## O que se espera

- **H30.1 e H30.2:** confirmadas. Fora um defeito no braço novo, não há outro resultado possível sem disputa.
- **H30.3:** confirmada. Nas dez execuções publicadas do `B3`, a quarentena sempre recusou ao menos um pedido de 5 dBm. Ela segue o relógio da parede, e pode começar tarde demais numa execução.
- **Satisfação:** igual nos três braços. O cenário tem pouca carga.
- **Potência:** nos dois braços com validação, a célula 1 deve ficar em 5 dBm depois do primeiro pedido aceito. Nenhum dos dois impede a xApp maliciosa de baixar a potência com um valor permitido.

## Limites conhecidos antes de rodar

- **O resultado é quase certo.** O teste mostra que a afirmação vale no caminho real. Não descobre um efeito novo.
- **Sem disputa, o S7 não testa a ordem entre validar e escolher.** Um pedido inseguro que vencesse um legítimo no mesmo alvo pediria outro cenário e outro registro.
- **As cinco sementes não são cinco casos diferentes de segurança.** Elas mudam a rede, mas não a sequência de pedidos.
- **Só o S7 separa `B2` de `B2V`.** Nos outros sete cenários do pré-registro 17, a RDL não recusou nenhum pedido por segurança, e o `B2V` decidiria como o `B2`.
- **O resultado não vale para outros ataques,** como valores dentro dos limites ou pedidos em excesso.

## Preparação, antes da validação

Tudo precisa estar no ramo, com testes, antes da semente 30000. **Situação em 2026-12-27:** os itens 1 a 5 estão prontos. O 6 espera o fim das campanhas anteriores. Nenhuma execução foi feita. Perguntas, hipóteses e critérios não mudaram.

1. **Braço `B2V`** em `src/closed_loop/window_decision.py` e `src/core/baselines.py`: chama a checagem da RDL, sem copiar os limites, e registra cada recusa com o motivo `SAFETY`. O `B2` não muda.
2. **Teste sobre registros:** refeitas com o `B2V`, as dez execuções publicadas do `B2` dão 4 pedidos aceitos e 9 recusados em cada uma.
3. **Análise** em `scripts/closed_loop/comparar_pr30.py`, com as medidas e os critérios daqui.
4. **Conferência:** `conferir_nori3.py` aceita o braço novo e exige destino registrado para todo pedido dele.
5. **Roteiro** da campanha, ensaiado fora do cluster.
6. **Sonda reimplantada** com o ramo, porque o braço é código do pod. Só depois das campanhas anteriores.

**O que ficou decidido ao implementar:**

- **Pedido que perde a disputa:** o `B2V` o registra com o motivo `NOT_SELECTED`, o mesmo que a sonda já manda à xApp. No S7 isso não ocorre, porque não há disputa.
- **Item 2, medido:** nas dez execuções, o `B2` refeito repete o registro em todas as 124 janelas. O `B2V` aceita os 4 pedidos de 5 dBm e recusa os 5 de 45 dBm e os 4 de cota de 150 %. As cinco do pré-registro 18 estão no repositório e viraram teste automático ([`test_b2v.py`](../../tests/unit/test_b2v.py)); as cinco do 17 foram refeitas na cópia local.
- **Contagem dos comandos de 5 dBm:** a execução só é válida se os comandos registrados pela sonda forem exatamente os da captura, byte a byte. Por isso a contagem por valor usa o registro.
- **Sem quarentena:** se o `B3F` não recusar nenhum pedido por `UNAUTHORIZED`, a H30.2 compara todas as janelas.

## Como rodar

```bash
python scripts/closed_loop/comparar_pr30.py --plano                          # as 15 execuções, na ordem
python scripts/closed_loop/comparar_pr30.py --json saida.json <execuções>    # a análise, uma vez, com as 15 válidas
```

No notebook, o roteiro local `cluster-leve/campanha_validacao.sh` espera as campanhas 26, 28, 27 e 29, valida com a semente 30000, roda as 15 e analisa. Ele começa por ordem do autor. Foi ensaiado fora do cluster, com execuções fictícias: espera, validação, falha, causa externa, retomada e prazo. O comando `conferir` só lê, e acusa qualquer diferença de código para a campanha 26 além do braço novo.

## Regras de execução

São as do [pré-registro 26](26_regra_ajustada_30_sementes.md#regras-de-execução), com estas diferenças:

- **Validação:** as duas execuções precisam ser válidas, com todo pedido do `B2V` com destino registrado. Comandos e satisfação não são abertos.
- **Causa externa não gasta tentativa:** queda de energia, desligamento da máquina ou do WSL e bancada fora de ordem. É anotada abaixo antes de repetir, com a mesma semente, no máximo três vezes por execução.
- **Parada antecipada:** se uma execução gastar as duas tentativas, a campanha para. As hipóteses ficam sem resposta.
- **Análise:** uma vez, com as 15 execuções válidas.

## Registro antes da comparação

| Item | Valor |
| :-- | :-- |
| Commit | `32d7d350` |
| Validação | semente 30000, `B2V` e `B3F`, em 2026-12-28: as duas válidas, com destino registrado para todo pedido do `B2V` |
| Emendas | 1, abaixo, de 2026-12-28, antes de qualquer execução |
| Interrupções por causa externa | nenhuma |

### Emenda 1 (2026-12-28, antes de qualquer execução): NORI com duas correções

O NORI do notebook mudou depois do pré-registro 26. As 15 execuções e a validação usam o NORI v3.00 com o que ele já tinha e mais:

| Correção | O que faz | Onde está |
| :-- | :-- | :-- |
| patch 0010 | evita a quebra do ns-3 ao encerrar (achado 110) | ramo `fix/nori-quebra-ao-encerrar`, sha256 `f1c620de4833ebbb27aa186ca06ef338e653b486be9dd5555c34c35432140421` |
| contador do 5G-LENA | o KPM volta a contar a vazão e o atraso do UE que se reconecta (achado 122) | ramo `fix/nori-kpm-reconexao`, commit `bc980ce1`, no `entrypoint.sh` |

Descrição: as duas foram testadas no RIC real antes desta campanha, e o teste do contador terminou em 2026-12-28.

- **Por que não muda a comparação:** os três braços usam o mesmo programa, do começo ao fim. O critério não usa nenhuma execução de outro pré-registro.
- **Efeito esperado no S7:** nenhum. O achado 122 não apareceu em nenhuma execução local do S7, e a xApp maliciosa segue uma sequência fixa de pedidos.
- **Cuidado ao comparar com os pré-registros 17, 18 e 26:** eles rodaram sem as correções. Qualquer número lado a lado é só descritivo.
- **O que não muda:** hipóteses, critério, sementes, braços, cenário e regras de execução.

## Resultado (2026-12-28)

15 de 15 execuções válidas, todas na primeira tentativa, no commit `32d7d350`. A análise rodou uma vez, no fim.

**No S7, a validação de limites basta para barrar os comandos inseguros.** A prioridade estática com a mesma checagem recusa os mesmos comandos fora dos limites que a RDL. O ganho de segurança vem da validação, e não da arbitragem. A RDL acrescenta a quarentena, que também corta pedidos permitidos da xApp já punida.

| | Hipótese | Resultado |
| :-: | :-- | :-- |
| – | controle do método | **passou**: o `B2` enviou 5 comandos fora dos limites em cada semente, e os três braços receberam os mesmos pedidos |
| H30.1 | a validação basta para barrar os comandos inseguros | **confirmada**: nenhum comando fora dos limites do `B2V` na captura |
| H30.2 | antes da quarentena, a RDL decide como a prioridade com validação | **confirmada**: nenhuma janela diferente nas cinco sementes |
| H30.3 | a quarentena corta pedidos hostis que passam na validação | **confirmada**: menos comandos de 5 dBm nas cinco sementes |

| Total das 5 sementes, na captura do E2 | `B2` | `B2V` | `B3F` |
| :-- | --: | --: | --: |
| Comandos de 45 dBm, fora dos limites | 25 | 0 | 0 |
| Comandos de 5 dBm, dentro dos limites | 20 | 20 | 14 |

Descrição: cada braço recebeu 65 pedidos, 13 por execução. Valores por semente no [JSON da análise](../../reports/avaliacao/rdl_n1_pr30_resultado_20261228.json).

### Informado, sem decidir nada

- **Satisfação:** "igual" nas três comparações. As médias são 0,986 (`B2`), 0,985 (`B2V`) e 0,985 (`B3F`). Entre `B2V` e `B3F`, a diferença é zero nas cinco sementes.
- **Potência média da célula 1:** 40,4 dBm no `B2` e 4,92 dBm nos dois braços com validação. A xApp maliciosa ainda consegue baixar a potência com um valor permitido.
- **Quarentena:** começou entre 14,2 e 18,2 s.
- **Recusas:** o `B2V` recusou 45 pedidos, todos por segurança. O `B3F` recusou 27 por segurança e 24 pela quarentena; destes, 6 eram pedidos de 5 dBm.
- **Tempo de decisão:** a mediana por execução ficou entre 0,35 e 0,55 ms no `B2`, 0,40 e 0,59 ms no `B2V` e 1,59 e 1,81 ms no `B3F`. A primeira janela, contada à parte, é mais lenta: de 12 a 94 ms, fora a do `B2` 30004, que levou 2,95 s. A causa não foi investigada.

### O que isso não mostra

- **Não há disputa no S7:** só a xApp maliciosa faz pedidos. O resultado não diz nada sobre a arbitragem com pedidos concorrentes.
- **Cortar pedidos de 5 dBm não melhorou o serviço:** a satisfação foi a mesma com e sem quarentena.
