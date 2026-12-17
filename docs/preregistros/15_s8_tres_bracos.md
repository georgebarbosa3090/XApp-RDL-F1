# 15 — S8 no RIC real com três braços: o ganho vem da informação ou do aprendizado?

Registrado em 2026-12-16, antes da primeira execução. Teste para decidir se a RDL-N2 troca de decisor na disputa de teto de PRB. Não é campanha para publicação.

**Por que este teste.** No ambiente simulado, o modelo novo (Fase 2, docs/05 §8) superou a RDL-N1 com folga e uma regra fixa por pouco. A regra usa as mesmas medidas do modelo, sem aprendizado. Falta saber se isso vale no RIC real.

**Perguntas.**

1. **Informação:** ver a vazão de cada fatia melhora a rede em relação à RDL-N1?
2. **Aprendizado:** o modelo faz melhor que a regra fixa? Se não fizer, não há motivo para usá-lo.

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| xApps | as quatro do pré-registro 14: `qslice`, `embb_throughput`, `isac_radar` e `ranslicer`, com os parâmetros de fábrica |
| Braços | `B3`: só RDL-N1. `N12R`: RDL-N1 e RDL-N2 com a regra fixa. `N12`: RDL-N1 e RDL-N2 com o modelo (sha256 `60e5f053…`) |
| Cargas | `S8`, `S8B` e `S8C` (abaixo) |
| Sementes | 17901 a 17905, pareadas, com a ordem dos braços em rodízio: 45 execuções |
| Validação antes | semente 17900, fora da comparação: `S8B` e `S8C` no braço `N12R` |
| Duração | cerca de 3 horas: as 10 execuções do pré-registro 14 levaram 38 minutos |

`N12R` e `N12` têm o mesmo roteador, o mesmo KPM, as mesmas opções e as mesmas reservas. Muda só quem escolhe. Os três braços rodam com a mesma implantação; o braço é lido no começo de cada execução.

**Cargas.** Uma política que sempre baixasse o teto iria bem no S8. Por isso entram uma carga vizinha e uma em que baixar é errado:

| Carga | eMBB | URLLC | O que testa |
| :-- | :-- | :-- | :-- |
| S8 | 1 UE, 300 Mb/s | 300 Mb/s | o caso do pré-registro 14: baixar para 40 % é o certo |
| S8B | 1 UE, 300 Mb/s | 100 Mb/s | só muda a URLLC: baixar ainda é o certo, mas a falta é menos visível |
| S8C | 3 UEs, 80 Mb/s cada | 60 Mb/s | controle: o certo é recusar os 40 % |

## Medida e critério

**Medida principal,** do segundo 2 ao fim: satisfação ponderada = 0,6 × URLLC + 0,4 × eMBB. A satisfação de cada fatia é a vazão dividida pela oferta, no máximo 1. São os pesos do treino. Junto, sem decidir nada: vazão por fatia e total, segundos em cada teto, número de controles e quem decidiu cada disputa.

**Comparação, por carga:** um braço é melhor que o outro se a diferença tem o mesmo sinal nas cinco sementes e a média passa de 0,02. Senão, são iguais.

| Resultado | Conclusão |
| :-- | :-- |
| O modelo supera a regra e a RDL-N1 em alguma carga, sem perder de nenhuma das duas em nenhuma carga | propor o modelo |
| Senão, a regra supera a RDL-N1 em alguma carga e não perde em nenhuma | propor a regra fixa no lugar do modelo |
| Senão | manter o que está em uso |
| Falta execução válida, ou a RDL-N2 não decidiu nenhuma disputa em alguma execução | sem resposta |

A conta está em `scripts/closed_loop/comparar_s8_bracos.py`, com testes, escrita antes das execuções. Nenhuma conclusão muda o que está em uso: a troca depende do autor.

## O que se espera

Cálculo com o modelo de célula da Fase 2 e os valores medidos no NORI (`experiments/closed_loop/previsao_s8_tres_bracos.json`, na Fase 2):

| Carga | RDL-N1 (`B3`) | Regra fixa (`N12R`) | Modelo (`N12`) | Melhor possível |
| :-- | --: | --: | --: | --: |
| S8 | 0,34 (teto 81 %) | 0,48 (teto 40 %) | 0,48 (teto 40 %) | 0,49 (teto 40 %) |
| S8B | 0,62 (teto 81 %) | 0,78 (teto 40 %) | 0,62 (teto 81 %) | 0,80 (teto 40 %) |
| S8C | 0,99 (teto 65 %) | 0,99 (teto 65 %) | 0,99 (teto 65 %) | 1,00 (teto 80 %) |

Descrição: satisfação ponderada e o teto que fica mais tempo em vigor. É cálculo, não medida.

- **S8:** a regra e o modelo devem ganhar da RDL-N1 e empatar entre si.
- **S8B:** só a regra deve ganhar. O modelo deve manter o teto alto, como a RDL-N1.
- **S8C:** os três devem empatar, recusando os 40 %.

