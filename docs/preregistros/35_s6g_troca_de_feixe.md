# 35. S6G: a troca de feixe ajuda os UEs que andam?

Registrado em 2026-12-31, antes de qualquer execução. **Concluído em 2027-01-01:** a troca de feixe piorou o sinal, e a causa está no canal do cenário ([resultado](#resultado-2027-01-01)).

**Por que esta campanha.** Desde 2026-12-31 a Beamformer escolhe o feixe de cada UE no S6G ([achado 124](../07_certificacao_e_achados.md)). A [validação](../08_malha_fechada.md#44-xapps-próprias) mostrou que o controle funciona de ponta a ponta, mas não que ele ajuda: o SINR caiu em 6 das 9 trocas que tinham medida antes.

**Pergunta.** Com a RDL decidindo, trocar o feixe melhora o sinal dos UEs que andam e o atendimento da rede?

## O que já se viu

Tudo vem da execução de validação do S6G: semente 34000, 15 s, `N12`, fora desta comparação.

- **A RDL aceitou os 44 pedidos,** 10 deles de feixe. As 20 disputas com pedido de feixe terminaram com os dois lados aceitos.
- **A prioridade estática (`B2`) teria decidido igual em todas as janelas.** Ela só recusa quando dois pedidos têm o mesmo alvo na janela, e isso não aconteceu.
- **Por isso esta campanha não compara regras.** Com decisões iguais, `B2` contra RDL mediria zero. A comparação aqui é com e sem a troca de feixe, e a H35.3 mede se vale comparar regras depois.
- **A queda do SINR depois da troca não diz se a troca foi ruim.** O UE anda, e a CCO muda a potência ao mesmo tempo. Falta saber qual seria o SINR sem a troca, no mesmo lugar e instante.

## Desenho

| Item | Valor |
| :-- | :-- |
| Cenário | S6G: 4 células, 30 UEs (6 andam a 5 m/s), 30 s, janela de 0,2 s |
| xApps | as seis do S6 (`S6Gx06`), nos dois braços |
| RDL | RDL-N1 e RDL-N2 (`N12`), nos dois braços |
| Sementes | 35001 a 35005, nunca usadas |
| Execuções | 10: os dois braços em cada semente, alternando quem começa |
| Validação antes | semente 35000, braço fixo, 30 s, fora da comparação |
| Caminho | NORI v3.00 com os patches 0012 e 0013, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Onde | no notebook |
| Duração prevista | cerca de 11 h com a validação: 15 s simulados levaram 32 min |

| Braço | Prefixo | `bf_beam_margin_db` | O que a Beamformer faz |
| :-- | :-- | --: | :-- |
| troca | `pr35t` | 3 | pede outro feixe quando ele chega ao UE com 3 dB a mais por 0,4 s |
| fixo | `pr35f` | 1000 | lê o KPM e nunca pede; o UE fica no feixe que recebeu no acesso ou no handover |

**Por que a Beamformer continua implantada no braço fixo.** Cada consulta de medidas do E2 muda os sorteios do canal no simulador (emenda 4 do pré-registro 34, no ramo `feat/pr34-simulador-corrigido`). Tirar a xApp mudaria o número de assinaturas, e a diferença medida misturaria os sorteios com o feixe.

**Por que a semente serve de par.** O caminho de cada UE não depende dos controles. Na mesma semente, UE e instante, os dois braços têm o UE no mesmo lugar.

## Medidas, hipóteses e critério

- **SINR dos UEs que andam:** o do KPM, por UE e por janela, do segundo 2 ao fim. Entram só os instantes medidos nos dois braços. SINR 0 é falta de medida ([achado 126](../07_certificacao_e_achados.md)) e fica fora. O valor da semente é a média das diferenças, troca menos fixo.
- **Satisfação e reversões:** as do [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md), com as mesmas margens. O feixe fica fora das reversões, porque aquela conta junta os UEs da célula.
- **Veredito do SINR:** "melhor" se a média das cinco sementes passar de +1 dB e nenhuma ficar abaixo de −1 dB; "pior", o contrário; "misto", se houver semente além de 1 dB para cada lado; "igual", nos outros casos. A margem de 1 dB é um terço da que a Beamformer exige para pedir.

| | Hipótese | Confirmada se | Refutada se |
| :-: | :-- | :-- | :-- |
| H35.1 | os UEs que andam têm sinal melhor com a troca | SINR "melhor" | qualquer outro veredito |
| H35.2 | a rede atende melhor com a troca | satisfação "melhor" | qualquer outro veredito |
| H35.3 | a RDL decide diferente da prioridade estática | em 3 ou mais das 5 execuções do braço troca, o `B2` escolheria outros pedidos em alguma janela | em 2 ou menos |

**A H35.3 não precisa de simulação nova.** Até a primeira janela diferente, as duas regras mandam os mesmos comandos. Sem janela diferente, a execução com o `B2` teria as mesmas decisões.

**Controle do método.** As três hipóteses só valem se cada execução do braço troca tiver pelo menos uma troca de feixe confirmada pela gNB.

**Decisão,** pela primeira linha que valer:

| Condição | Conclusão |
| :-- | :-- |
| falta execução válida, ou o controle falhou | sem resposta |
| H35.1 refutada, ou satisfação "pior" | rever a regra da Beamformer antes de outra campanha com feixes |
| H35.3 confirmada | propor a campanha da RDL contra a prioridade estática no S6G |
| H35.3 refutada | a Beamformer fica como está, e o S6G precisa de outro desenho para comparar regras |

**Informado, sem decidir nada:**
- efeito de cada troca: SINR do UE menos o do braço fixo no segundo seguinte, e quantas trocas pioraram;
- trocas que devolvem o UE ao feixe anterior em até 5 s;
- vazão, atraso, reversões, tempo de decisão e comandos por parâmetro;
- instante da primeira troca e da primeira diferença de tráfego entre os braços. Se a diferença vier antes da troca, ela tem outra causa, e isso é dito.

A conta está em `scripts/closed_loop/comparar_pr35.py`, com testes, escrita antes das execuções. Ela recusa a execução em que a margem gravada pela Beamformer não é a do braço, e a do braço fixo com pedido de feixe.

## O que se espera

- **H35.1:** confirmada. Um UE que anda sai do feixe em que entrou.
- **H35.2:** refutada, por "igual". Só 6 dos 30 UEs andam, e 2 deles são da fatia eMBB.
- **H35.3:** refutada, se as execuções forem como a da validação.
- **Decisão provável:** a última linha. A campanha mede o valor da xApp e diz se o S6G serve para o passo seguinte.

## Limites conhecidos antes de rodar

- **A medida de feixe é ideal.** A Beamformer vê a potência do caminho direto, sem erro nem desvanecimento. Numa rede real, o ganho tende a ser menor.
- **O braço fixo não é uma rede sem gerência de feixes.** Uma gNB real também troca o feixe sozinha. O que se mede é a troca pedida pelo RIC contra nenhuma troca.
- **Um feixe por vez em cada portadora.** O NORI não simula feixes simultâneos.
- **As políticas A1 chegam no tempo do relógio,** e não no da simulação. Isso pode mudar alguma decisão entre os braços sem relação com o feixe.
- **O feixe muda a rede, e as outras xApps reagem.** A diferença medida inclui a reação da CCO, e não só o feixe.
- **Cinco sementes** mostram efeito grande; um ganho perto da margem pode ficar sem conclusão clara.
- **Este S6G não se compara com o S6, o S6E nem o S6F,** porque a antena é outra.
- **O defeito do 5G-LENA na reconexão** (pré-registro 34) existe neste simulador. Depois de um handover, um UE pode parar de receber dados. A execução continua valendo, e o caso é relatado.

## Regras de execução

- **Validação:** precisa ser válida, sem nenhum pedido de feixe e com a margem 1000 gravada pela Beamformer. Satisfação e SINR dela não são abertos. Sem isso, a campanha não começa.
- **Mesmo programa do começo ao fim:** um commit da Fase 1, um da Fase 2 e uma compilação do NORI, anotados abaixo.
- **Execução inválida:** repetida uma vez, com a mesma semente. Se uma execução gastar as duas tentativas, a campanha para.
- **Causa externa não gasta tentativa:** queda de energia, desligamento da máquina ou do WSL e bancada fora de ordem, com no máximo uma janela decidida no último caso. A causa é anotada antes de repetir. São no máximo três repetições por execução.
- **Disco:** a campanha para com menos de 4 GB livres no `C:`.
- **Análise:** uma vez, com a campanha encerrada.

## Registro antes da comparação

| Item | Valor |
| :-- | :-- |
| Commit da Fase 1 | `bec0c228e6516f09068b9e08c2148bf585841b35` |
| Commit da Fase 2 | `af0a17e65a01c8f4ef6611292dff7d132eb206c5` |
| NORI | v3.00 com os patches 0002, 0003, 0005 a 0010, 0012 e 0013; começo do sha256 da biblioteca `5cd5ba2c1323df6a` e do programa `49b47e69cbbecb02` |
| Validação | `pr35f_S6Gx06_N12_seed35000`, válida na primeira tentativa em 2026-12-31: 149 janelas, código de saída 0, 3776 s; satisfação e SINR não foram abertas |
| Emendas | nenhuma |
| Interrupções por causa externa | uma, sem execução perdida: em 2027-01-01, às 00:33, a campanha parou entre duas execuções pela regra do disco. Foi retomada à 01:14, depois de o WSL reiniciar. Às 01:50, com os componentes RMR do RIC recriados, começou a execução seguinte |
| Tentativas sem valor | uma: `pr35t` 35004, tentativa 1. Na janela de 1,4 s, a `isac_radar` avisou 4,2 s depois das outras xApps, e a RDL decidiu sem ela. Todas as xApps receberam todas as medidas. A causa não foi provada; a máquina tinha acabado de recriar o RIC. A tentativa 2 foi válida |
| Limite do disco | o roteiro arredonda o espaço livre para cima. A última execução começou com 4,0 GB ou um pouco menos |

## Resultado (2027-01-01)

**As 10 execuções são válidas. A troca de feixe piorou o sinal dos UEs que andam em 4,6 dB, na média das cinco sementes.** O controle do método passou: cada execução do braço troca teve de 15 a 19 trocas confirmadas pela gNB.

| | Hipótese | Resultado |
| :-: | :-- | :-- |
| H35.1 | os UEs que andam têm sinal melhor com a troca | **refutada:** SINR "pior" |
| H35.2 | a rede atende melhor com a troca | **refutada:** satisfação "misto" |
| H35.3 | a RDL decide diferente da prioridade estática | **confirmada** nas 5 execuções |

**Decisão, pela segunda linha da tabela:** rever a regra da Beamformer antes de outra campanha com feixes.

| Diferença, troca menos fixo | 35001 | 35002 | 35003 | 35004 | 35005 | Média | IC de 95 % | Veredito |
| :-- | --: | --: | --: | --: | --: | --: | :-: | :-- |
| SINR dos UEs que andam (dB) | −6,2 | −4,1 | −8,0 | −4,9 | +0,2 | −4,6 | −8,4 a −0,8 | pior |
| Satisfação | −0,008 | −0,017 | −0,016 | −0,024 | +0,023 | −0,008 | −0,031 a +0,015 | misto |
| Reversões | 0 | +1 | 0 | −6 | 0 | −1 | −4,5 a +2,5 | misto |

Médias das cinco execuções de cada braço, só informadas:

| Medida | Troca | Fixo |
| :-- | --: | --: |
| Satisfação | 0,774 | 0,782 |
| Vazão total (Mb/s) | 288 | 297 |
| Atraso da URLLC (ms) | 8,3 | 7,6 |
| Atraso da eMBB (ms) | 6,7 | 6,5 |

- **Efeito de cada troca:** 57 das 81 pioraram o SINR no segundo seguinte; a média foi −7,3 dB e a mediana, −6,1 dB.
- **Volta ao feixe anterior em até 5 s:** 2 casos.
- **Tempo de decisão, mediana por execução:** de 3,8 a 7,8 ms com a troca e de 4,0 a 15,0 ms sem ela.
- **Os braços já diferiam antes do primeiro feixe trocado.** Em 4 das 5 sementes, a primeira diferença de tráfego veio de 0,1 a 1,9 s antes da primeira troca; só na 35004 veio depois. Parte da diferença de satisfação, portanto, tem outra causa.

### Por que o feixe "melhor" piorou

**Esta parte é exploração, feita depois de ver o resultado. Não muda os vereditos nem a decisão.**

**A causa está no cenário, e não na regra da xApp: o canal do S6G não acompanha o UE que anda** ([achado 128](../07_certificacao_e_achados.md)).

- **O canal fica parado.** O simulador sorteia as direções do canal uma vez por par de gNB e UE e só as refaz se `ThreeGppChannelModel::UpdatePeriod` for maior que zero. No S6G vale o padrão, zero.
- **A medida de feixe anda.** O KPM calcula a potência de cada feixe pela posição atual do UE. A Beamformer pede o feixe certo para onde o UE está, mas o sinal ainda chega pela direção do começo.

| Instantes em que os braços usavam feixes diferentes, na mesma célula | Valor |
| :-- | --: |
| Amostras | 1785 |
| Ganho prometido pela medida de feixe | +16,7 dB |
| Ganho obtido no SINR | −10,0 dB |

- **Com o mesmo feixe nos dois braços,** a diferença média de SINR foi 0,2 dB, em 18520 amostras.
- **No braço fixo, o feixe em uso não perdeu sinal.** Quando a medida o punha mais de 12 dB atrás do melhor, o SINR mediano era 20,9 dB; quando o punha a menos de 3 dB, 18,5 dB.

**O que isso permite concluir:**
- A campanha não mede quanto vale trocar o feixe de um UE que anda. Para isso, o canal do S6G precisa acompanhar o movimento.
- Se a troca ajuda com o canal atualizado, só outra campanha responde, com pré-registro e sementes novas. O canal e a medida de feixe foram corrigidos e testados sem o RIC no mesmo dia ([08](../08_malha_fechada.md) §4.4, achados 128 e 129): a troca passou a melhorar o sinal dos UEs com e sem visada.
- Nenhuma outra campanha tem esse defeito: fora do S6F e do S6G, os cenários com UEs que andam usam antena de um elemento.

Conta: `scripts/closed_loop/conferir_ganho_do_feixe.py`.

### O que se esperava e o que veio

- **H35.1:** esperava-se confirmada, e foi refutada.
- **H35.2:** esperava-se refutada por "igual", e foi refutada por "misto".
- **H35.3:** esperava-se refutada, e foi confirmada. A primeira janela diferente veio entre 1,6 e 5,2 s. A validação, com outra semente, não teve nenhuma em 15 s: uma execução só não bastava para prever isso.

## Execução

```bash
python scripts/closed_loop/comparar_pr35.py --plano      # as 10, na ordem: <prefixo> <cenário> <braço> <semente>
# xApps do braço fixo; no braço troca, o mesmo comando sem o último argumento
python scripts/closed_loop/valores_ric.py S6Gx06 xapps beamformer.bf_beam_margin_db=1000 > valores-xapps.yaml
bash scripts/deploy_xapps.sh -f valores-xapps.yaml
bash scripts/run_nori3.sh S6Gx06 N12 <semente> pr35f     # uma execução
python scripts/closed_loop/comparar_pr35.py --json resultado.json experiments/runs/pr35?_S6Gx06_N12_*
```
