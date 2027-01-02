# 36. S6G: a troca de feixe ajuda, com o canal corrigido?

Registrado em 2027-01-01, antes de qualquer execução da campanha.

**Por que esta campanha.** No [pré-registro 35](35_s6g_troca_de_feixe.md), trocar o feixe piorou o sinal dos UEs que andam em 4,6 dB. A causa estava no simulador: o canal não acompanhava o UE ([achado 128](../07_certificacao_e_achados.md)), e a medida de feixe errava sem visada ([achado 129](../07_certificacao_e_achados.md)). Os patches 0014 e 0015 corrigem os dois. Aquela campanha, portanto, não respondeu à pergunta.

**Pergunta.** Com a RDL decidindo e o canal acompanhando o UE, trocar o feixe melhora o sinal dos UEs que andam e o atendimento da rede?

## O que já se viu

Nada disto entra na comparação:

- **Teste sem o RIC** ([08](../08_malha_fechada.md) §4.4): com os dois patches, trocar o feixe deu +10,2 dB de SINR nos instantes em que os feixes diferem, em cinco sementes. A regra da Beamformer rodou dentro do simulador, sem as outras xApps e sem a RDL.
- **Validação no RIC real:** semente 34100, 15 s, `N12`. O SINR subiu em 7 das 8 trocas, +6,5 dB em média. Não houve braço sem a troca, e o UE andava.
- **Pré-registro 35:** nas 5 sementes, a prioridade estática (`B2`) teria escolhido outros pedidos em alguma janela. Com o canal corrigido, isso pode mudar.

## Desenho

| Item | Valor |
| :-- | :-- |
| Cenário | S6G: 4 células, 30 UEs (6 andam a 5 m/s), 30 s, janela de 0,2 s, canal refeito a cada 100 ms |
| xApps | as seis do S6 (`S6Gx06`), nos dois braços |
| RDL | RDL-N1 e RDL-N2 (`N12`), nos dois braços |
| Sementes | 36001 a 36005, nunca usadas |
| Execuções | 10: os dois braços em cada semente, alternando quem começa |
| Validação antes | semente 36000, braço fixo, 30 s, fora da comparação |
| Caminho | NORI v3.00 com os patches 0012 a 0015, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Onde | no notebook |
| Duração prevista | cerca de 13 h com a validação: 15 s simulados levaram 36 min |

| Braço | Prefixo | `bf_beam_margin_db` | O que a Beamformer faz |
| :-- | :-- | --: | :-- |
| troca | `pr36t` | 3 | pede outro feixe quando ele chega ao UE com 3 dB a mais por 0,4 s |
| fixo | `pr36f` | 1000 | lê o KPM e nunca pede; o UE fica no feixe que recebeu no acesso ou no handover |

Do pré-registro 35 só mudam o canal, a medida de feixe e as sementes. A Beamformer continua implantada no braço fixo pelo mesmo motivo: tirá-la mudaria o número de assinaturas e os sorteios do simulador.

## Medidas, hipóteses e critério

As medidas e as margens são as do pré-registro 35:

- **SINR dos UEs que andam:** o do KPM, por UE e por janela, do segundo 2 ao fim, nos instantes medidos nos dois braços. SINR 0 é falta de medida e fica fora. O valor da semente é a média das diferenças, troca menos fixo.
- **Satisfação e reversões:** as do [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md), sem o feixe nas reversões.
- **Veredito do SINR:** "melhor" se a média das cinco sementes passar de +1 dB e nenhuma ficar abaixo de −1 dB; "pior", o contrário; "misto", se houver semente além de 1 dB para cada lado; "igual", nos outros casos.

| | Hipótese | Confirmada se | Refutada se |
| :-: | :-- | :-- | :-- |
| H36.1 | os UEs que andam têm sinal melhor com a troca | SINR "melhor" | qualquer outro veredito |
| H36.2 | a rede atende melhor com a troca | satisfação "melhor" | qualquer outro veredito |
| H36.3 | a RDL decide diferente da prioridade estática | em 3 ou mais das 5 execuções do braço troca, o `B2` escolheria outros pedidos em alguma janela | em 2 ou menos |

**Controle do método.** As três hipóteses só valem se cada execução do braço troca tiver pelo menos uma troca de feixe confirmada pela gNB.

**Decisão,** pela primeira linha que valer:

| Condição | Conclusão |
| :-- | :-- |
| falta execução válida, ou o controle falhou | sem resposta |
| H36.1 refutada, ou satisfação "pior" | rever a regra da Beamformer antes de outra campanha com feixes |
| H36.3 confirmada | propor a campanha da RDL contra a prioridade estática no S6G |
| H36.3 refutada | a Beamformer fica como está, e o S6G precisa de outro desenho para comparar regras |

