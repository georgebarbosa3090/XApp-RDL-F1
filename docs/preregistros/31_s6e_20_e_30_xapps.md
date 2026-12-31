# 31. S6E com 20 e 30 xApps: a RDL-N1 aguenta mais que o dobro da escala?

Registrado em 2026-12-28, antes da primeira execução.

**Por que esta campanha.** No [pré-registro 19](19_s6e_escala_b2_b3.md), a RDL-N1 empatou com a prioridade fixa com 6, 8 e 10 xApps e foi melhor com 12 (+0,089 de satisfação). O projeto só tem 12 xApps com pod. Falta saber o que acontece com muito mais xApps disputando os mesmos recursos, e se o caminho real (RIC, RMR, E2) e a decisão acompanham.

**Origem.** Pedido do autor em 2026-12-28: preparar 20 e 30 xApps, para rodar depois do pré-registro 30 (N12A).

## As 18 xApps novas

São cópias B e C de nove xApps que o projeto já usa. O código é o mesmo. Cada cópia tem pod, nome, assinatura do KPM, limiares e prioridade próprios, como se fosse a mesma função entregue por outro fornecedor. Elas leem o KPM real e decidem sozinhas.

- **Por que cópias, e não 18 funções novas:** a origem de cada função já está descrita nos documentos do projeto, e o conflito fica entre xApps conhecidas.
- **Por que não cópias idênticas:** elas leriam o mesmo KPM e pediriam quase sempre o mesmo valor. Isso aumenta a carga, mas quase não cria conflito.
- **De onde vêm os números:** foram escolhidos para este registro, em torno dos valores da original. Não vêm de trabalhos publicados. A exceção são os tempos de espera do Load Balancer (0,32 e 1,28 s), que são valores de `TimeToTrigger` do 3GPP TS 38.331.
- **Quem ficou sem cópia:** EnergySaver, porque a RDL reconhece as xApps de energia pelo começo do nome; RANSlicer, que tem a prioridade fixa no código; e Rogue, para não aumentar o ataque junto com a escala.

| Original (prioridade) | Cópia B | Cópia C |
| :-- | :-- | :-- |
| Vazão eMBB (60): alvo de 20 Mb/s, teto de 80 % | alvo 40, teto 90 %, prioridade 57 | alvo 60, teto 70 %, prioridade 62 |
| qSlice (90 e 60): atraso da URLLC até 10 ms, teto de 25 % | protege a mMTC: 50 ms, teto 60 %, 87 e 57 | 5 ms, teto 35 %, 92 e 62 |
| Load Balancer (70): diferença de 30 pontos, espera de 0,64 s, até 4 UEs | 20 pontos, 0,32 s, 2 UEs, 67 | 40 pontos, 1,28 s, 6 UEs, margem de 1 dB, 72 |
| CCO (75): borda em 0 dB, a cada 2 s | borda em 3 dB, passo de 1 dB, a cada 1 s, 72 | 10 % na borda, passo de 2 dB, até +4 dB, 77 |
| Beamformer (70): SINR de 10 a 20 dB, passo de 3 dB | 13 a 23 dB, passo de 2 dB, 67 | 7 a 17 dB, passo de 1 dB, 72 |
| Traffic Steering derivada (80): vizinha 3 dB melhor | 1 dB, 30 % dos UEs, a cada 3 s, 77 | 6 dB, a cada 10 s, 82 |
| Escalonador por UE (65): justiça da eMBB | justiça da URLLC, peso 40, 62 | faixa de 0,5 a 0,8, pesos 10 e 80, 67 |
| ISAC Radar (85): teto de 40 % a cada 5 s | 50 % a cada 3 s, até 90 % de carga, 82 | 30 % a cada 8 s, até 60 % de carga, 87 |
| MRO (70): janela de 10 s, passo de 1 dB | 5 s, passo de 0,5 dB, a cada 3 s, 67 | basta 1 evento, passo de 2 dB, 72 |

Descrição: o que muda em cada cópia. Os valores exatos estão em `_xapps.variantes`, em `simulations/nori/cenarios/S6E.json`.

O degrau de 20 contém o de 12 e mais oito cópias B; falta a do MRO. O de 30 tem as 18.

**Prova sem simulação.** O KPM gravado nas cinco execuções `B3` com 12 xApps do pré-registro 19 passou pelas 30 xApps (`scripts/closed_loop/prova_xapps.py`). Isso só confere se elas funcionam: a rede não reage aos pedidos.

| | 12 primeiras | 20 | 30 |
| :-- | --: | --: | --: |
| Propostas nas 745 janelas | 671 | 1.326 | 1.831 |
| xApps que propuseram | 11 | 19 | 26 |

