# 14 — S8 no RIC real: modelo retreinado da família A contra a RDL-N1

Registrado em 2026-12-16, antes da primeira execução. Comparação pequena, para decidir se vale a pena trocar o modelo da RDL-N2. Não é campanha para publicação.

**Pergunta.** Na disputa de teto de PRB do S8, o modelo retreinado (Fase 2, docs/05 §7) dá um resultado de rede melhor que o da RDL-N1?

## Desenho

| Item | Valor |
| :-- | :-- |
| Cenário | S8: uma célula saturada, 1 UE eMBB e 1 UE URLLC com 300 Mb/s cada, 40 s, janela de 1 s |
| Caminho | NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| xApps | `qslice` (teto eMBB de 25 % quando o atraso da URLLC passa de 10 ms, prioridade 90) e `embb_throughput` (80 % quando a vazão eMBB fica abaixo de 20 Mb/s, prioridade 60) |
| Braços | `B3` (só RDL-N1) e `N12` (RDL-N1 e RDL-N2 com o modelo novo, sha256 `7321ecd0…`) |
| Sementes | 17801 a 17805, pareadas, com a ordem dos braços alternada |
| Versões | F1 `640502f0` nos dois braços; F2 no ramo de teste, com a seleção apontando para o modelo novo |

`PRB_QUOTA` é o teto da fatia eMBB; a URLLC fica com o complemento.

## Medidas, do segundo 2 ao fim

1. **Principal:** parcela das janelas com atraso médio da URLLC acima de 10 ms (o limite da qSlice).
2. **Proteção da outra fatia:** vazão eMBB média e parcela das janelas abaixo de 20 Mb/s (a meta da xApp eMBB).
3. Vazão da URLLC, vazão total e número de controles enviados.
4. Quantas disputas o MAPPO decidiu e o motivo das que voltaram à RDL-N1.

**Leitura combinada antes dos dados.** O modelo novo é melhor se reduzir a medida 1 nas cinco sementes sem aumentar a parcela de janelas eMBB abaixo de 20 Mb/s. Se melhorar uma fatia e piorar a outra, o resultado é uma troca, e não um ganho. Se o MAPPO não decidir nenhuma disputa, a comparação não responde à pergunta.

## Limites conhecidos antes de rodar

- Só há duas xApps. O ganho do ambiente calibrado vinha da terceira, que este teste não cobre.
- Nas disputas gravadas, o modelo novo escolhe a qSlice e a RDL-N1 a xApp eMBB. A escolha é esperada; o teste mede o efeito dela na rede.
- Escolher sempre a maior prioridade (B2) pode dar o mesmo resultado. A escolha da B2 será refeita sobre as propostas gravadas e informada ao lado.
- Duas UEs em posição fixa: as sementes variam pouco a rede. Cinco sementes não bastam para inferência estatística.
- Uma execução inválida na conferência é repetida uma vez; a inválida fica guardada e é informada.

## Emenda 1 (2026-12-16, antes das execuções com as sementes 17801 a 17805)

**Motivo.** A validação com a semente 17800, fora da comparação, mostrou que o desenho acima não produz disputa. No NORI v3.00 o atraso da URLLC fica em 3,6 ms, a qSlice nunca propõe, e a xApp eMBB age uma única vez. Os dois braços seriam iguais por construção.

**Mudança de xApps.** O S8 passa a ter as quatro xApps das disputas gravadas na bancada anterior: `qslice`, `embb_throughput`, `isac_radar` (teto de 40 %, prioridade 85, a cada 5 s, só com a célula até 80 % de carga) e `ranslicer` (teto calculado para dar 30 Mb/s à eMBB, prioridade 75, ou 90 com SLA em risco). A rede, o tráfego, as sementes e os braços não mudam. Commit da Fase 1 nos pods: `640502f0` mais a mudança em `closed_loop.json`.

**Mudança de medidas.** O atraso da URLLC não separa os braços, porque fica sempre abaixo de 10 ms. Passam a valer, do segundo 2 ao fim:

1. **Principal:** vazão da URLLC, a fatia que fica com o complemento do teto.
2. **Proteção da outra fatia:** vazão eMBB média e parcela das janelas abaixo de 30 Mb/s, o alvo da RANSlicer.
3. Vazão total, atraso por fatia, teto em vigor e número de controles.
4. Disputas decididas pelo MAPPO e motivo das que voltaram à RDL-N1.

