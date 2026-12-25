# 06 — Metodologia e resultados

Resultados do projeto **no RIC real, com xApps em execução**. As seções mantêm a numeração anterior.

## Dados fora do repositório

Em 2026-12-23, por decisão do autor, saíram do GitHub as execuções sem o RIC real (malha aberta e malha nativa) e as execuções no RIC real com propostas do catálogo. Saíram junto os relatórios, os certificados e os pré-registros 01 a 11.

| Ficou | Motivo |
| :-- | :-- |
| `aq_*` em `experiments/runs/` e `experiments/training/` | dados de treino da RDL-N2; não são resultado |
| `nori_S8_*_xapps_*` | xApps reais no RIC real |
| pré-registros 13 a 19 e os resultados deles no RIC real | §5.10 e §5.11 |

Descrição: o que ficou e por quê. A cópia completa está com o autor, fora do GitHub, com a lista dos arquivos. O histórico do git também os conserva, até o commit `3cb827fe`.

- **Onde outro documento cita um número dessas execuções,** ele vale como registro do que motivou uma correção, não como evidência conferível aqui.
- **Gates:** G0, G1, G3, G4 e G5 voltaram a pendentes ([07 §3](07_certificacao_e_achados.md#3-gates-de-evidência)).
- **Testes que refazem essas execuções** só rodam com a cópia, indicada em `RDL_ARQUIVO_LOCAL`; sem ela, são pulados com o motivo.

## 5. Resultados com E2 real (bancada NORI)

Comandos em [04](04_instalacao_e_operacao.md) e [05](05_observabilidade_e_campanhas.md); pré-registros em [preregistros/](preregistros/README.md). As seções 5.1 a 5.9 saíram do repositório.

### 5.10 RDL-N1 contra B0, B1 e B2 no RIC real (2026-12-18 a 2026-12-20)

Campanha do [pré-registro 17](preregistros/17_rdl_n1_b0_b3_ric_real.md): 8 cenários × 4 braços × 5 sementes, 160 execuções válidas no NORI v3.00, em malha fechada.

- **Segurança (S7):** nenhum comando inseguro chegou à RAN com a RDL-N1; com cada uma das outras regras, 25.
- **Célula saturada (S8):** a RDL-N1 atende pior que a prioridade fixa: 0,355 contra 0,482.
- **Estabilidade (S6):** a RDL-N1 não reduziu as reversões, e a satisfação foi pior (0,667 contra 0,718).
- **Outros:** pior no S1, por pouco; melhor no S3, por causa de uma semente; igual em S0, S2 e S5.
- **Registro:** as 979 propostas à RDL-N1 têm destino e motivo.

**O que foi confirmado e o que foi refutado.** A campanha rodou no cluster "casa", no commit `b1e99a1b`, sementes 18301 a 18305.

| Hipótese ou medida | Resultado | Números | Causa registrada |
| :-- | :-- | :-- | :-- |
| H17.1: a RDL-N1 impede comandos inseguros (S7) | **confirmada** | 0 comandos inseguros, contra 25 em cada braço simples | Safety Guard (26 recusas) e quarentena por A1 (19) |
| H17.2: a RDL-N1 atende pior com a célula saturada (S8) | **confirmada, contra a RDL-N1** | −0,126 de satisfação; URLLC com 79,8 Mb/s, contra 143,0 | o termo de vazão do TVS favorece o teto alto |
| H17.3: a RDL-N1 causa menos reversões (S6) | **refutada** | 42 reversões, contra 32; o sentido muda com a semente | a xApp recusada pede de novo: 688 propostas, contra 248 |
| Satisfação no S6 (exploratória) | pior | −0,051, com perda nas cinco sementes | a mesma; a causa não foi isolada |
| Satisfação no S1 (exploratória) | pior, frágil | −0,022; o IC de 95 % inclui zero | a trava de 1 s segura a volta da potência, em duas sementes |
| Satisfação no S3 (exploratória) | melhor, frágil | +0,033 contra B0; o IC de 95 % inclui zero | uma semente; não é vantagem demonstrada |
| S0, S2 e S5 | iguais | dentro da margem de 0,02 | quase sem disputa |
| Registro | completo | 979 de 979 propostas com destino e motivo | — |

Descrição: resultado de cada hipótese e das medidas sem hipótese. Diferenças são do B3 contra o B2, salvo indicação.

**Como ler junto com as outras campanhas:**

- **Tempo de decisão: 2,3 ms** (mediana do B3, só com as janelas que têm proposta). Um valor de 0,5 ms citado antes incluía janelas sem proposta e não deve ser usado.
- **S1 a S3 da bancada local não se somam a estes.** Rodaram em outro commit (`b33c1922`), sem as correções dos achados 107 e 108.
- **O S6E, com 6 a 12 xApps, perde urgência.** O S6 já mostra muitos conflitos, e repetir a mesma regra em escala maior tende a repetir a perda. A campanha rodou mesmo assim, e com 8 e 10 xApps a perda ficou dentro da margem (§5.12).

**Ordem das próximas campanhas, por importância** (definida em 2026-12-23):

| Ordem | Campanha | Pergunta | Situação |
| --: | :-- | :-- | :-- |
| 1 | [Pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md), parte A: B3 contra B3C, 70 execuções no ns-3 | conhecer a vizinhança melhora a rede, e a que custo em atraso? (H14.2 e H14.3) | concluída em 2026-12-23; malha aberta, sem o RIC real: dados e resultado fora do repositório |
| 2 | [Pré-registro 18](preregistros/18_correcoes_rdl_n1.md): correção do termo de vazão e da trava de 1 s, 135 execuções no RIC real | as causas das perdas no S8 e no S1 são essas? (H18.1 a H18.3) | registrado, com o código pronto; a validação roda depois da 1, e a comparação, depois da 3 |
| 3 | Pré-registro 13, parte B: malha fechada no RIC real, 30 execuções em G2, S13 e S11 | com xApps em execução, as regras entre células não pioram a rede? (H14.4) | antecipada em 2026-12-23, a pedido do autor; pilha fixada na emenda 2; o S15 ficou fora |
| 4 | B3L: dependências entre parâmetro e KPI aprendidas dos registros | medir por fatia e por usuário, com o sentido do efeito, revela dependências que a média da célula esconde? | primeiro a análise das execuções que já existem, com o critério escrito antes; campanha só se alguma dependência passar |
| 5 | [Pré-registro 19](preregistros/19_s6e_escala_b2_b3.md): S6E com 6 a 12 xApps, B2 contra B3, 40 execuções no RIC real | a perda sob muitos conflitos cresce com a escala? (H19.1 a H19.3) | parte do notebook (8 e 10 xApps) concluída em 2026-12-24: H19.1 refutada nos dois ([§5.12](#512-s6e-com-8-e-10-xapps-rdl-n1-contra-a-prioridade-fixa-2026-12-24)); 6 e 12 concluídos em 2026-12-25: com 12 xApps a RDL-N1 é melhor (+0,089), H19.3 confirmada e H19.2 sem resposta |
| 6 | Coleta N12X, treino e variações da RDL-N2 | Fase 2 | depois das anteriores |
| 7 | Certificação dos gates G0, G1, G3 e G4 no NORI v3.00, com xApps reais | a cadeia KPM, decisão, RIC Control, ACK e efeito na RAN se confirma na pilha em uso? | agendada em 2026-12-23; falta escrever o pré-registro e portar a regra de efeito do G4 |
| 8 | Certificação do gate G5: B0 a B3 com pelo menos 30 sementes pareadas, no RIC real | há réplicas bastantes para comparar os braços? | agendada em 2026-12-23, depois da 7; falta o pré-registro (cenário e sementes) |

Descrição: ordem de execução no servidor remoto. O notebook segue a ordem 5, 4 e 6, definida pelo autor em 2026-12-23. O resultado publicado do pré-registro 17 não muda com nenhuma delas. As campanhas 7 e 8 rodam no servidor remoto.

O ganho demonstrado é de segurança e de registro, e não de desempenho da rede. Causas, limites e evidência: [relatório técnico](../reports/avaliacao/relatorio_tecnico_rdl_n1_pr17_20261223.md).

### 5.11 Validação do S6E com 6 a 12 xApps no notebook (2026-12-23)

Quatro execuções no RIC real, uma por degrau, no braço N12X (coleta com exploração, ε = 0,5). Verificam se o S6E cabe no WSL de 5 GB. Não são resultado de desempenho nem entram no treino. Código: Fase 1 em `db981595` e Fase 2 em `a9498f5`.

| Medida | `S6Ex06` | `S6Ex08` | `S6Ex10` | `S6Ex12` |
| :-- | --: | --: | --: | --: |
| Semente | 9990 | 9991 | 9992 | 9993 |
| Janelas decididas | 149 | 149 | 149 | 149 |
| Tempo (min) | 41 | 45 | 55 | 54 |
| Menor memória livre (MB) | 1744 | 1635 | 1519 | 1403 |
| Propostas | 67 | 113 | 77 | 257 |
| Janelas com proposta | 18 | 61 | 29 | 146 |
| Decisões sorteadas | 54 | 94 | 55 | 55 |

- **Resultado:** as quatro são válidas, sem problema na conferência. Os quatro degraus cabem nesta máquina.
- **xApps sem proposta:** Load Balancer, Traffic Steering derivada e MRO não propuseram nada em nenhum degrau de que participaram. A causa não foi investigada.
- **qSlice com 12 xApps:** fez 149 das 257 propostas. A causa também não foi investigada.
- **Limites:** há uma execução por degrau e a semente muda junto, então a tabela não separa o efeito do número de xApps do efeito da semente. O NORI usado tem os patches do `db981595` e o `0008`; falta comparar com o programa compilado no servidor remoto antes de juntar dados das duas máquinas.
- **Tentativa anulada:** a primeira execução com 6 xApps parou no início, porque o NORI tinha sido compilado com um `0006` anterior à divisão inicial por fatia do S6E. O NORI foi recompilado. O `--validar` não examina essa divisão e havia aceitado o cenário.

### 5.12 S6E com 8 e 10 xApps: RDL-N1 contra a prioridade fixa (2026-12-24)

Parte do notebook do [pré-registro 19](preregistros/19_s6e_escala_b2_b3.md): 20 execuções válidas no RIC real, commit `3cb827fe`, sementes 19101 a 19105.

| xApps | Satisfação `B2` | Satisfação `B3` | Veredito | Reversões `B2` | Reversões `B3` | Veredito |
| --: | --: | --: | :-- | --: | --: | :-- |
| 8 | 0,699 | 0,690 | igual (−0,009) | 3,4 | 1,0 | misto (−2,4) |
| 10 | 0,696 | 0,689 | igual (−0,007) | 6,4 | 0,8 | melhor (−5,6) |

Descrição: médias de cinco sementes. A diferença é `B3` menos `B2`; a margem é de 0,02 na satisfação e de 1 nas reversões.

- **A perda prevista não apareceu (H19.1 refutada nos dois degraus).** A RDL-N1 fica um pouco abaixo, dentro da margem.
- **Não cresceu de 8 para 10 xApps.** Se cresce de 6 para 12 (H19.2) depende do servidor remoto.
- **As reversões caíram, mas a medida é instável:** com a mesma semente, o `B2` variou até 15 entre tentativas.
- **Nenhum comando inseguro** nos dois braços: estes degraus não têm xApp que peça fora dos limites.

**Com 6 e 12 xApps (2026-12-25, servidor remoto, 20 execuções válidas):**

| xApps | Satisfação `B2` | Satisfação `B3` | Veredito | Reversões `B2` | Reversões `B3` | Veredito |
| --: | --: | --: | :-- | --: | --: | :-- |
| 6 | 0,697 | 0,695 | igual (−0,002) | 5,2 | 1,2 | melhor (−4,0) |
| 12 | 0,654 | 0,743 | melhor (+0,089) | 42,4 | 0,4 | melhor (−42,0) |

Descrição: médias de cinco sementes, com as mesmas margens.

![Satisfação e reversões do S6E por degrau](figures/04_grafo_conhecimento/pr19_resultados.png)

Descrição: médias de cinco sementes, de 6 a 12 xApps. A marca é o veredito da RDL-N1 contra a prioridade fixa.

- **A perda não cresce com a escala.** De 6 a 10 xApps, os dois empatam em satisfação. Com 12, a RDL-N1 é melhor nas cinco sementes.
- **Segurança (H19.3 confirmada):** a RDL-N1 recusou os 75 pedidos da xApp invasora, que só existe com 12. A prioridade fixa aceitou todos, e 26 comandos inseguros chegaram à rede.
- **Limite:** com 12 xApps entram a invasora e a RANSlicer juntas; o ganho não foi separado entre as duas. A H19.2 fica sem resposta até a execução comum do notebook ser publicada.

## 6. Malha fechada

As propostas vêm das xApps em execução, que leem o KPM a cada janela, e não do catálogo. O desenho está em [08](08_malha_fechada.md). Só entram como resultado as execuções no RIC real (§5.10 e seguintes).

## 7. Achados sobre a RDL-N1

1. **Veto por associação (corrigido).** No S7, uma proposta insegura fazia a validação rejeitar também a ação legítima do mesmo conflito. Correção: Safety Guard por proposta, antes da arbitragem.
2. **Conflitos entre células não eram detectados (corrigido em 2026-11-10, achado 52).** As regras de `src/core/inter_cell.py` serão avaliadas no RIC real pela parte B do [pré-registro 13](preregistros/13_ablacao_conhecimento_rdl_n1.md).
3. **Efeitos de rede que não vêm da arbitragem.** No S7, a melhora de atraso após uma restrição de PRB vem da redução de interferência. Antes de atribuir um efeito à decisão, compare com um controle.

## 8. Ameaças à validade

- **Poucas sementes:** cinco por braço, na campanha da §5.10. O gate G5 exige 30, com E2 real.
- **Pseudorreplicação (achado 70 de `docs/07`):** onde a semente não muda topologia nem tráfego, as repetições não são réplicas independentes. Cada pré-registro deve definir a unidade de replicação.
- **Critério "4 de 5":** é heurístico. Num teste de sinais com p = 0,5, 4 ou 5 acertos em 5 ocorrem ao acaso com probabilidade 6/32.
- **RAN simulada:** o E2 e o RIC são reais; o rádio é modelo (ns-3 e 5G-LENA).
- **Viés de desenho:** o mesmo autor escreve os cenários, as hipóteses, os braços e a xApp. Falta a reprodução independente (G6).
- **Pesos do TVS e do EEVS:** fixos, sem calibração por experimento.