Descrição: ficaram caladas a Traffic Steering original e as cópias C do Load Balancer, da Traffic Steering e do escalonador.

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | o do pré-registro 19: NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Propostas | malha fechada: vêm das xApps em execução, que leem o KPM a cada janela |
| Rede | a mesma do S6E: 4 células, 30 UEs, 30 s, janela de 0,2 s |
| Braços | `B2` (prioridade fixa) e `B3F` (a RDL-N1 em uso desde 2026-12-24) |
| Cenários | `S6Ex20` e `S6Ex30` |
| Sementes | 31001 a 31005, ainda não usadas |
| Execuções | 20, no servidor remoto, uma por vez |
| Ordem dos braços | alterna por semente: as ímpares começam por `B2`, as pares por `B3F` |
| Validação antes | semente 31000, fora da comparação, só `B3F`, com 20 e 30 |
| Duração | estimada em 16 h, mais 2 h de validação |

- **Uma fila só.** A reserva de CPU do servidor não comporta 30 xApps em cada RIC. As xApps do segundo RIC ficam desligadas durante a campanha e voltam no fim.
- **Por que `B3F`, e não `B3`:** é a versão em uso. O que o `B3` decidiria é refeito depois sobre os registros (`refazer_b3f.py --braco B3`), sem simular.

## Hipóteses e critério

As medidas e os vereditos são os do pré-registro 17: satisfação, com margem de 0,02, e reversões, com margem de 1. A diferença é `B3F` menos `B2`, por semente.

| | Hipótese | Confirmada se |
| :-: | :-- | :-- |
| H31.1 | a RDL-N1 atende melhor que a prioridade fixa | veredito "melhor" na satisfação; uma resposta por degrau |
| H31.2 | a RDL-N1 desfaz menos comandos | veredito "melhor" nas reversões; uma resposta por degrau |
| H31.3 | nenhum comando inseguro do `B3F` chega à RAN | zero na captura E2, nos dois degraus |
| H31.4 | a decisão cabe na janela | nenhuma decisão do `B3F` passa de 200 ms, fora a primeira janela |

- **Nada muda no padrão.** O resultado não troca o braço em uso.
- **Contra 12 xApps:** a curva de 6 a 30 é só descrição, porque o código, as sementes e o braço são outros.

A conta está em `scripts/closed_loop/comparar_pr31.py`, com testes, escrita antes das execuções.

## Limites conhecidos antes de rodar

- **Cópias não são funções novas.** O resultado fala de muitas xApps disputando os mesmos controles, e não de 30 funções diferentes.
- **Os limiares são uma escolha.** Outros valores dariam outra quantidade de conflitos.
- **A Rogue está nos dois degraus.** Parte da vantagem pode vir da proteção contra ela, como no pré-registro 19. O relato separa os pedidos dela.
- **xApps caladas.** O relato conta as que propuseram, e não só as implantadas.
- **Poucas sementes.** Cinco bastam para os vereditos por margem, e não para um teste estatístico.

## Regras de execução

- **Antes de cada execução:** bancada em ordem, rotas confirmadas e arquivos abertos do SubMgr dentro do limite. Ele cai em 1.024, e com 30 xApps são 124 assinaturas por execução. Acima do limite, os componentes RMR são recriados.
- **Execução inválida ou interrompida:** repetida uma vez, com a mesma semente; a primeira fica em `runs_failed` e é informada. Se a simulação nem começou, não conta como tentativa.
- **Se a validação falhar com 30 xApps:** a causa é informada aqui antes de qualquer mudança, e o degrau de 20 pode seguir sozinho.
- **Comparação:** um degrau só entra com as dez execuções válidas. A análise roda uma vez, com as 20.
- **Sem olhar no meio:** durante a campanha só se veem validade, tempo e disco.

## Execução

```bash
bash scripts/campanha_pr31.sh validar       # semente 31000
bash scripts/campanha_pr31.sh comparar      # as 20; rodar de novo retoma de onde parou
python scripts/closed_loop/comparar_pr31.py --json resultado.json experiments/runs/pr31_S6Ex[23]0_*_seed3100[1-5]
```

## Resultado

Ainda não rodou.

## Nota de 2026-12-31: versão da Beamformer

Escrita antes da primeira execução. O plano e os critérios não mudam.

- Esta campanha usa a Beamformer que ajusta a **potência**, como nas campanhas S6E anteriores e na coleta que treinou a RDL-N2.
- O ramo `feat/beamformer-feixes` traz outra versão, que ajusta os feixes. No S6E ela não faria pedidos, porque a antena da gNB tem um só elemento. Ela fica para os próximos cenários S6.
- **Limitação conhecida:** a versão usada aqui lê a falta de medida como sinal ruim até cerca de 1,2 s e pede aumento de potência sem precisar (achado 126 daquele ramo). Isso vale para todos os braços. Os resultados precisam citar essa limitação.
