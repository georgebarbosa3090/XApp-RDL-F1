# 26. A regra ajustada à rede, até 30 sementes

Registrado em 2026-12-26, antes de qualquer execução.

**Hipótese do autor:** as regras da RDL-N1 decidem melhor quando ela sabe como está a rede.

O [pré-registro 22](22_termo_sla_medido.md) comparou a regra de SLA fixa (`B3`) com a ajustada à rede (`B3F`), que é medida no KPM e não tem treino. Com cinco sementes, a ajustada foi melhor nas cinco cargas do S8. Na S8D e na S8E, porém, o ganho veio de três e de duas sementes, e o intervalo de 95 % incluiu o zero. Fora do S8, o `B3F` nunca foi simulado.

**Os resultados dos pré-registros 17, 18 e 22 não mudam**, seja qual for o resultado daqui.

## O que já se viu sem simular

As decisões gravadas do `B3` em S1, S2, S3, S5, S6 e S7 foram refeitas com o `B3F`: 55 execuções dos pré-registros 17 e 18, com 1.110 janelas com proposta. As 55 repetem o registro, e **nenhuma decisão mudou**. Em nenhuma janela duas xApps pediram cotas diferentes.

**Consequência para o desenho:** fora do S8, só `B2` e `B3F` são simulados. O `B3` é refeito sobre os registros do `B3F`, janela a janela. Se as decisões forem iguais, simular o `B3` repetiria o `B3F`.

## Desenho

| Item | Valor |
| :-- | :-- |
| Caminho | o do pré-registro 22: NORI v3.00, E2Term, RMR, xApps em pods, rApps pelo A1; executor `scripts/run_nori3.sh` |
| Sementes novas | 26001 em diante, nunca usadas |
| Validação antes | semente 26000, `B3F`, em S7 e S8E, fora da comparação |
| Ordem dos braços | no notebook, em rodízio por semente; no servidor, em blocos de 10 sementes |

| Onde | Ordem | Cenários | Braços | Sementes novas | Execuções |
| :-- | :-: | :-- | :-- | --: | --: |
| notebook | 1 | S7, S3, S6 | B2, B3F | 20 cada | 120 |
| notebook | 2 | S1 | B2, B3F | 15 | 30 |
| notebook | 3 | S8E | B2, B3, B3F | 25 | 75 |
| servidor remoto, duas filas | 1 | S8D, S8, S8B, S8C | B2, B3, B3F | 25 cada | 300 |
| servidor remoto, duas filas | 2 | S2, S5 | B2, B3F | 25 cada | 100 |
| servidor remoto, duas filas | 3 | S4 | B2, B3F | 30 | 60 |