**O resultado mais provável é a conclusão "propor a regra fixa".** As cargas não foram escolhidas para isso. Numa varredura de 108 cargas do S8, a regra superou a RDL-N1 em 14 e o modelo em 11; nenhum dos dois perdeu dela. O modelo não superou a regra em nenhuma e perdeu em 3, entre elas a S8B. Não há carga do S8 em que se espere vantagem do modelo.

**Já conferido fora do cluster:** as dez execuções gravadas do pré-registro 14 passaram pelo mesmo código que roda no pod. Na primeira disputa que chega à RDL-N2, no segundo 6, a regra e o modelo trocam 79 % por 40 % nas dez, e a RDL-N1 mantém.

## Limites conhecidos antes de rodar

- As sementes quase não variam a rede, com UEs parados. As cinco repetem o mesmo caso: servem para ver se o resultado se repete, e não para inferência estatística.
- O S8 tem uma célula e uma família de conflito. O resultado não vale para mobilidade nem para várias células.
- Três UEs eMBB no NORI ainda não foram medidos. A previsão da S8C supõe que, juntos, eles usam mais de 40 % dos PRBs.
- A oferta de cada UE vem do arquivo do cenário. Numa rede real, teria de ser estimada.
- A validação só pode mudar o desenho antes da primeira execução da comparação, por emenda.
- Uma execução inválida é repetida uma vez; a inválida fica guardada e é informada.

## Execução

Em primeiro plano, com a bancada em ordem e sem commits nos clones do WSL até o fim:

```bash
bash cluster-leve/tres_bracos_s8.sh preparar    # implanta a RDL e as quatro xApps; confere os cenários novos
bash cluster-leve/tres_bracos_s8.sh validar     # semente 17900
bash cluster-leve/tres_bracos_s8.sh rodar       # 45 execuções
bash cluster-leve/tres_bracos_s8.sh analisar    # medidas e critério
bash cluster-leve/tres_bracos_s8.sh restaurar   # volta à RDL e às xApps do S5
```

## Emenda 1 (2026-12-16, depois da validação e antes das execuções com as sementes 17901 a 17905)

**Motivo.** A validação com a semente 17900 foi válida nas duas cargas, e a S8B saiu como no cálculo (0,79 contra 0,78). A S8C não serve de controle. Com os três UEs eMBB em direções diferentes da antena, a fatia ficou em 144 Mb/s, mesmo com teto de 82 %, e a URLLC, em 38 dos 60 Mb/s. A previsão supunha que os três UEs somariam vazão, o que estava declarado como limite.

| Teto | eMBB (Mb/s) | URLLC (Mb/s) | Satisfação ponderada |
| --: | --: | --: | --: |
| 35 % | 113 | 60 | 0,79 |
| 82 % | 146 | 36 | 0,60 |

Descrição: segundos 2 e 30 da validação da S8C com a semente 17900 (`raw/rdl_kpi_por_ue.csv`), na disposição antiga. Ali, baixar o teto seria o certo, e a regra fixa manteve 78 a 82 %: ela supõe a mesma eficiência de rádio nas duas fatias.

**Mudança na S8C.** Os três UEs passam para 20, 25 e 30 m, na mesma direção da URLLC, como os UEs do S8. Tráfego, braços, sementes e critério não mudam. Uma segunda validação, com a semente 17910, confere se o teto alto ajuda a eMBB. Se não ajudar, a comparação não começa.

**Carga nova, S8D.** É a disposição antiga da S8C. Ela fica porque a regra fixa foi mal nela: tirá-la depois de ver isso favoreceria a regra. São mais 15 execuções, com as mesmas sementes, rodadas depois das 45. A S8D entra na tabela do critério como as outras cargas. Enquanto ela não rodar, a conclusão é provisória.

## Emenda 2 (2026-12-16, antes das execuções com as sementes 17901 a 17905)

**Motivo.** A segunda validação (semente 17910), com os UEs a 20, 25 e 30 m na mesma direção, também não serviu: com teto de 64 %, a eMBB ficou em 127 Mb/s e a URLLC, em 43. Cada UE num ponto diferente ganha um feixe próprio, e os feixes dividem o tempo da célula. Com quatro feixes, sobra pouco tempo para cada fatia, e subir o teto não ajuda.

**Mudança na S8C.** Os quatro UEs ficam no mesmo ponto, a 20 m, e portanto no mesmo feixe. A terceira validação (semente 17911) confirma o controle:

| Teto | eMBB (Mb/s) | URLLC (Mb/s) |
| --: | --: | --: |
| 35 % | 130 | 60 |
| 56 % | 207 | 60 |
| 64 % | 238 | 60 |

Descrição: última janela de cada teto, em `raw/closed_loop_log.jsonl`. Subir o teto ajuda a eMBB sem tirar da URLLC, então aceitar os 40 % seria um erro. A S8D, os braços, as sementes e o critério não mudam.

**Consequência para a leitura.** No S8 e na S8B, os dois UEs também têm feixes separados. Isso faz parte do cenário do NORI e vale igual para os três braços.

## Resultado (2026-12-17)

