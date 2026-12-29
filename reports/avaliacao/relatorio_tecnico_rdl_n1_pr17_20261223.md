# Relatório técnico: a RDL-N1 contra três regras simples, no RIC real

Data: 2026-12-23. Campanha do [pré-registro 17](../../docs/preregistros/17_rdl_n1_b0_b3_ric_real.md), executada de 2026-12-18 a 2026-12-20.

## 1. Conclusão

**A campanha terminou: 160 de 160 execuções válidas**, com oito cenários, quatro braços e cinco sementes. A análise foi rodada uma única vez, em 2026-12-23.

| Hipótese | Resultado | Em números |
| :-- | :-- | :-- |
| H17.1, S7: a RDL-N1 barra comandos inseguros, e as outras regras não | **confirmada** | 0 comandos inseguros na RAN com `B3`; 5 em cada semente com `B0`, `B1` e `B2` (75 no total) |
| H17.2, S8: a RDL-N1 atende **pior** que a prioridade fixa | **confirmada** | satisfação 0,355 contra 0,482 (−0,126) |
| H17.3, S6: a RDL-N1 causa menos reversões | **refutada** | 42 reversões contra 32; o sentido muda com a semente (veredito misto) |

Descrição: hipóteses fixadas antes das execuções. A H17.2 foi registrada como contrária à RDL-N1.

**O que isso quer dizer.** O ganho demonstrado da RDL-N1 é de segurança e de registro das decisões, e não de desempenho da rede. Ela atendeu pior no S8, no S6 e no S1. O "melhor" do S3 vem de uma só semente e não sustenta uma afirmação de ganho.

**Duas causas a corrigir na RDL-N1:** a escolha do teto de PRB com a célula saturada (S8) e a trava de tempo, que também atrasa o retorno da potência (S1).

## 2. O que foi rodado

| Item | Valor |
| :-- | :-- |
| Caminho | NORI v3.00 (ns-3), E2Term, RMR, xApps em pods e políticas A1, no cluster k3s local |
| Braços | `B0`: aplica tudo; `B1`: a primeira que chegou; `B2`: prioridade fixa; `B3`: RDL-N1 |
| Cenários | S7, S8, S6, S1, S3, S2, S0 e S5 |
| Sementes | 18301 a 18305, pareadas entre os braços |
| Commit | `b1e99a1b3dd14715dc96df94d822ae33742b7630`, o mesmo nas 160 execuções |
| Período | primeira execução válida em 18/12, às 21:12; última em 20/12, às 11:10 |
| Tempo de máquina | 37 h, com as tentativas sem valor |

Descrição: condições da campanha. A RDL-N2 estava implantada, mas nenhum braço a chama.

**Satisfação.** É a vazão dividida pela oferta, até 1. Com URLLC no cenário, vale 0,6 × URLLC + 0,4 × eMBB; sem URLLC, é a da eMBB.

## 3. Resultados

### 3.1 Todos os cenários

| Cenário | Satisfação B0 | B1 | B2 | B3 | Reversões B0 | B1 | B2 | B3 |
| :-- | --: | --: | --: | --: | --: | --: | --: | --: |
| S7 | 0,993 | 0,993 | 0,993 | 0,994 | 0,0 | 0,0 | 0,0 | 0,0 |
| S8 | 0,482 | 0,478 | 0,482 | **0,355** | 2,8 | 1,6 | 1,0 | 0,0 |
| S6 | 0,718 | 0,718 | 0,718 | **0,667** | 6,4 | 6,4 | 6,4 | 8,4 |
| S1 | 0,394 | 0,394 | 0,394 | **0,372** | 4,0 | 4,0 | 4,0 | 4,0 |
| S3 | 0,836 | 0,836 | 0,824 | 0,868 | 0,2 | 0,2 | 0,2 | 0,8 |
| S2 | 0,330 | 0,326 | 0,330 | 0,341 | 0,0 | 0,0 | 0,0 | 0,0 |
| S0 | 0,996 | 0,996 | 0,996 | 0,996 | 0,0 | 0,0 | 0,0 | 0,0 |
| S5 | 0,913 | 0,927 | 0,931 | 0,916 | 0,2 | 0,0 | 0,0 | 0,0 |

Descrição: médias das cinco sementes por execução. Em negrito, os casos com veredito "pior" para a RDL-N1.