**Leitura.** O modelo novo é melhor se a vazão da URLLC subir nas cinco sementes, sem janelas eMBB abaixo de 30 Mb/s e sem queda da vazão total. Se a URLLC subir e a vazão total cair, é uma troca entre fatias.

**O que já se sabia ao escrever a emenda.** Com o teto em 80 %, a validação deu cerca de 147 Mb/s para a eMBB e 74 Mb/s para a URLLC. Nas 22 disputas gravadas, a RDL-N1 fica quase sempre com o maior teto.

## Resultado (2026-12-16)

**Empate.** O modelo novo decidiu disputas no RIC real, mas fez as mesmas escolhas que a RDL-N1 em todas elas. Pelo critério fixado, ele não é melhor neste cenário. As dez execuções foram válidas na primeira tentativa.

| Semente | URLLC, RDL-N1 (Mb/s) | URLLC, modelo novo (Mb/s) | eMBB, nos dois braços (Mb/s) | Controles, RDL-N1 / modelo novo |
| :-: | --: | --: | --: | :-: |
| 17801 | 79,03 | 80,81 | 147,01 | 2 / 3 |
| 17802 | 80,81 | 79,03 | 147,01 | 3 / 2 |
| 17803 | 79,03 | 79,03 | 147,01 | 2 / 2 |
| 17804 | 79,03 | 79,03 | 147,01 | 2 / 2 |
| 17805 | 79,03 | 79,03 | 147,01 | 2 / 2 |

Descrição: médias do segundo 2 ao fim, de `scripts/closed_loop/comparar_s8.py`, em `experiments/s8_mappo_familia_a/resultado.json`. Nenhuma janela teve a eMBB abaixo de 30 Mb/s.

**Quem decidiu.** Cada execução teve 8 disputas. No braço `N12`, a primeira ficou na RDL-N1, por baixa complexidade, e as outras 7 foram decididas pelo MAPPO, com 96 % de confiança: 35 decisões, todas de manter o teto em vigor. A regra da maior prioridade (B2) também faria as mesmas escolhas nas 80 disputas.

**A diferença de 1,78 Mb/s não vem do modelo.** Nas sementes 17801 e 17802, um dos braços teve um controle a mais, antes da primeira decisão do MAPPO. A RANSlicer passou por 70 % antes de chegar a 79 %. Isso depende do instante em que a política do rApp RO chega em relação à janela simulada, e aconteceu uma vez em cada braço.

**Os dois braços mantiveram um teto ruim para a rede:**

| Teto da eMBB | eMBB (Mb/s) | URLLC (Mb/s) | Total (Mb/s) |
| --: | --: | --: | --: |
| 35 % | 130,6 | 147,5 | 278,0 |
| 70 % | 147,5 | 110,9 | 258,4 |
| 79 % | 147,5 | 77,2 | 224,6 |

Descrição: médias das dez execuções por teto aplicado (campo `por_teto`). Esta tabela não estava no plano. Os tetos de 35 e 70 % só valeram nos primeiros segundos.

A cada 5 s, a isac_radar propôs 40 %, e os dois braços recusaram. Esse teto não foi aplicado, mas pelos valores medidos a 35 e 70 % ele favoreceria a URLLC com pouca ou nenhuma perda para a eMBB. A sequência foi esta:

1. o rApp RO mede a oferta da eMBB (300 Mb/s) e sobe o alvo da RANSlicer de 30 para 270 Mb/s, 90 % da oferta;
2. a eMBB chegou a 147 Mb/s, longe desse alvo, e a RANSlicer pediu 79 % com prioridade 90;
3. a RDL-N1 fica com o maior teto, e o modelo novo com o da maior prioridade. Neste caso, é o mesmo.

**O que isto permite dizer.**

- O modelo novo funciona no RIC real e não piora este cenário. O resultado não justifica trocar o modelo em uso.
- O modelo não percebe que o teto mantido é pior, porque não recebe vazão nem satisfação por fatia (Fase 2, docs/05 §7).
- As sementes quase não variam a rede. As dez execuções repetem um único caso, e não dez.
- O cenário não separa os braços: a xApp de maior prioridade pediu também o maior teto.