**Informado, sem decidir nada:**
- **mesmo canal nos dois braços:** fração das amostras em que a diferença entre os braços é a mesma em todos os feixes medidos, com tolerância de 0,1 dB. A potência da célula não altera essa conta;
- **ganho prometido e ganho obtido:** o da medida de feixe e o do SINR, quando os feixes diferem;
- efeito de cada troca no segundo seguinte, e quantas pioraram;
- trocas que devolvem o UE ao feixe anterior em até 5 s;
- vazão, atraso, reversões, tempo de decisão e comandos por parâmetro;
- instante da primeira troca e da primeira diferença de tráfego entre os braços.

A conta está em `scripts/closed_loop/comparar_pr36.py`, com testes, escrita antes das execuções. Ela usa a do pré-registro 35 e recusa a execução sem os patches 0014 e 0015, com o canal refeito em outro período, com margem da Beamformer diferente da do braço ou com pedido de feixe no braço fixo.

## O que se espera

- **H36.1:** confirmada. No pré-registro 35, os feixes dos dois braços diferiram em perto de 40 % das amostras dos UEs que andam. Com os 10 dB do teste sem o RIC, a média ficaria em torno de +4 dB.
- **H36.2:** refutada, por "igual" ou "misto". Só 6 dos 30 UEs andam.
- **H36.3:** confirmada, como no pré-registro 35.
- **Decisão provável:** propor a campanha da RDL contra a prioridade estática no S6G.

## Limites conhecidos antes de rodar

- **A medida de feixe é ideal,** sem ruído nem interferência. Numa rede real, o ganho tende a ser menor.
- **O braço fixo não é uma rede sem gerência de feixes.** Uma gNB real também troca o feixe sozinha. O que se mede é a troca pedida pelo RIC contra nenhuma troca.
- **O canal pode diferir entre os braços.** O patch 0014 não cria no início os canais entre UEs. Se um deles nascer depois da primeira diferença de tráfego, os sorteios seguintes mudam. Isso aumenta o ruído da comparação, sem favorecer um braço, e a conferência do canal mostra se aconteceu.
- **Um feixe por vez em cada portadora.** O NORI não simula feixes simultâneos.
- **As políticas A1 chegam no tempo do relógio,** e não no da simulação.
- **O feixe muda a rede, e as outras xApps reagem.** A diferença medida inclui a reação da CCO.
- **Cinco sementes** mostram efeito grande; um ganho perto da margem pode ficar sem conclusão clara.
- **Esta campanha não se compara com a do pré-registro 35** nem com o S6, o S6E e o S6F: o canal ou a antena é outro.
- **O defeito do 5G-LENA na reconexão** (pré-registro 34) existe neste simulador. A execução continua valendo, e o caso é relatado.

## Regras de execução

- **Validação:** precisa ser válida, sem nenhum pedido de feixe, com a margem 1000 gravada pela Beamformer e o canal refeito a cada 100 ms. Satisfação e SINR dela não são abertos. Sem isso, a campanha não começa.
- **Mesmo programa do começo ao fim:** um commit da Fase 1, um da Fase 2 e uma compilação do NORI, anotados abaixo.
- **Execução inválida:** repetida uma vez, com a mesma semente. Se uma execução gastar as duas tentativas, a campanha para.
- **Causa externa não gasta tentativa:** queda de energia, desligamento da máquina ou do WSL e bancada fora de ordem, com no máximo uma janela decidida no último caso. A causa é anotada antes de repetir. São no máximo três repetições por execução.
- **Disco:** nenhuma execução começa com menos de 4 GB livres no `C:`, sem arredondar.
- **Análise:** uma vez, com a campanha encerrada.

## Registro antes da comparação

| Item | Valor |
| :-- | :-- |
| Commit da Fase 1 | `ffac72eef3c3a493e6cf63153abf2780c5e8b486` |
| Commit da Fase 2 | `af0a17e65a01c8f4ef6611292dff7d132eb206c5` |
| NORI | v3.00 com os patches 0002, 0003, 0005 a 0010 e 0012 a 0015; começo do sha256 da biblioteca `76bc5ef27e5db22a` e do programa `14ebd2e41ac520d7` |
| Validação | `pr36f_S6Gx06_N12_seed36000`, válida na primeira tentativa em 2027-01-01: 149 janelas, nenhum pedido de feixe, código de saída 0, 3597 s; satisfação e SINR não foram abertas |
| Emendas | nenhuma |
| Interrupções e tentativas sem valor | nenhuma |

## Resultado (2027-01-02)