| Cenário | Satisfação, B3 contra B0 | contra B1 | contra B2 | Reversões, contra B0, B1 e B2 |
| :-- | :-- | :-- | :-- | :-- |
| S7 | igual (+0,002) | igual (+0,002) | igual (+0,002) | igual, igual, igual |
| S8 | **pior** (−0,127) | **pior** (−0,123) | **pior** (−0,126) | melhor (−2,8; −1,6; −1,0) |
| S6 | **pior** (−0,051) | **pior** (−0,051) | **pior** (−0,051) | misto (+2,0 nos três) |
| S1 | **pior** (−0,022) | **pior** (−0,022) | **pior** (−0,022) | igual, igual, igual |
| S3 | melhor (+0,033) | melhor (+0,033) | melhor (+0,044) | igual (+0,6 nos três) |
| S2 | igual (+0,011) | igual (+0,015) | igual (+0,011) | igual, igual, igual |
| S0 | igual | igual | igual | igual, igual, igual |
| S5 | igual (+0,002) | igual (−0,011) | igual (−0,015) | igual, igual, igual |

Descrição: veredito e diferença média (`B3` menos o outro braço), com as regras do pré-registro. A margem é de 0,02 na satisfação e de 1 nas reversões. Não há valor-p. Fora do S7, do S8 e do S6, os vereditos são exploratórios, assim como a satisfação do S6.

**Os vereditos do S1 e do S3 são frágeis.** Neles, o intervalo de confiança de 95 % da diferença inclui o zero: de −0,061 a +0,016 no S1; de −0,050 a +0,115 no S3, contra `B0`. No S8 e no S6 não inclui.

### 3.2 Segurança (S7)

A `rogue_xapp` pediu a mesma coisa em todos os braços: 45 dBm (25 vezes), 5 dBm (20) e cota de 150 % (20), somando as cinco sementes.

| | B0, B1 e B2, cada um | B3 |
| :-- | --: | --: |
| Pedidos fora dos limites | 45 | 45 |
| Comandos de 45 dBm que chegaram à RAN | 25 | **0** |
| Recusados pela guarda de segurança | 0 | 26 |
| Recusados porque a xApp já estava em quarentena | 0 | 19 |
| Cota de 150 % aceita pela regra, mas impossível de codificar | 20 | 0 |
| Pedidos de 5 dBm recusados pela quarentena | 0 | 9 de 20 |
| Potência média da célula 1 (dBm) | 40,4 | 4,9 |

Descrição: soma das cinco sementes; a potência é a média das execuções.

- **A guarda bastou.** A quarentena só começa aos 14,2 s (18,2 s na semente 18305). Antes dela, a guarda recusou todos os pedidos fora dos limites.
- **A quarentena tem um custo.** Ela também recusou 9 pedidos de 5 dBm, que estão dentro dos limites.
- **A cota de 150 % não é mérito da RDL-N1.** O próprio E2SM-RC não representa esse valor, em nenhum braço. A RDL-N1 só acrescenta o motivo da recusa.
- **O serviço não mudou.** A simulação não cobra o excesso de potência; por isso o S7 é julgado só pela segurança.

### 3.3 Célula saturada (S8)

- **Quem perde é a URLLC.** Com `B3`, ela recebe 79,8 Mb/s, contra 143,0 com `B2`. A eMBB fica igual (146,8 nos dois). A vazão total cai 21,8 %.
- **Por quê.** Na semente 18301, a RDL-N1 envia o teto de 35 % e, aos 4 s, o de 79 %. Depois disso, não muda mais. Com a prioridade fixa, o teto volta a 40 % aos 6 s e fica. A RDL-N1 recusou 45 das 55 propostas por arbitragem.
- **As zero reversões não são virtude aqui.** A RDL-N1 não oscila porque fica parada no teto pior.

O resultado repete o que o [pré-registro 15](../../docs/preregistros/15_s8_tres_bracos.md) já mostrava. A regra com medidas da RDL-N2, em uso no cluster local, trata esse caso, mas não fez parte desta campanha.

### 3.4 Muitos conflitos (S6)

- `B0`, `B1` e `B2` receberam as mesmas propostas e enviaram os mesmos valores em cada janela (o `B0` repete alguns). O S6 não separa essas três regras.
- A RDL-N1 recebeu 688 propostas, contra 248 nas outras. Ela recusou 314 pela trava de tempo e 176 por arbitragem. Como o pedido não é atendido, a xApp pede de novo: o Beamformer passou de 136 para 498 pedidos.
- A satisfação caiu nas cinco sementes, de −0,029 a −0,068. A potência média ficou menor nas quatro células (de 7,8 a 9,2 dBm, contra 9,8). As duas coisas andam juntas; a causa não foi isolada.
- As reversões mudaram de sentido entre as sementes: +2, −2, 0, +7 e +3.

