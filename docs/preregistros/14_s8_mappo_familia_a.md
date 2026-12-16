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