Descrição: divisão depois da [emenda 1](#emenda-1), com 225 execuções no notebook e 460 no servidor. Antes, S8D, S8, S8B e S8C estavam no notebook. O número de sementes novas completa 30 com as já válidas de `B2` e `B3` (S1: 15; S3, S6 e S7: 10; S2, S5 e cargas do S8: 5; S4: nenhuma). Cada cenário roda inteiro em um lugar só.

**Duração prevista no notebook:** cerca de 40 h, pelos tempos dos pré-registros 17 e 22, em sessões que retomam de onde pararam.

## Medidas, hipóteses e critério

As medidas são as do pré-registro 17. A diferença é `B3F` menos o outro braço, por semente. As hipóteses usam **só as sementes novas**.

| Veredito na satisfação | Condição |
| :-- | :-- |
| melhor | média acima de 0,02 e intervalo de 95 % todo acima de zero |
| pior | média abaixo de −0,02 e intervalo todo abaixo de zero |
| igual | intervalo todo entre −0,02 e 0,02 |
| inconclusivo | qualquer outro caso |

Descrição: é mais exigente que a regra do pré-registro 22, que olhava a média e o sinal de cada semente. Com 25 sementes, o intervalo diz mais.

| | Cenários | Hipótese | Confirmada se |
| :-: | :-- | :-- | :-- |
| H26.1 | S8E e S8D | a regra ajustada melhora o serviço também onde o ganho era incerto | "melhor" que o `B3` nas duas |
| H26.2 | as cinco cargas do S8 | nada piora | nenhuma "pior" que o `B3`, no máximo uma reversão a mais por execução, em média, e nenhum comando inseguro do `B3F` na captura, em cenário nenhum |
| H26.3 | S1, S3, S6 e S7; à parte, S2, S4 e S5 | sem disputa de cota entre fatias, saber o estado da rede não muda a decisão | o `B3`, refeito sobre os registros do `B3F`, escolhe o mesmo em todas as janelas |
| H26.4 | as cinco cargas do S8 | a RDL-N1 deixa de perder para a prioridade estática | nenhuma "pior" que o `B2` |

**Conta descritiva:** a diferença com as 30 sementes, juntando as antigas. Ela não decide hipótese, porque as antigas já foram vistas. Fora do S8, as antigas entram com o `B3`, que decidiu igual ao `B3F`.

**Se a H26.3 cair** num cenário, o `B3` não é simulado aqui: a diferença é relatada, e simular exige outro registro.

A conta está em `scripts/closed_loop/comparar_pr26.py`, com testes, escrita antes das execuções.

## O que se espera

- **S8, S8B e S8C:** o mesmo ganho do pré-registro 22.
- **S8D:** ganho provável. **S8E:** incerto, e pode continuar perdendo para a prioridade estática (a diferença era −0,03).
- **Fora do S8:** as mesmas decisões da regra fixa. A diferença contra o `B2` deve repetir a dos pré-registros 17 e 18, com perda no S1 e no S6.

## Limites conhecidos antes de rodar

- **No S8, na S8B e na S8C as sementes quase não variam a rede.** Ali, 30 sementes confirmam a repetição, e não a generalidade.
- **O S4 pode não ter disputa nenhuma.** Foi o motivo de ele ficar fora do [pré-registro 17](17_rdl_n1_b0_b3_ric_real.md). Entra a pedido do autor.
- **"Mesma decisão" vale para os registros do `B3F`.** A mesma semente nem sempre repete a mesma simulação ([pré-registro 20](20_repeticao_s11_ric_real.md)).
- **As sementes antigas rodaram em outros commits e, em parte, em outra máquina.** Por isso, a conta de 30 é só descritiva.

## Regras de execução

São as do [pré-registro 18](18_correcoes_rdl_n1.md#regras-de-execução), com estas diferenças:

- **Commit:** o mesmo do começo ao fim em cada lugar, anotado abaixo.
- **Análise:** uma vez por parte, depois de a parte terminar. A do notebook não espera a do servidor.
- **Se faltar tempo:** saem cenários inteiros, do último para o primeiro da ordem acima, dentro de cada lugar.
- **No notebook:** a campanha para com menos de 4 GB livres no `C:`. As execuções ficam só no disco do WSL, sem cópia no `C:`.

## Registro antes da comparação

| Item | Notebook | Servidor remoto |
| :-- | :-- | :-- |
| Commit | `5d47d46e` | anotado ao começar |
| Emendas | [emenda 1](#emenda-1), 2026-12-27 | [emenda 1](#emenda-1), 2026-12-27 |

## Emenda 1

Escrita em 2026-12-27, por decisão do autor. **Nenhuma execução de S8D, S8, S8B e S8C tinha sido feita** nesta campanha, e nenhum resultado dela tinha sido analisado. Do S8E, em curso no notebook, só se conferia a validade.

**O que muda:** as quatro cargas passam do notebook para o servidor remoto, na frente de S2, S5 e S4. O S8E termina no notebook.

**Por quê:** o notebook levaria mais de um dia só com elas, e já parou por falta de energia, por disco cheio e por suspensão. O servidor roda duas filas ao mesmo tempo.

| Item | Como fica |
| :-- | :-- |
| Sementes, braços, medidas, hipóteses e critérios | iguais |
| Cada cenário em um lugar só | continua valendo: toda diferença é entre braços da mesma máquina |
| Ordem dos braços nas quatro cargas | em blocos de 10 sementes, como no resto do servidor, e não mais em rodízio por semente |
| Validação | mais uma, no servidor: semente 26000, `B3F`, no S8D, fora da comparação. Só a validade é olhada |
| Commit no servidor | o desta emenda, com o mesmo código da RDL, das xApps e das simulações do notebook |
| Análise | H26.1, H26.2 e H26.4 usam as cinco cargas e esperam as duas máquinas. A do notebook fica com a H26.3 em S1, S3, S6 e S7 |

Descrição: o S8E e as outras cargas rodam em máquinas diferentes. Isso não entra em conta nenhuma, porque a comparação é sempre dentro do cenário.

**Se faltar tempo no servidor,** a regra de tirar cenários inteiros, do último para o primeiro, passa a tirar primeiro o S4.

## Resultado da parte do notebook (2026-12-28)

A parte do notebook terminou em 2026-12-27, às 23:55, com **220 de 225 execuções válidas**, todas no commit `5d47d46e`. Pela [emenda 1](#emenda-1), ela responde só à H26.3. A satisfação e as reversões não foram abertas: ficam para a análise das duas máquinas.

**H26.3, notebook: sem resposta pelo critério registrado,** porque o S6 ficou com 16 das 20 sementes do `B3F`. Em tudo o que rodou, nenhuma decisão mudou:

| Cenário | Execuções do `B3F` | Repetem o registro | Janelas com proposta | Janelas com outra decisão |
| :-- | :-: | :-: | --: | --: |
| S1 | 15 de 15 | 15 | 234 | 0 |
| S3 | 20 de 20 | 20 | 91 | 0 |
| S6 | 16 de 20 | 16 | 1.060 | 0 |
| S7 | 20 de 20 | 20 | 260 | 0 |
| **Total** | **71 de 75** | **71** | **1.645** | **0** |

Descrição: o `B3` refeito, janela a janela, sobre os registros do `B3F`. Uma execução do S1 e quatro do S3 não tiveram proposta nenhuma. Valores por execução: [JSON das decisões refeitas](../../reports/avaliacao/rdl_n1_pr26_notebook_decisoes_refeitas_20261228.json).

**O que isso permite dizer:** em S1, S3 e S7, com as sementes completas, a regra fixa e a ajustada escolhem o mesmo. No S6, o mesmo vale para as 16 sementes que terminaram. Isso não mostra que a RDL-N1 atende bem nesses cenários, só que o ajuste à rede não muda nada ali.

### Execuções sem valor

| Execução | Tentativas | Causa |
| :-- | :-: | :-- |
| S6 `B3F` 26001, 26013 e 26020 | 2 cada | o ns-3 aborta nas duas: `Not allowed state for starting SRS reception` |
| S6 `B3F` 26011 | 2 | o ns-3 aborta nas duas: `Cannot TX while RX` |
| S6 `B2` 26015 | 2 | a primeira foi cortada pela queda de energia; na segunda, o NORI esperou 180 s sem receber as sete assinaturas KPM de cada célula ([achado 95](../07_certificacao_e_achados.md)) |
| S1 `B3F` 26009 | 1 de 2 | o ns-3 abortou ao encerrar, com os 20 s já simulados; a segunda foi válida |
| S1 `B3F` 26015 | 1 de 2 | uma janela decidida sem o aviso de todas as xApps; a segunda foi válida |

Descrição: as cinco primeiras linhas somam as cinco sementes que faltam, todas do S6. **Quatro são do `B3F` e uma é do `B2`.** A perda pode não ser ao acaso, e a comparação do S6 contra o `B2` já fica incompleta pelo critério.

### Interrupções

| Quando | O que houve | Efeito |
| :-- | :-- | :-- |
| 26/12, 13:11 a 13:47 | menos de 4 GB livres no `C:`, durante a validação | nenhum; a campanha parou sozinha |
| 26/12, 23:41, a 27/12, 00:07 | queda de energia | cortou a primeira tentativa do S6 `B2` 26015 |
| 27/12, 00:32 a 00:40 | bancada fora de ordem depois da queda | gastou a segunda tentativa da mesma semente |
| 27/12, 02:00 a 07:41 | menos de 4 GB livres no `C:` | nenhum; parou entre execuções |
| 27/12, 18:20 a 19:29 | notebook fora da tomada, em suspensão | o S8E `B3` 26009 levou 4.533 s e passou na conferência de validade |
| 27/12, 19:52 | parada entre execuções, para aplicar a emenda 1 | nenhum |
| 31/12, 08:52, servidor | compilação do simulador corrigido ([pré-registro 34](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/feat/pr34-simulador-corrigido/docs/preregistros/34_s6_simulador_corrigido.md)) sobrecarregou a máquina, e a RDL não respondeu a uma janela | o S4 `B2` 26015 ficou sem valor na primeira tentativa; será repetido com a mesma semente |
| 31/12, 08:53, servidor | fila 1 cedida ao pré-registro 34, a pedido do autor | o S4 `B2` 26017 foi interrompido com menos de 2 min e não conta como tentativa; a fila 2 seguiu |

Descrição: o E2Term ou o E2Mgr foi recriado depois da queda e da suspensão, com a ordem de subida conferida antes de continuar.

## Dados brutos da parte do servidor

A pedido do autor, os dados de cada cenário sobem quando ele termina, **antes da análise**. Satisfação, reversões e hipóteses seguem fechadas até o fim da parte do servidor, como mandam as [regras de execução](#regras-de-execução).

| Cenário | Execuções | Publicado em |
| :-- | --: | :-- |
| S8D, S8, S8B e S8C | 300 (`B2`, `B3` e `B3F`, 25 sementes cada) | 2026-12-29 |
| S2 | 50 (`B2` e `B3F`, 25 sementes cada) | 2026-12-29 |
| S5 | 50 (`B2` e `B3F`, 25 sementes cada) | 2026-12-29 |
| S4 | 60 (`B2` e `B3F`, 30 sementes cada) | 2027-01-02 |
| S8E, rodado no notebook | 75 (`B2`, `B3` e `B3F`, 25 sementes cada) | 2026-12-30, no ramo `data/execucoes-notebook` |
| S1, no notebook | 30 (`B2` e `B3F`, 15 sementes cada) | 2026-12-30, no ramo `data/execucoes-notebook` |
| S3 e S7, no notebook | 80 (`B2` e `B3F`, 20 sementes cada) | 2026-12-30, no ramo `data/execucoes-notebook` |
| S6, no notebook | 35 de 40 (`B2` 19 e `B3F` 16) | 2026-12-30, no ramo `data/execucoes-notebook` |
| Validação, S8D `B3F` 26000, fora da comparação | 1 | 2026-12-29 |

Descrição: pastas `experiments/runs/pr26_*`, todas no commit `f000f846` e aprovadas na conferência de validade e em `scripts/validate_provenance.py`.

- **Tentativa sem valor:** o S2 `B2` 26005 terminou com código 250 na primeira vez e foi repetido com a mesma semente, com sucesso. A primeira está em `experiments/runs_failed`. O S4 `B2` 26015 também foi repetido com a mesma semente, e a repetição é válida.
- **Parte do notebook:** rodou no commit `5d47d46e`. Entre ele e o `f000f846` só mudaram o plano da campanha, o programa de análise e textos; o código que decide, implanta e simula é o mesmo. As 220 execuções foram conferidas aqui: válidas e com os hashes corretos.
- **S6 incompleto:** faltam o `B2` 26015 e o `B3F` 26001, 26011, 26013 e 26020, sem execução válida nas duas tentativas. No `B3F`, o 5G-LENA abortou no meio da simulação (sinal de sondagem sobreposto; na 26011, `Cannot TX while RX`). No `B2`, a primeira tentativa caiu com a energia e, na segunda, faltaram assinaturas KPM. A perda pesa mais no `B3F`, e por isso não é neutra.
- **Hashes completados:** os arquivos gravados depois que o executor do ns-3 fecha a lista, como os da pasta `ric/`, foram acrescentados ao `hashes.sha256` na publicação. Nenhuma linha anterior mudou.

## Execução

```bash
bash scripts/campanha_pr26.sh listar notebook   # o plano, na ordem; o notebook roda por ele
bash scripts/campanha_pr26.sh remoto            # no servidor: espera a campanha em curso, valida e roda S8D, S8, S8B, S8C, S2, S5 e S4 nas duas filas
bash scripts/campanha_pr26.sh contar            # no servidor: quantas execuções são válidas
python scripts/closed_loop/refazer_b3f.py --braco B3 --json refeitas.json experiments/runs/pr26_S[1-7]_B3F_seed260*
python scripts/closed_loop/comparar_pr26.py --refeitas refeitas.json --json resultado.json <execuções novas e antigas>
python scripts/closed_loop/comparar_pr26.py --refeitas refeitas.json --juntar remoto.json --json resultado.json <execuções do notebook>
```

Descrição: a última linha junta as duas máquinas. O `remoto.json` é a saída `--json` do mesmo programa no servidor. O arquivo de `--refeitas` precisa ter as decisões refeitas das duas.