**Pelo critério: propor a regra fixa no lugar do modelo.** A regra superou a RDL-N1 no S8, na S8B e na S8C e não perdeu na S8D. O modelo perdeu da regra na S8B, e isso basta para não propô-lo. As 60 execuções foram válidas. O autor adotou a regra fixa em 2026-12-17 (abaixo).

| Carga | RDL-N1 (`B3`) | Regra fixa (`N12R`) | Modelo (`N12`) | Regra contra RDL-N1 | Modelo contra RDL-N1 | Modelo contra regra |
| :-- | --: | --: | --: | :-- | :-- | :-- |
| S8 | 0,35 (147 / 79) | 0,48 (147 / 143) | 0,48 (147 / 142) | melhor (+0,13) | melhor (+0,13) | igual (0,00) |
| S8B | 0,67 (147 / 78) | 0,79 (147 / 98) | 0,67 (147 / 78) | melhor (+0,12) | igual (0,00) | pior (−0,12) |
| S8C | 0,95 (208 / 60) | 0,97 (221 / 60) | 0,97 (221 / 60) | melhor (+0,02) | melhor (+0,02) | igual (0,00) |
| S8D | 0,50 (138 / 27) | 0,55 (123 / 35) | 0,62 (104 / 45) | igual (+0,06) | igual (+0,13) | igual (+0,07) |

Descrição: satisfação ponderada média das cinco sementes e, entre parênteses, vazão da eMBB / da URLLC em Mb/s. Nos vereditos, a diferença média. Fonte: `experiments/s8_tres_bracos/resultado.json`, de `scripts/closed_loop/comparar_s8_bracos.py`.

**1. Informação.** Ver a vazão de cada fatia melhora a rede. No S8, a regra e o modelo trocaram 79 % por 40 %, e a URLLC passou de 79 para mais de 141 Mb/s, sem perda para a eMBB.

**2. Aprendizado.** Não houve vantagem pelo critério. Na S8B, o modelo manteve 79 % e deixou a URLLC com 78 dos 100 Mb/s; a regra baixou para 40 % e chegou a 98.

**A S8D vai no sentido contrário e merece atenção.** Na média, o modelo foi o melhor dos três, mas o critério exige o mesmo sinal nas cinco sementes, e isso não ocorreu:

| Semente | RDL-N1 | Regra fixa | Modelo |
| :-: | --: | --: | --: |
| 17901 | 0,79 (80 %) | 0,78 (80 %) | 0,78 (80 %) |
| 17902 | 0,41 (90 %) | 0,42 (90 %) | 0,55 (40 %) |
| 17903 | 0,38 (90 %) | 0,56 (40 %) | 0,56 (40 %) |
| 17904 | 0,42 (90 %) | 0,42 (90 %) | 0,60 (40 %) |
| 17905 | 0,48 (90 %) | 0,60 (40 %) | 0,62 (40 %) |

Descrição: satisfação ponderada na S8D e, entre parênteses, o teto que ficou mais tempo em vigor.

- Nas sementes 17902 e 17904, a regra manteve 90 % com a URLLC perto de 20 dos 60 Mb/s. O modelo baixou para 40 %, e a URLLC passou de 41.
- Com os UEs em direções diferentes, os feixes dividem o tempo da célula. A conta da regra não considera isso e supõe que a eMBB aproveitaria o teto alto.
- A confiança do modelo nessas duas escolhas foi de 53 e 56 %, perto do mínimo de 50 %.

**Limites.**

- No S8, na S8B e na S8C as sementes quase não variam a rede: são três casos repetidos, e não quinze. A S8D é a única em que elas variam.
- O critério foi aplicado como escrito. Por exigir o mesmo sinal em todas as sementes, ele detecta melhor as diferenças nas cargas que não variam.
- A S8D entrou por emenda, depois da validação e antes das execuções.
- Na S8C, a vantagem sobre a RDL-N1 é de 0,022, pouco acima da margem de 0,02.
- Houve 1 volta à RDL-N1 por estouro do orçamento de 20 ms (S8B, modelo, semente 17903), sem efeito no teto.

## Decisão do autor (2026-12-17)

A regra fixa passa a decidir a disputa de teto de PRB na RDL-N2, no lugar do modelo que estava em uso (`bbbef58d…`). Esse modelo antigo não participou desta comparação. No Helm, o valor é `rdl.familiaA: regra`; `modelo` desfaz a troca.

Daqui em diante, o braço `N12` usa a regra, e o modelo fica no braço `N12M`. Nas execuções deste pré-registro e nas anteriores, `N12` é o modelo: confira `family_a` em `rdl_n2` antes de comparar.

**Conferência no cluster local.** Uma execução do S8 no braço `N12` (semente 17950, commit `5d4c0989` da Fase 1 e `9e9582d` da Fase 2) foi válida. A regra trocou 79 % por 40 % na primeira disputa que chegou à RDL-N2, e a satisfação ponderada foi de 0,48. É só uma verificação de funcionamento.

O caso da S8D, em que a regra não vê que os feixes dividem o tempo da célula, é tratado no [pré-registro 16](16_s8_regra_com_medidas.md).