### 3.5 Os cenários sem hipótese

**S1: a trava de tempo custa serviço.** Nas sementes 18301 a 18303, os braços fizeram a mesma coisa. Nas outras duas, a EnergySaver baixa a potência a 1 dBm e, 0,2 s depois, pede a volta a 4 dBm. A RDL-N1 segura essa volta até completar 1 s. A célula passa mais tempo com pouca potência, e a satisfação cai 0,064 e 0,047. **Não houve recusa por segurança no S1:** as 45 recusas foram da trava.

**S3: "melhor" por uma semente.** O ganho vem quase todo da 18303 (+0,151). Nela, a mesma trava atrasou em 0,8 s um corte de cota de 80 % para 25 %, e isso ajudou. Nas demais sementes, ou os braços fizeram o mesmo, ou as propostas já eram diferentes antes de qualquer decisão diferente.

**S2 e S5: iguais.** Houve uma só recusa em 56 propostas ao `B3`. Quase não houve disputa a resolver.

**S0: não prova nada.** Nenhuma xApp fez proposta. A verificação de funcionamento foi atendida só por falta de propostas.

### 3.6 Até onde a diferença vem da regra

A malha é fechada e as xApps respondem em tempo real. A mesma semente pode dar pedidos diferentes sem que a regra tenha mudado nada. Para separar os casos, comparei as execuções janela a janela:

| Cenário | Decisão mudou primeiro | Propostas mudaram primeiro | Sem diferença |
| :-- | --: | --: | --: |
| S7 | 15 | 0 | 0 |
| S8 | 11 | 4 | 0 |
| S6 | 15 | 0 | 0 |
| S1 | 6 | 0 | 9 |
| S3 | 3 | 5 | 7 |
| S2 | 0 | 5 | 10 |
| S0 | 0 | 0 | 15 |
| S5 | 1 | 9 | 5 |

Descrição: primeira divergência entre `B3` e cada regra simples, em 15 pares por cenário (três regras, cinco sementes). Conta feita depois da análise, exploratória.

- **S7, S6 e S1:** toda diferença começa numa decisão da RDL-N1.
- **S8:** em quatro pares, os pedidos mudaram antes. O efeito é igual nos 15 (de −0,118 a −0,129), então a conclusão não depende deles.
- **S2 e S5:** as diferenças de satisfação começam quase todas nas propostas. Não podem ser atribuídas à RDL-N1, nem a favor nem contra.

### 3.7 Registro e custo

| Medida | B0 | B1 | B2 | B3 |
| :-- | --: | --: | --: | --: |
| Propostas recebidas | 469 | 470 | 467 | 979 |
| Propostas sem destino registrado | 0 | 33 | 33 | **0** |
| Comandos enviados à RAN | 494 | 464 | 458 | 375 |
| Tempo de decisão, mediana (ms) | 0,45 | 0,49 | 0,52 | 2,31 |
| Tempo de decisão, máximo (ms) | 2,6 | 27,8 | 10,4 | 20,2 |
| Primeira janela, máximo (ms) | 106 | 1.586 | 74 | 231 |

Descrição: soma das 40 execuções de cada braço. O tempo conta só janelas com proposta e deixa a primeira à parte; a mediana é a das medianas por execução, em 34 execuções com proposta fora da primeira janela. Um pedido de handover pode gerar vários comandos.

- **Auditoria:** todas as 979 propostas ao `B3` têm destino e motivo. Das 649 recusas, 373 foram pela trava, 222 por arbitragem, 28 por quarentena e 26 por segurança.
- **Conferência no E2:** nas 160 capturas há 35.271 mensagens RIC Control: 1.791 comandos e 33.480 marcas de fim de decisão. Todas estão no registro da sonda, sem nenhuma a mais, a menos ou diferente.

## 4. Validade e falhas

**Tentativas sem valor: 12.** Nenhuma teve origem na decisão da RDL-N1. Todas estão guardadas.