**As 10 execuções são válidas, todas na primeira tentativa. Com o canal corrigido, a troca de feixe melhorou o sinal dos UEs que andam em 4,1 dB, na média das cinco sementes. A satisfação da rede ficou igual.** O controle do método passou: cada execução do braço troca teve de 10 a 19 trocas confirmadas pela gNB.

| | Hipótese | Resultado |
| :-: | :-- | :-- |
| H36.1 | os UEs que andam têm sinal melhor com a troca | **confirmada:** SINR "melhor" |
| H36.2 | a rede atende melhor com a troca | **refutada:** satisfação "igual" |
| H36.3 | a RDL decide diferente da prioridade estática | **confirmada** nas 5 execuções |

**Decisão, pela terceira linha da tabela:** propor a campanha da RDL contra a prioridade estática no S6G.

| Diferença, troca menos fixo | 36001 | 36002 | 36003 | 36004 | 36005 | Média | IC de 95 % | Veredito |
| :-- | --: | --: | --: | --: | --: | --: | :-: | :-- |
| SINR dos UEs que andam (dB) | +5,0 | +3,3 | +2,6 | +5,4 | +4,2 | +4,1 | +2,7 a +5,5 | melhor |
| Satisfação | +0,005 | −0,002 | +0,012 | +0,012 | +0,007 | +0,007 | −0,001 a +0,014 | igual |
| Reversões | 0 | +1 | +1 | 0 | 0 | +0,4 | −0,3 a +1,1 | igual |

Médias das cinco execuções de cada braço, só informadas:

| Medida | Troca | Fixo |
| :-- | --: | --: |
| Satisfação | 0,756 | 0,750 |
| Vazão total (Mb/s) | 261 | 256 |
| Atraso da URLLC (ms) | 6,7 | 6,7 |
| Atraso da eMBB (ms) | 6,9 | 6,9 |

- **Mesmo canal nos dois braços:** em 100 % das 20017 amostras comparáveis. A diferença de sinal não vem de outro sorteio do canal.
- **Ganho prometido e ganho obtido:** quando os feixes diferiam, na mesma célula, a medida de feixe prometia +9,9 dB, e o SINR subiu 8,0 dB (2025 amostras). No pré-registro 35, com o canal parado, a promessa era +16,7 dB, e o SINR caiu 10,0 dB.
- **Efeito de cada troca:** 21 das 76 pioraram o SINR no segundo seguinte. A média foi +5,0 dB e a mediana, +5,2 dB.
- **Volta ao feixe anterior em até 5 s:** nenhuma.
- **Comandos inseguros na captura:** nenhum.
- **Tempo de decisão, mediana por execução:** de 4,3 a 5,5 ms com a troca e de 3,8 a 10,4 ms sem ela.
- **RDL e prioridade estática:** no braço troca, a primeira janela diferente veio entre 3,4 e 17,4 s.
- **Os braços já diferiam antes do primeiro feixe trocado em 3 das 5 sementes.** A primeira diferença de tráfego veio de 0,4 a 1,6 s antes da primeira troca. Os outros pedidos das xApps eram iguais até então, e a causa não foi achada. O mesmo aconteceu no pré-registro 35.
- **Defeito do 5G-LENA na reconexão:** não apareceu. Nenhum UE parou de receber dados logo depois de um handover.

**O que isso permite concluir:**
- A regra da Beamformer funciona: com o canal acompanhando o UE, o feixe que ela pede chega mais forte. A piora do pré-registro 35 vinha do simulador.
- O ganho de sinal de 6 dos 30 UEs não bastou para mudar a satisfação da rede, pelas margens registradas.
- A campanha não compara a RDL com outra regra. Ela mostra que, no S6G, as duas regras escolheriam pedidos diferentes, e por isso a comparação cabe.

### O que se esperava e o que veio

- **H36.1:** esperava-se confirmada, com média perto de +4 dB, e foi o que veio.
- **H36.2:** esperava-se refutada por "igual" ou "misto", e veio "igual".
- **H36.3:** esperava-se confirmada, e foi.

## Execução

```bash
python scripts/closed_loop/comparar_pr36.py --plano      # as 10, na ordem: <prefixo> <cenário> <braço> <semente>
# xApps do braço fixo; no braço troca, o mesmo comando sem o último argumento
python scripts/closed_loop/valores_ric.py S6Gx06 xapps beamformer.bf_beam_margin_db=1000 > valores-xapps.yaml
bash scripts/deploy_xapps.sh -f valores-xapps.yaml
bash scripts/run_nori3.sh S6Gx06 N12 <semente> pr36f     # uma execução
python scripts/closed_loop/comparar_pr36.py --json resultado.json experiments/runs/pr36?_S6Gx06_N12_*
```
