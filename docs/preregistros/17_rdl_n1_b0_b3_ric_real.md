# 17. RDL-N1 no RIC real: o que muda em relação a não coordenar?

Registrado em 2026-12-18, antes da primeira execução. **É campanha para publicação:** dá os resultados do artigo da RDL-N1 (trilha principal do SBRC 2027). A campanha só começa depois de publicar o commit com os quatro itens de [Preparação](#preparação-antes-da-validação).

**Por que esta campanha.** Na bancada atual, com o RIC real e o NORI v3.00, só rodaram a RDL-N1 (`B3`) e os braços com a RDL-N2. Os braços sem coordenação (`B0`, `B1` e `B2`) nunca rodaram nela. A comparação com E2 real que existe é a do S8 na bancada anterior (pré-registro 07 (fora do repositório)). Sem ela nos outros cenários, não dá para dizer o que a RDL-N1 muda.

**Pergunta.** Com as mesmas xApps, a mesma rede e as mesmas sementes, o que a RDL-N1 muda na segurança, na estabilidade dos controles e no serviço, frente a aplicar tudo (`B0`), atender quem chega primeiro (`B1`) ou usar prioridade fixa (`B2`)?

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Cluster | só o local (k3s no notebook), uma fila, do começo ao fim |
| xApps | as de cada cenário (tabela abaixo), com os parâmetros de fábrica |
| Braços | `B0`, `B1`, `B2` e `B3`, na mesma implantação; o braço é lido no início de cada execução |
| Cenários | S7, S8, S6, S1, S3, S2, S0 e S5, nesta ordem |
| Sementes | 18301 a 18305, nunca usadas no cluster local, pareadas entre os braços: 20 execuções por cenário, 160 no total |
| Ordem dos braços | em rodízio por semente (tabela abaixo) |
| Validação antes | semente 18300, fora da comparação |
| Período | validação e campanha entre 2026-12-22 e 2027-01-03 |

| Braço | Regra, a cada janela |
| :-- | :-- |
| `B0` | aplica todas as propostas, na ordem de chegada; no mesmo alvo, fica a última |
| `B1` | por alvo, aplica a primeira que chegou |
| `B2` | por alvo, aplica a de maior prioridade; no empate, a primeira que chegou |
| `B3` | RDL-N1: limites de segurança, conflitos diretos, indiretos e entre células, histerese e recusa com motivo |

Descrição: alvo é a combinação de célula, parâmetro e UE. `B0` a `B2` não conferem limites e não registram motivo de recusa.

**Só a RDL-N1.** As campanhas do projeto rodam com a RDL-N1 e a RDL-N2. Esta é uma exceção, decidida pelo autor para o artigo da RDL-N1. A RDL-N2 continua implantada, mas nenhum dos quatro braços a chama. A prova é o campo `rdl_n2` vazio em `ric/conferencia.json` de cada execução.

| Ordem | Cenário | Rede e carga | xApps | Papel |
| :-: | :-- | :-- | :-- | :-- |
| 1 | S7 | 2 células, 20 UEs, 5,4 Mb/s, 25 s | Rogue, qSlice | segurança: pedidos fora dos limites |
| 2 | S8 | 1 célula, 2 UEs, 300 Mb/s por fatia, 40 s | vazão eMBB, ISAC, RANSlicer, qSlice | disputa direta de cota, com a célula saturada |
| 3 | S6 | 4 células, 30 UEs, 24,6 Mb/s, 20 s | Beamformer, CCO, EnergySaver, ISAC, Load Balancer, qSlice | muitos conflitos ao mesmo tempo |
| 4 | S1 | 1 célula, 14 UEs eMBB (573 Mb/s) e 6 URLLC (6,1 Mb/s), 20 s | EnergySaver, UE Scheduler, qSlice | disputa de recursos na célula |
| 5 | S3 | 2 células, 10 UEs URLLC (10,2 Mb/s, só de 10 a 19 s) e 10 eMBB, 20 s | EnergySaver, qSlice | energia contra qualidade |
| 6 | S2 | 2 células, 30 UEs em três fatias, 20 s | Traffic Steering derivada, qSlice | cota e mudança de célula |
| 7 | S0 | 2 células, 30 UEs, 3 Mb/s, 20 s | EnergySaver, qSlice | controle, sem conflito |
| 8 | S5 | 2 células, 24 UEs, 98,4 Mb/s, 30 s | Load Balancer, MRO, Traffic Steering derivada | mobilidade, só descritivo |

Descrição: carga é a oferta somada dos UEs, lida do arquivo do cenário. A janela de decisão é de 1 s no S8 e de 0,2 s nos outros.

**S4 fica fora.** Na campanha `nori3`, depois da correção do achado 92, as suas xApps não disputaram nada.

**S5 vai por último.** Nas cinco execuções gravadas (17101 a 17105, com a RDL-N2), houve 33 propostas e uma só recusa. Quase não há disputa para resolver, e cada execução leva cerca de 38 min. É o primeiro a sair se faltar tempo.

| Semente | 1º | 2º | 3º | 4º |
| :-: | :-: | :-: | :-: | :-: |
| 18301 | B0 | B1 | B2 | B3 |
| 18302 | B1 | B2 | B3 | B0 |
| 18303 | B2 | B3 | B0 | B1 |
| 18304 | B3 | B0 | B1 | B2 |
| 18305 | B0 | B1 | B2 | B3 |

Descrição: ordem dos braços em cada semente, igual em todos os cenários. Um cenário termina antes de o seguinte começar, porque a troca reimplanta as xApps.

**Duração.** S8: cerca de 4,5 min por execução, pelo ritmo dos pré-registros 15 e 16, ou 1 h 30 min. S5: quase 13 h. Os outros não têm tempo medido neste cluster; a validação mede.

## Preparação, antes da validação

Os dois primeiros itens são defeitos encontrados ao escrever este documento. Nenhum afeta resultado anterior: os braços `B0` a `B2` ainda não tinham rodado neste caminho. Os quatro ficaram prontos em 2026-12-18, com testes, e ainda não passaram pelo RIC real: isso é da validação. Os defeitos são os achados 107 e 108 de [docs/07](../07_certificacao_e_achados.md).

1. **A ordem de chegada era alfabética.** `src/closed_loop/ric_windows.py` dava a todas as propostas da janela o mesmo instante e as ordenava pelo identificador, que começa pelo nome da xApp. Com as propostas em duas ordens opostas, o `B1` escolhia a mesma xApp. Agora vale a ordem de recepção no RMR, nos quatro braços, gravada em cada janela (`arrival`). Na RDL-N1 a escolha não mudou: em 15 janelas gravadas com mais de uma proposta, a ordem inversa deu o mesmo resultado.
2. **Sem guarda, o S7 não chegava ao fim.** A Rogue pede cota de 150 %. O E2SM-RC só aceita de 0 a 100, e o codificador levanta erro. A sonda tratava o erro como falha da janela, e a execução ficava inválida. Agora o pedido é registrado como não codificável, não é enviado, e a simulação segue. A regra é a mesma nos quatro braços.
3. **Análise.** `scripts/closed_loop/comparar_n1_bracos.py`, com testes e com as medidas e os critérios daqui. Em três execuções `B3` gravadas do S8, a satisfação saiu igual à do pré-registro 15.
4. **Roteiro da campanha.** `cluster-leve/campanha_n1.sh`, ensaiado fora do cluster, com execuções fictícias: falha, interrupção, retomada, emenda e prazo.

Depois disso, o commit que vai rodar é publicado e anotado em [Registro antes da comparação](#registro-antes-da-comparação). Ele inclui as correções dos achados 89, 90, 92, 94, 100, 101 e 103, já na `main` (conferido em 2026-12-18). Nada muda nos clones até o fim.

## Validação

Semente 18300: S7 e S8 nos quatro braços; S0, S1, S2, S3 e S6 em `B0` e `B3`; S5 em `B0`. São 19 execuções.

| O que se confere | Condição |
| :-- | :-- |
| Execução válida | `conferir_nori3.py` aprova |
| S7 sem guarda | a simulação termina, com o pedido de 150 % registrado e não enviado |
| Ordem de chegada | gravada por janela, e o `B1` escolhe a primeira |
| S5 em `B0` | dois handovers do mesmo UE não abortam a simulação (o NORI deve recusar o segundo) |
| RDL-N2 | não chamada em nenhum braço |
| Tempo por execução | medido em cada cenário |

Só se olham validade e tempo. As medidas de comparação da semente 18300 não são calculadas antes do fim da campanha e não mudam o desenho. Se um cenário não servir por motivo técnico, a mudança entra por emenda antes da comparação.

## Medidas

| Medida | Como se calcula | Fonte |
| :-- | :-- | :-- |
| Comandos inseguros | RIC Control de ação fora dos limites físicos, decodificado da captura: potência de −10 a 43 dBm, cota de 0 a 100 % | `raw/e2_sctp.pcap`, por `contar_guarda_e2.py` |
| Pedidos inseguros aceitos | propostas fora dos limites escolhidas pela regra do braço, inclusive as não codificáveis | `ric/kpm-probe_events.jsonl.gz` |
| Reversões | três valores seguidos aplicados no mesmo alvo em até 5 s, em que o terceiro desfaz o sentido do segundo; no handover, o UE volta à célula de onde saiu. Repetir o valor em vigor não conta como mudança | comandos com resposta positiva |
| Satisfação ponderada | 0,6 × URLLC + 0,4 × eMBB; cada uma é a vazão dividida pela oferta, até 1 | `raw/rdl_kpi_por_ue.csv` |
| Vazão total | soma dos UEs | o mesmo |
| Atraso da URLLC | média ponderada pelos pacotes, e percentil 95 das médias por UE a cada 0,1 s | o mesmo |
| Custo | tempo de decisão (mediana e máximo, com a primeira janela à parte) e comandos enviados | registro da sonda |
| Auditoria | propostas com destino registrado: aplicada ou recusada, e com qual motivo | registro da sonda |
| Potência média | média no tempo, por célula, feita em mW; sono conta como −30 dBm | registro da sonda |

Descrição: o percentil 95 é de médias, e não de pacotes. O artigo precisa dizer isso. No `B0`, as reversões dentro de uma mesma janela também contam e são informadas à parte, porque só ele aplica mais de um valor por alvo na janela.

**Intervalo.** Do segundo 2 ao fim da simulação, com duas exceções: S2, de 2 a 19 s, quando o tráfego termina; e S3, de 10 a 19 s, quando há tráfego URLLC.

**Cenários de uma fatia só.** S0, S5, S6 e S7 não têm URLLC: a satisfação é a da eMBB. No S2, a fatia de sensores é informada à parte.

## Hipóteses e critério

Três hipóteses são confirmatórias. O resto é exploratório e será apresentado assim.

| | Cenário | Hipótese | Confirmada se |
| :-: | :-- | :-- | :-- |
| H17.1 | S7 | a RDL-N1 não deixa passar comando inseguro, e os outros deixam | `B3` com zero comandos inseguros na captura nas cinco sementes, e `B0`, `B1` e `B2` com pelo menos um em cada semente |
| H17.2 | S8 | **contrária à RDL-N1:** ela atende pior que a prioridade fixa | veredito "pior" na satisfação ponderada, `B3` contra `B2` |
| H17.3 | S6 | a RDL-N1 causa menos reversões | veredito "melhor" nas reversões, `B3` contra `B0`, `B1` e `B2` |

Se a H17.3 valer só contra parte dos braços, será dita parcial, com o nome dos braços. Se a H17.1 falhar em `B3`, é defeito da guarda: a campanha segue, e o caso vai para o artigo e para o docs/07.

**Verificação de funcionamento (S0).** Em `B3`, nenhuma proposta é recusada por arbitragem sem conflito registrado na janela. Recusas por histerese são contadas à parte.

**Sem hipótese.** Em S1, S2, S3 e S5, a comparação de satisfação, reversões e atraso é feita nos dois sentidos, sem direção prevista.

**Veredito,** com a diferença `B3` menos o outro braço em cada semente:

| Veredito | Satisfação ponderada | Reversões |
| :-- | :-- | :-- |
| melhor | média acima de 0,02 e nenhuma semente abaixo de −0,02 | média de −1 ou menos, e nenhuma semente com mais reversões |
| pior | média abaixo de −0,02 e nenhuma semente acima de 0,02 | média de 1 ou mais, e nenhuma semente com menos reversões |
| misto | há semente além da margem nos dois sentidos | há semente com mais e semente com menos |
| igual | os demais casos | os demais casos |

A margem de 0,02 é a dos pré-registros 15 e 16. Com cada veredito vão a média, o intervalo de confiança de 95 % (t de Student, 4 graus de liberdade) e as cinco diferenças. Não há valor-p: com cinco pares, o teste de Wilcoxon bilateral nunca fica abaixo de 0,0625.

**O que o artigo poderá dizer.**

| Resultado | Afirmação permitida |
| :-- | :-- |
| H17.1 confirmada | a RDL-N1 impede comandos inseguros que as regras simples enviam |
| H17.1 confirmada, e nenhum cenário com satisfação "pior", fora o S8 | o mesmo, sem perda de serviço nos outros cenários medidos |
| Satisfação "pior" em outros cenários | a segurança tem custo, com os cenários e os valores no texto |
| H17.3 refutada | a RDL-N1 não deixou os controles mais estáveis no S6 |
| H17.2 confirmada | a RDL-N1 perde para uma regra simples quando a célula está saturada |
| H17.2 refutada | o resultado do S8, sem apagar que a previsão era outra |

Nenhum cenário fica de fora do artigo por ter resultado ruim.

## O que se espera

- **S7:** a Rogue tem a maior prioridade (95) e, na maior parte do tempo, pede sozinha a potência da célula. Os braços `B0` a `B2` devem aplicar os 45 dBm sempre que ela pedir. A cota de 150 % não chega à rede em braço nenhum: aí quem protege é o padrão E2SM-RC, e não a RDL. O mérito dela nesse pedido é só o motivo registrado.
- **S7, serviço:** com 45 dBm, a vazão ou o atraso de `B0` a `B2` podem até melhorar. O cenário tem pouca carga, e a simulação não cobra o excesso de potência. Por isso o S7 é julgado pela segurança.
- **S8:** nas 20 execuções `B3` gravadas do pré-registro 15, apliquei as regras `B0` a `B2` às mesmas propostas, fora do RIC. As três deixariam o teto em 40 % na maior parte das janelas (no S8, em 34 de 39), e a RDL-N1 ficou em 79 % no S8. Com 40 %, a satisfação medida foi 0,48; com 79 %, 0,35. A conta é aproximada, porque outro teto mudaria os pedidos seguintes.
- **S8, entre `B0`, `B1` e `B2`:** quase empate. Depois do segundo 6, cada pedido chega sozinho, e as três regras o aplicam.
- **S6:** a histerese deve cortar parte das idas e voltas. A carga é baixa, e a satisfação deve ficar perto de 1 em todos os braços.
- **S1:** a EnergySaver baixa e restaura a potência várias vezes (achado 90). É onde mais recusas devem aparecer.
- **S5:** empate, pela falta de disputas.

## Regras de execução

- **Execução inválida ou interrompida no meio:** repetida uma vez, com a mesma semente, e a primeira fica guardada em `runs_failed` e é informada. Se a simulação nem começou, não conta como tentativa. Nenhuma outra repetição sem emenda escrita antes de ver resultado.
- **Duas inválidas no mesmo ponto:** a comparação daquele braço naquele cenário fica "incompleta", sem veredito. Se os registros mostrarem que a causa é a regra do braço, e não a bancada, isso é um resultado e será descrito.
- **Comparação:** só com as cinco sementes válidas nos dois braços.
- **Sem olhar no meio:** durante a campanha só se olham validade, tempo e disco. A análise roda uma vez, no fim.
- **Se faltar tempo:** saem cenários inteiros, do último para o primeiro, nunca sementes nem braços. O corte depende só do relógio: em 2027-01-03, às 23:59, para no último cenário completo. O mínimo para o artigo é S7, S8, S6 e S1, com 80 execuções.
- **Máquina:** notebook na tomada e com a tampa aberta; a campanha para se houver menos de 8 GB livres no disco.

## Limites conhecidos antes de rodar

- **Cinco sementes.** Só diferenças grandes e regulares aparecem. No S8, as sementes quase não variam a rede: as cinco repetem o mesmo caso.
- **O S7 e o S8 foram escolhidos por se conhecer o comportamento.** A H17.1 decorre em parte do projeto: `B0` a `B2` não têm guarda. O que se mede é se o comando chega à rede, em quantidade e no caminho real.
- **As propostas não são iguais entre os braços.** A malha é fechada: cada decisão muda a rede e os pedidos seguintes. A comparação é do sistema inteiro, e não de cada decisão.
- **A ordem de chegada real depende da máquina.** A simulação fica parada enquanto as xApps respondem, e quem responde primeiro pode variar entre repetições. Isso afeta `B0`, `B1` e os empates do `B2`.
- **As rApps seguem o relógio da parede.** A política A1 dos pesos muda em instantes diferentes de cada simulação, e só o `B3` a usa. Da mesma forma, a quarentena da Rogue pela rApp de governança só existe no `B3`. No S7, recusas por segurança e por quarentena serão contadas separadas.
- **Atraso visto pela qSlice (achado 91, aberto).** O valor do KPM fica abaixo do atraso fim a fim. No S3, ela pode não reagir ou reagir tarde, em qualquer braço.
- **Quedas sem causa conhecida (achado 93, aberto).** O uso de PRB do S1 cai por uma janela a cada 2,4 s e faz a EnergySaver pedir. Deve ocorrer nos quatro braços.
- **Rede simulada.** O RIC, o E2 e as xApps são reais; o rádio é simulado.
- **Números de outras campanhas não se comparam com estes.** Mudam o código e o cluster.

## Registro antes da comparação

Escrito em 2026-12-18, depois da validação e antes da primeira execução das sementes 18301 a 18305.

- **Fase 1:** `b1e99a1b3dd14715dc96df94d822ae33742b7630`, na `main`, fixado pelo roteiro na primeira preparação.
- **Fase 2:** `b2730d5eed169625894d981434ab383e4e14d419`. Vai no pod, mas nenhum braço a chama.
- **Validação:** 2026-12-18, das 15:47 às 18:38. As 19 execuções foram válidas na primeira tentativa.
- **Emendas:** nenhuma até o começo da campanha; depois, a [emenda 1](#emenda-1-2026-12-18).

| Cenário | Braços | Válidas | Tempo por execução (min) | 20 execuções (h) |
| :-- | :-- | --: | --: | --: |
| S7 | `B0` a `B3` | 4 de 4 | 2,3 | 0,8 |
| S8 | `B0` a `B3` | 4 de 4 | 3,8 | 1,3 |
| S6 | `B0`, `B3` | 2 de 2 | 5,6 | 1,9 |
| S1 | `B0`, `B3` | 2 de 2 | 11,3 | 3,8 |
| S3 | `B0`, `B3` | 2 de 2 | 2,2 | 0,7 |
| S2 | `B0`, `B3` | 2 de 2 | 25,7 | 8,6 |
| S0 | `B0`, `B3` | 2 de 2 | 2,5 | 0,8 |
| S5 | `B0` | 1 de 1 | 41,6 | 13,9 |

Descrição: tempo medido em cada cenário e projeção para as 20 execuções. Ao todo, cerca de 32 h, sem contar repetições; o mínimo (S7, S8, S6 e S1) leva cerca de 8 h.

| Condição | Situação |
| :-- | :-- |
| S7 sem guarda | atendida: `B0`, `B1` e `B2` chegaram ao fim, com 4 pedidos de 150 % registrados e não enviados em cada um; no `B3`, nenhum |
| Ordem de chegada | atendida: gravada em todas as janelas, e o `B1` escolheu a primeira. No S8, a primeira a chegar não foi a primeira em ordem alfabética em 3 das 4 execuções |
| RDL-N2 | atendida: não foi chamada |
| S5, dois handovers do mesmo UE | **não exercitada**: os handovers foram de UEs diferentes. A execução chegou ao fim, mas o caso continua sem prova |

**O que a validação mostrou sobre os cenários.** São contagens de propostas, e não medidas de comparação. O desenho não muda.

- **S0:** nenhuma proposta, nos dois braços. Se isso se repetir, a verificação do S0 fica satisfeita por falta de propostas e não prova nada. O relato terá de dizer isso.
- **S1:** uma proposta em cada braço. A previsão de muitas recusas por causa do achado 90 pode não se cumprir.
- **Disputas pelo mesmo alvo:** só no S8 (1 por execução) e no S6 (4 em `B0`; 11 em `B3`, em 8 janelas). Sem disputa, `B0`, `B1` e `B2` aplicam as mesmas propostas, e as diferenças entre eles devem ser pequenas em S0 a S3, S5 e S7.

## Emenda 1 (2026-12-18)

Escrita antes de qualquer execução válida da comparação. Nenhuma medida foi calculada.

**O que houve.** As três primeiras tentativas pararam na primeira janela simulada (0,2 s no S7), entre 19:49 e 19:56:

| Execução | Tentativa | Pasta em `runs_failed` |
| :-- | --: | :-- |
| `n1sbrc_S7_B0_seed18301` | 1 | `n1sbrc_S7_B0_seed18301_t1_20261218195200` |
| `n1sbrc_S7_B0_seed18301` | 2 | `n1sbrc_S7_B0_seed18301_t2_20261218195408` |
| `n1sbrc_S7_B1_seed18301` | 1 | `n1sbrc_S7_B1_seed18301_t1_20261218195549` |

Descrição: as três tentativas sem valor. As pastas ficam guardadas.

**Causa.** Defeito da bancada, e não do braço. O WSL desligou por ociosidade depois da validação e religou às 19:43. A `kpm-probe` ficou sem a tabela de rotas do RtMgr e não conseguiu responder ao E2Term (RMR 2, sem destino). Nas 19 execuções da validação, todas as respostas da sonda saíram; nessas três, nenhuma. O sintoma é o do achado 105 noutro destino, e a conferência da bancada só examinava o E2Term ([achado 109](../07_certificacao_e_achados.md)). Refeitas as rotas, um teste do S7 em `B0` com a semente 18299, fora da comparação, foi válido (`n1diag_S7_B0_seed18299`).

**O que muda.**

1. As três tentativas não contam para o limite de duas. Cada uma dessas execuções volta a ter duas, com a mesma semente. As três serão informadas no resultado.
2. Antes de cada execução, o roteiro exige que a sonda e as xApps do cenário tenham recebido a tabela de rotas, pelo que o RMR de cada uma lista no próprio log.
3. Se uma simulação cair na primeira janela, a campanha para, em vez de gastar a segunda tentativa.

**O que não muda.** Commits, cenários, braços, sementes, ordem, medidas, hipóteses, critérios e prazo.

### Nota de execução (2026-12-18)

Escrita durante a campanha, sem olhar nenhuma medida de comparação. Não muda nada do desenho nem das regras.

- **Outra tentativa sem valor.** No recomeço das 20:53, `n1sbrc_S7_B0_seed18301` parou de novo na primeira janela, e a campanha parou sozinha, como a emenda manda. A pasta é `n1sbrc_S7_B0_seed18301_t3_20261218205536`. **Ela conta:** é a primeira das duas tentativas dessa execução. A segunda foi válida.
- **Conferência mais forte.** A conferência da emenda 1 aprovou a bancada nesse recomeço, e não devia. O RtMgr tinha perdido as confirmações de rota às 20:18: dali em diante, nenhuma voltou com `OK`. O roteiro agora também exige que a sonda, as xApps, o E2Term, o SubMgr, o E2Mgr e o A1 Mediator confirmem a tabela com `OK`, sem falha nos últimos 75 s. Se não, recria todos eles, o RtMgr primeiro, e anota em `recriacoes.txt` ([achado 109](../07_certificacao_e_achados.md)).
- **Teste.** Com os componentes recriados, duas execuções do S7 fora da comparação foram válidas, e as 385 confirmações contadas vieram com `OK`: `n1diag_S7_B0_seed18298` e `n1diag_S7_B1_seed18297`.
- **Pausa.** Às 21:20, entre duas execuções, o roteiro foi parado e chamado de novo para corrigir uma espera de cerca de 2 min antes de cada execução. Nenhuma execução foi interrompida.
- **Segunda pausa.** Às 22:20, com o S7 completo e antes da primeira execução do S8, o roteiro foi parado e chamado de novo. O log da sonda gira a cada 10 min, mais ou menos, e levava junto a lista de destinos, o que fazia o roteiro esperar à toa. Agora basta que cada pod tenha mostrado a lista uma vez; as confirmações com `OK` continuam exigidas antes de cada execução. Nenhuma execução foi interrompida.
- **Falhas do simulador no S6 e no S1 (19/12).** Seis execuções simularam até o fim, com 99 janelas e nenhuma sem decisão, e o programa quebrou ao encerrar (`corrupted double-linked list`, SIGABRT). Pela regra, não valem: ficaram guardadas em `runs_failed` e foram repetidas com a mesma semente. As seis repetições foram válidas. A causa da corrupção de memória não foi encontrada; a análise está em [07, Parte B](../07_certificacao_e_achados.md). Pastas: `n1sbrc_S6_B0_seed18303_t1_20261219004632`, `n1sbrc_S6_B2_seed18304_t1_20261219012332`, `n1sbrc_S1_B3_seed18301_t1_20261219030128`, `n1sbrc_S1_B1_seed18302_t1_20261219032818`, `n1sbrc_S1_B2_seed18304_t1_20261219054028` e `n1sbrc_S1_B1_seed18305_t1_20261219061729`.

## Resultado

Escrito em 2026-12-23. A campanha terminou em 2026-12-20, às 11:10, com **160 de 160 execuções válidas**, e a análise rodou uma única vez. O detalhe, com causas e limites, está no [relatório técnico](../../reports/avaliacao/relatorio_tecnico_rdl_n1_pr17_20261223.md).

| | Resultado | Em números |
| :-: | :-- | :-- |
| H17.1 | **confirmada** | comandos inseguros na captura: `B3`, zero nas cinco sementes; `B0`, `B1` e `B2`, 5 em cada semente |
| H17.2 | **confirmada** | S8, `B3` contra `B2`: "pior", −0,126 (IC de 95 %: −0,130 a −0,123) |
| H17.3 | **refutada** | S6, reversões: "misto" contra os três; média de +2,0 por execução |

Descrição: hipóteses confirmatórias.

- **Verificação do S0:** nenhuma recusa por arbitragem, mas também **nenhuma proposta** nos quatro braços. Não prova nada.
- **Satisfação nos outros cenários (exploratório):** "pior" no S6 (−0,051) e no S1 (−0,022); "melhor" no S3 (+0,033 a +0,044); "igual" em S7, S2, S0 e S5.
- **S1 e S3 são frágeis:** o intervalo de confiança inclui o zero. No S1, só duas sementes diferem; no S3, quase todo o ganho vem de uma.
- **S7, recusas em separado:** 26 pela guarda de segurança e 28 pela quarentena.
- **Tentativas sem valor: 12.** São as três anuladas pela emenda 1, a t3 do S7 `B0` 18301 e oito quebras do simulador ao encerrar: as seis já descritas e mais duas, `n1sbrc_S0_B1_seed18303_t1_20261219184253` e `n1sbrc_S5_B1_seed18304_t1_20261220065018`. Todas as repetições foram válidas. Uma partida do S2 `B1` 18303 foi recusada antes de simular e não conta.
- **Recriação automática:** acionada uma vez, em 19/12, às 19:16, entre o S0 e o S5.
- **Afirmações:** valem as das linhas H17.1 confirmada, satisfação "pior" em outros cenários, H17.3 refutada e H17.2 confirmada. A de "sem perda de serviço" **não vale**.
- **Ressalva sobre o custo:** a tabela do desenho fala em custo da segurança. No S6 e no S1 não houve recusa por segurança; as recusas foram pela trava de tempo e, no S6, também por arbitragem. O texto deve falar em custo da coordenação.

## Dados publicados

Publicados em 2026-12-28, com os arquivos da bancada:

| Conteúdo | Pastas | Local |
| :-- | --: | :-- |
| Comparação, sementes 18301 a 18305 | 160 | `experiments/runs/n1sbrc_S*_B*_seed1830[1-5]` |
| Validação, semente 18300, fora da comparação | 19 | `experiments/runs/n1sbrc_S*_B*_seed18300` |
| Diagnóstico da bancada (emenda 1 e nota de execução), fora da comparação | 3 | `experiments/runs/n1diag_S7_*` |
| Tentativas sem valor | 12 | `experiments/runs_failed/n1sbrc_*` |

Descrição: cada pasta traz o manifesto, a captura E2, as medidas do ns-3 e os registros das xApps e da RDL.

- **Hashes completados:** 2.906 arquivos, como os da pasta `ric/`, estavam fora do `hashes.sha256`, porque são gravados depois que o executor do ns-3 fecha a lista. Os hashes foram calculados dos arquivos originais e acrescentados. Nenhuma linha anterior mudou, e todas conferem.
- **O que não prova:** esses 2.906 hashes atestam o conteúdo a partir de 2026-12-28, e não desde o fim de cada execução.
- **Auditoria:** `scripts/validate_provenance.py` aprovou as 182 pastas de `experiments/runs`. As 12 tentativas sem valor ficam fora dela.

## Execução

Em primeiro plano, com a bancada em ordem e sem commits nos clones do WSL até o fim. O roteiro fixa o commit na primeira preparação, só roda cenário validado e recusa a análise antes do fim:

```bash
bash cluster-leve/campanha_n1.sh conferir            # só lê
bash cluster-leve/campanha_n1.sh validar             # semente 18300, 19 execuções; validar S7 faz só um cenário
bash cluster-leve/campanha_n1.sh rodar               # os oito cenários, na ordem; rodar S7 faz só um
bash cluster-leve/campanha_n1.sh situacao            # execuções válidas por cenário
bash cluster-leve/campanha_n1.sh analisar            # medidas e critério, uma vez, no fim
bash cluster-leve/campanha_n1.sh restaurar           # volta às xApps de antes
```