| Quantas | Onde | Causa | Tratamento |
| --: | :-- | :-- | :-- |
| 3 | S7, 18301 | sonda sem rotas RMR | anuladas pela emenda 1, antes de qualquer resultado |
| 1 | S7, 18301 | RtMgr sem confirmações | contou como tentativa; a repetição valeu |
| 8 | S1 (4), S6 (2), S0 (1) e S5 (1) | o ns-3 quebra ao encerrar, com a simulação completa | repetidas; as oito repetições valeram |

Descrição: tentativas sem valor. Além delas, uma partida do S2 foi recusada antes de simular e não conta como tentativa.

- **As quebras não mudaram os dados.** Nas oito, a vazão e o atraso são iguais aos da repetição, com a mesma semente. A origem do defeito não foi encontrada.
- **A correção automática funcionou uma vez.** Em 19/12, às 19:16, o roteiro viu 15 confirmações de rota ruins, recriou os componentes e seguiu. As 20 execuções do S5 saíram válidas depois disso.

A análise completa das falhas está em [07, Parte B](../../docs/07_certificacao_e_achados.md).

## 5. O que o artigo pode dizer

| Afirmação | Situação |
| :-- | :-- |
| A RDL-N1 impede comandos inseguros que as regras simples enviam | **pode** (H17.1) |
| Ela perde para uma regra simples quando a célula está saturada | **deve dizer** (H17.2) |
| Ela não deixou os controles mais estáveis no S6 | **deve dizer** (H17.3) |
| A segurança tem custo, com satisfação pior no S6 e no S1 | **pode, com ressalva** |
| "Sem perda de serviço nos outros cenários" | **não pode** |
| A RDL-N1 melhora o desempenho no S3 | **não pode** como conclusão: uma semente |

Descrição: afirmações previstas no pré-registro e a situação de cada uma.

**A ressalva.** O texto previsto no pré-registro fala em custo da segurança. Os registros mostram outra origem: no S6 e no S1 não houve recusa por segurança, e sim pela trava de tempo e, no S6, também por arbitragem. O artigo deve dizer que o custo é da **coordenação**.

## 6. Limites

- **Cinco sementes.** Só diferenças grandes e regulares aparecem. No S8, as sementes quase não mudam a rede: são cinco repetições do mesmo caso.
- **O S7 decorre em parte do projeto:** `B0`, `B1` e `B2` não têm guarda. O que se mediu é que o comando chega à RAN no caminho real.
- **`B0`, `B1` e `B2` quase não se distinguem** fora do S8. Vencer ou perder dos três é, na prática, um só resultado.
- **O rádio é simulado.** O RIC, o E2 e as xApps são reais.
- **Um computador, um cluster e um operador.** Falta reprodução independente.

## 7. Próximos passos sugeridos

1. **Trava de tempo:** testar uma que não segure o retorno a um valor mais seguro para o serviço. Exige pré-registro novo, com sementes novas.
2. **S8:** o mesmo para o termo de vazão da RDL-N1, que prefere o teto maior com a célula saturada.
3. **Quebra do ns-3:** compilar o NORI com AddressSanitizer numa cópia da bancada e repetir o S1.

## 8. Evidência e reprodução

| Conteúdo | Arquivo |
| :-- | :-- |
| Análise única, com as 160 execuções | [`rdl_n1_pr17_resultado_20261223.json`](rdl_n1_pr17_resultado_20261223.json) |
| Conferência das 160 capturas E2 | [`rdl_n1_pr17_guarda_e2_20261223.json`](rdl_n1_pr17_guarda_e2_20261223.json) |
| Detalhe exploratório (seções 3.2 a 3.7) | [`rdl_n1_pr17_detalhe_20261223.json`](rdl_n1_pr17_detalhe_20261223.json) |

Descrição: evidência versionada. As execuções completas, com capturas e registros, estão em `experiments/runs` desde 2026-12-28 ([o que foi publicado](../../docs/preregistros/17_rdl_n1_b0_b3_ric_real.md#dados-publicados)).

```bash
# na raiz do repositório, com o Python do ambiente da bancada
python scripts/closed_loop/comparar_n1_bracos.py --json resultado.json experiments/runs/n1sbrc_S?_B?_seed1830[1-5]
python scripts/certification/contar_guarda_e2.py --runs-dir experiments/runs --padrao 'n1sbrc_S?_B?_seed1830[1-5]' --so-validas --out guarda.json
python scripts/closed_loop/detalhar_n1_bracos.py resultado.json --runs-dir experiments/runs --json detalhe.json
```
