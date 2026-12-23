# 12. Falhas da campanha da RDL-N1 e base para a correção automática

**Objetivo.** Analisar as falhas da campanha do [pré-registro 17](preregistros/17_rdl_n1_b0_b3_ric_real.md) e especificar uma ferramenta que as reconheça e corrija sozinha.

**Situação.** Contagens finais, atualizadas em 2026-12-23. A campanha terminou em 2026-12-20, com 160 execuções válidas. A ferramenta não existe: a seção 5 é a especificação. A análise das falhas foi escrita em 19/12, antes de qualquer medida de comparação entre braços; o resultado está no [relatório técnico](../reports/avaliacao/relatorio_tecnico_rdl_n1_pr17_20261223.md).

## 1. Resumo

| Classe | O que falha | Execuções sem valor | Causa | Correção hoje |
| :-- | :-- | --: | :-- | :-- |
| F1 | A sonda fica sem rotas RMR | 3 | WSL desligou e religou; o defeito no RtMgr não foi isolado | automática no roteiro |
| F2 | O RtMgr perde as confirmações de rota | 1 | observada; a origem no código é hipótese | automática no roteiro, acionada uma vez com sucesso |
| F3 | O ns-3 quebra ao encerrar | 8 | memória corrompida antes do fim; a origem não foi encontrada | repetição da execução |
| F4 | A bancada é recusada ao começar | 0 (não simulou) | desconhecida: a prova foi sobrescrita | nova partida automática |
| F5 | O registro copiado do pod vem cortado | 0 | `kubectl exec` corta o fim da saída sem avisar | automática no `run_nori3.sh` |
| F6 | O próprio roteiro espera à toa | 0 | conferência nova, que dependia de um log que gira | corrigida |

Descrição: classes de falha encontradas, com o número de execuções perdidas. F1 a F3 somam as 12 tentativas sem valor.

Três conclusões valem para a ferramenta:

1. **As falhas são da bancada e do simulador.** Nenhuma teve origem na decisão da RDL.
2. **A F3 não estragou os dados.** Nas oito quebras, os resultados da simulação são iguais aos da repetição (seção 3.3).
3. **Um sinal de saúde errado custa tanto quanto a falha.** Três conferências deram resposta errada: "bancada em ordem" sem rotas, rotas presentes com confirmações perdidas, e rotas dadas como ausentes porque o log girou.

## 2. Linha do tempo

| Quando | Classe | O que houve |
| :-- | :-- | :-- |
| 18/12, 19:43 | F1 | O WSL, desligado por ociosidade, religa |
| 19:49 a 19:56 | F1 | S7 18301: `B0` duas vezes e `B1` uma vez param na primeira janela (0,2 s) |
| 20:13 | F2 | RtMgr recriado; a maioria das confirmações volta com `OK` |
| 20:18 | F2 | As confirmações se perdem num surto de envios e não voltam mais |
| 20:26 | F2 | Mesmo assim, o teste `n1diag_S7_B0_seed18299` sai válido |
| 20:55 | F2 | S7 `B0` 18301 para na primeira janela; o roteiro para a campanha |
| 21:01 | F2 | Todos os componentes RMR recriados; as confirmações voltam com `OK` |
| 21:12 | | Começa a primeira execução válida da comparação |
| 21:14 a 22:17 | F6 | Seis esperas sem motivo, de 2 a 3 min cada |
| 19/12, 00:46 e 01:23 | F3 | S6: `B0` 18303 e `B2` 18304 quebram ao encerrar |
| 03:01, 03:28, 05:40 e 06:17 | F3 | S1: `B3` 18301, `B1` 18302, `B2` 18304 e `B1` 18305 quebram ao encerrar |
| 12:57 | F4 | S2 `B1` 18303 é recusada em 6 s (código 4); a partida seguinte é válida |
| 18:42 | F3 | S0: `B1` 18303 quebra ao encerrar |
| 19:16 | F2 | O roteiro vê 15 confirmações ruins antes do S5, recria os componentes RMR sozinho e segue |
| 20/12, 06:50 | F3 | S5: `B1` 18304 quebra ao encerrar |
| 11:10 | | Termina a última execução |

Descrição: sequência das falhas, no horário de Brasília.

**Custo.**

- Bancada parada, da primeira partida à primeira execução válida: cerca de 1 h 20 min (F1 e F2).
- Execuções que quebraram ao encerrar: 109 min (F3), sendo 51 min no S1 e 43 min na do S5.
- Esperas sem motivo: cerca de 16 min (F6).

## 3. Análise por classe

### 3.1 F1: a sonda sem rotas

- **Sintoma:** `[RDL-SYNC] t=0.2s: sem fim de decisão em 30 s`, aborto com código 250 e no máximo uma janela.
- **Prova:** no registro da `kpm-probe`, as respostas às políticas A1 têm `response_rmr_state: 2` (sem destino): 5, 6 e 6 casos nas três tentativas. Nas execuções válidas examinadas, o valor é sempre 0.
- **Por que passou:** o `bancada_ordem.sh` só confere a tabela do E2Term ([achado 105](07_certificacao_e_achados.md)).
- **Correção que funcionou:** recriar o RtMgr e, depois dele, o E2Term e as xApps. Para evitar, manter um `wsl.exe` aberto no Windows durante toda a campanha.

### 3.2 F2: o RtMgr sem confirmações

- **Sintoma:** o mesmo da F1, mas com as rotas presentes em todos os pods e `response_rmr_state: 0`.
- **Prova:** o log do RtMgr. Cada envio de tabela deve terminar em `Route Update Status: OK`. Da recriação, às 20:13, até as 20:17, a maioria terminou assim (112 de 153, com 37 falhas e 4 respostas vazias); depois das 20:18, nenhum, até a queda das 20:55. Na execução que falhou, o E2Term registrou `RMR_ERR_NOENDPT`, a `xapp-rogue` não recebeu nenhum KPM e a `xapp-qslice` recebeu 7. A falta de KPM na `xapp-rogue` também aparece nas duas tentativas `B0` da F1; as duas classes podem ter a mesma origem.
- **Não é certeza de falha:** a 18299 foi válida nesse estado. Trata-se de risco, e a conferência precisa agir antes da execução.
- **Causa provável, não provada:** o RtMgr 0.9.6 envia com limite de 200 ms. Se uma resposta passa do limite, ele pode casar a resposta atrasada com o envio seguinte e nunca mais se acertar. O código da versão `master` mostra o limite e o número de chamada reutilizado; a 0.9.6 não foi conferida.
- **Correção que funcionou:** parar todos os que falam RMR e subir nesta ordem: RtMgr, SubMgr, A1 Mediator, E2Mgr, E2Term, sonda e xApps. O `bancada_ordem.sh recriar` não basta, porque mantém SubMgr, E2Mgr e A1 Mediator.
- **Desde então:** a falha voltou uma vez, em 19/12, às 19:16, entre o S0 e o S5, com 15 confirmações ruins. O roteiro recriou os componentes sozinho, e as 20 execuções do S5 saíram válidas.

### 3.3 F3: o ns-3 quebra ao encerrar

- **Sintoma:** `[NLI] fim: 20 s simulados`, `99 janela(s), 0 sem fim de decisão` e, em seguida, `corrupted double-linked list` e SIGABRT (código 250).

**Onde quebra.** O WSL guardou o despejo de memória de cada quebra. As pilhas mostram:

| Execução | Onde a thread principal estava |
| :-- | :-- |
| S6 `B0` 18303 | fim do `main`, ao destruir um `TrafficControlLayer` |
| S6 `B2` 18304 | `exit()`, ao destruir o mapa de filas RLC do módulo NORI |
| S1 `B3` 18301, `B1` 18302 e `B2` 18304 | `exit()`, numa rotina que a leitura não identificou |
| S1 `B1` 18305 | `exit()`, ao destruir a lista de buffers do ns-3 |
| S0 `B1` 18303 | fim do `main`, ao destruir uma lista de nós |
| S5 `B1` 18304 | `exit()`, ao destruir o mapa de preparação de handover do módulo NR |

Descrição: ponto da quebra em cada despejo. Nos oito casos, é dentro de `free()`.

Como o ponto muda, ele é a vítima, e não a origem. A memória foi corrompida antes, e o `free()` só percebe no fim.

**O que foi descartado.** A primeira suspeita era a thread do E2, criada com `detach()` em `oran-interface.cc`: ela poderia acordar depois de o seu objeto ter sido destruído. Os despejos não mostram isso: nos oito casos, todas as threads do E2 estavam paradas no `recv()`. Continua possível que elas corrompam a memória durante a simulação.

**Os dados da simulação não mudaram.** Comparação de cada execução do S6 e do S1 que quebrou com a sua repetição, mesma semente e mesmo braço, por hash:

| Arquivo | Resultado nas 6 comparações do S1 e do S6 |
| :-- | :-- |
| `flowmonitor.xml`, `rdl_kpi_por_ue.csv`, `rdl_kpi_timeseries.csv` | idênticos |
| `ml_slice_interface.csv` | idêntico no S1; no S6, as mesmas linhas em outra ordem |
| `rdl_sync.csv` | difere, porque guarda a espera em tempo real |

Descrição: saída da execução que quebrou contra a da repetição válida. No S0 e no S5, os quatro primeiros arquivos também são idênticos.

**Frequência.** Das 187 simulações que chegaram ao fim, contando a validação:

| Cenários | Quebras | Simulações | Taxa (IC de 95 %) |
| :-- | --: | --: | :-- |
| S1 | 4 | 26 | 15 % |
| S6 | 2 | 24 | 8 % |
| S1 e S6 juntos | 6 | 50 | 12 % (4,5 a 24,3) |
| S0 | 1 | 23 | 4 % |
| S5 | 1 | 22 | 5 % |
| S7, S8, S3 e S2 | 0 | 92 | 0 % (0 a 3,9) |
| Todos | 8 | 187 | 4 % (1,9 a 8,3) |

Descrição: quebras por cenário, no fim da campanha.

A diferença entre S1 e S6 (6 em 50) e os demais (2 em 137) é grande (teste exato de Fisher, p = 0,005), mas os grupos foram formados depois de ver onde quebrou; serve de pista, não de prova. As quebras no S0 e no S5 mostram que o defeito não é só desses dois. Não achei o que S1 e S6 têm em comum: eles diferem em células (1 e 4), UEs (20 e 30), escalonador, canal e assinaturas (4 e 7). As quebras ocorreram nos quatro braços.

**Como achar a origem, depois da campanha:**

1. Compilar o NORI com AddressSanitizer numa cópia da bancada e rodar o S1 com sementes descartáveis.
2. Rodar o S1 com `--e2=false`, para saber se a parte do E2 é necessária.
3. Se a origem estiver no E2, revisar o que a thread do E2 compartilha com a simulação.

### 3.4 F4: bancada recusada ao começar

- **Sintoma:** `run_nori3.sh` sai com código 4 em 6 s, segundos depois de a mesma conferência ter aprovado a bancada.
- **Causa:** desconhecida. O motivo estava em `/tmp/<execução>.ordem`, que a partida seguinte sobrescreveu. **É a falha mais instrutiva para a ferramenta: a correção apagou a prova.**
- **Correção que funcionou:** conferir e partir de novo. Não conta como tentativa, porque a simulação não começou.

### 3.5 F5: registro cortado

- **Sintoma:** `registro ... veio cortado (tentativa 1)`.
- **Correção existente:** o `run_nori3.sh` compara o número de bytes e copia de novo, até cinco vezes. Ocorreu no S7 `B1` 18301, e a segunda cópia veio inteira. As ocorrências não são contadas em lugar nenhum.

### 3.6 F6: defeitos do próprio roteiro

| Defeito | Efeito | Correção |
| :-- | :-- | :-- |
| O Ctrl-C parava só a execução em curso | o roteiro seguiu para outra execução | `trap` de INT e TERM |
| A falha na primeira janela gastava as duas tentativas | uma execução esgotada por defeito da bancada | parar na primeira queda |
| A conferência procurava em 75 s uma linha que sai a cada 5 min | esperas de mais de 2 min | janela de 330 s |
| O log da sonda gira a cada 10 min, mais ou menos, e leva a linha junto | as mesmas esperas, e risco de recriar o RIC sem motivo | basta o pod ter mostrado a lista uma vez |
| Tentativa interrompida não entra no `estado.tsv` | a do S7 `B1` 18301 só existe em `runs_failed` | falta corrigir |

Descrição: defeitos do `campanha_n1.sh` encontrados durante a campanha.

### 3.7 Falhas da campanha local (19 a 21/12)

Outra campanha, na bancada local, parou no limite de cinco tentativas com falha, com 113 execuções válidas de 240. Nenhuma falha veio da decisão da RDL.

| Execução | O que houve | Causa | Situação |
| :-- | :-- | :-- | :-- |
| S7, `B0` a `B2` | erro ao codificar a cota de 150 % | o commit não tinha a correção do achado 108 | resolvida na `main` |
| S5 `B0` 9901, tentativa 1 | 36 janelas sem o aviso da `load_balancer` | a xApp recebeu 760 de 1003 KPMs | achado 112 |
| S5 `B0` 9901, tentativa 2 | queda antes da primeira janela | assinaturas incompletas: só uma das duas notificações chegou às xApps | sinal de F2 |
| S6Ex02 `B0` 9904 | 149 janelas sem o aviso da `qslice` | nenhum KPM da célula 1 chegou à xApp | achado 112 |
| S4 `B3` 9905, duas vezes | fila SCTP do E2Term quase cheia | sem perda de KPM nos registros | achado 113, aberto |

Descrição: falhas lidas dos registros guardados em `falhas_camp19`, na máquina local.

**O que já foi construído (2026-12-23).** Do passo 3 da seção 5.6, a conferência das confirmações do RtMgr (passo 4b do `bancada_ordem.sh`) e a recriação completa (`recriar-rmr`). O classificador, o registro das ocorrências e a origem da F3 continuam por fazer.

## 4. Sinais: quais servem e quais enganam

| Sinal | Onde | Serve para | Cuidado |
| :-- | :-- | :-- | :-- |
| `Route Update Status: OK` de cada destino, sem falha em 75 s | log do RtMgr | F2, antes da execução | exigir todos os destinos; log vazio é reprovação |
| `response_rmr_state` e `rmr_state` diferentes de 0 | registro da sonda | F1, depois da execução | 0 não garante que o KPM chegue |
| `RMR [INFO] sends:` com os destinos | log de cada xApp | F1, antes da execução | sai a cada 31 s no começo e depois a cada 5 min; some quando o log gira |
| `[NLI] fim:` seguido de `corrupted double-linked list` | `logs/stdout.log` | F3 | sem a linha de fim, é outra falha |
| janelas decididas ≤ 1 | `ric/conferencia.json` | F1 e F2 | não distingue as duas |
| tempo desde a partida do WSL | `/proc/uptime` | prevenir F1 | valor baixo pede a conferência completa |
| `Updating Routes ... failed` isolado | log do RtMgr | nada | aparece também quando a tabela chegou |
| `bancada em ordem` | `bancada_ordem.sh` | pré-requisito | não vê F1 nem F2 |

Descrição: sinais avaliados nesta campanha, com o que cada um de fato mostra.

## 5. Especificação da ferramenta

### 5.1 Regras que ela não pode quebrar

1. **Guardar antes de corrigir.** Logs, eventos, estado dos pods e motivo são copiados antes de qualquer ação (F4).
2. **Não decidir validade.** Quem define o que vale e quantas tentativas existem é o pré-registro. A ferramenta só informa a classe.
3. **Não ler medidas de comparação.** Ela lê estado, contagens, códigos e hashes.
4. **Corrigir só entre execuções.** Durante uma simulação, ela apenas observa.
5. **Uma correção por falha.** Se o sinal não voltar ao normal, ela para e chama a pessoa.
6. **Falha desconhecida para a campanha.** Ela não testa correções por tentativa.
7. **Não mudar código, imagem, semente nem configuração** da campanha em curso.

### 5.2 Ciclo

1. **Observar:** ler os sinais da seção 4.
2. **Classificar:** aplicar as regras de 5.3, na ordem. Sem regra que sirva, a classe é `desconhecida`.
3. **Guardar:** copiar as provas para a pasta da ocorrência.
4. **Agir:** executar a ação da classe, se for automática.
5. **Confirmar:** reler o mesmo sinal que acusou a falha.
6. **Registrar:** gravar a ocorrência, com ou sem sucesso.

### 5.3 Regras de classificação e ação

| Ordem | Condição | Classe | Ação automática | Confirmação |
| --: | :-- | :-- | :-- | :-- |
| 1 | antes da execução: destino sem `OK` ou com falha em 75 s | F2 | recriar todos os componentes RMR, na ordem de 3.2 | `OK` de todos os destinos em até 6 min |
| 2 | antes da execução: pod que nunca mostrou os destinos | F1 | a mesma de F2 | destinos listados e `OK` |
| 3 | código 4 e simulação não iniciada | F4 | guardar o `.ordem`, conferir e partir de novo, até 3 vezes | bancada em ordem |
| 4 | código 250, janelas ≤ 1 e `rmr_state` 2 | F1 | parar a campanha, guardar, recriar e pedir aval | a da regra 2 |
| 5 | código 250 e janelas ≤ 1, sem `rmr_state` 2 | F2 | parar a campanha, guardar, recriar e pedir aval | a da regra 1 |
| 6 | código 250, com `[NLI] fim:` e erro de `malloc` | F3 | guardar o despejo; repetir, se houver tentativa | conferência válida |
| 7 | cópia com número de bytes diferente | F5 | copiar de novo, até 5 vezes | bytes iguais |
| 8 | qualquer outro caso | desconhecida | parar e guardar | decisão da pessoa |

Descrição: regras na ordem em que se aplicam. As de número 4 e 5 pedem aval porque gastam uma das duas tentativas.

**F3 em campanhas futuras.** Como os dados não mudaram, um novo pré-registro poderia aceitar a execução que quebrou depois do fim, se os arquivos estiverem completos e a conferência não acusar mais nada. A regra teria de ser escrita antes da campanha. **Ela não valeu para esta campanha.** Encerrar o programa com `_exit()` depois de gravar tudo também evitaria a quebra, mas esconderia o defeito; só depois de achar a origem.

### 5.4 Registro de cada ocorrência

Uma linha JSON por ocorrência, em `ocorrencias.jsonl`:

```json
{"quando": "2026-12-19T00:46:32-03:00", "execucao": "n1sbrc_S6_B0_seed18303", "tentativa": 1,
 "classe": "F3", "regra": 6, "sinais": {"codigo": 250, "janelas": 99, "fim_da_simulacao": true},
 "provas": "ocorrencias/20261219T004632_F3/", "acao": "repetir", "automatica": true,
 "confirmada": true, "segundos": 404}
```

### 5.5 Como testar sem o cluster

As execuções guardadas servem de casos de teste:

| Caso | Esperado |
| :-- | :-- |
| 3 tentativas do S7 18301 das 19:52 às 19:55 | F1 |
| tentativa do S7 `B0` 18301 das 20:55 | F2 |
| 8 tentativas do S6, do S1, do S0 e do S5 | F3 |
| log do RtMgr depois das 20:18 | reprovado |
| log vazio do RtMgr | reprovado |
| execuções válidas, incluindo a `n1diag_S7_B0_seed18299` | nenhuma falha |

Descrição: conjunto mínimo de teste. Uma execução válida classificada como falha reprova a ferramenta.

### 5.6 Ordem de construção

1. **Classificador**, que só lê, com os testes de 5.5.
2. **Registro e guarda de provas**, ligados ao `campanha_n1.sh`.
3. **Correções F1, F2 e F4**, levando a conferência de confirmações e a recriação completa ao `bancada_ordem.sh`.
4. **Prevenção:** manter o WSL ligado, conferir o disco e repetir a conferência depois de cada partida do WSL.
5. **Origem da F3**, pelos passos de 3.3.

Construído até 2026-12-23: só a conferência de confirmações e a recriação completa do passo 3 ([§3.7](#37-falhas-da-campanha-local-19-a-2112)).

## 6. Limites desta análise

- Um computador, um cluster k3s de 5 GB e cerca de 38 h de campanha. As taxas não valem para outra bancada.
- A origem da F3, a causa da F2 no RtMgr e a causa da F4 não foram encontradas.
- A recriação automática do roteiro foi acionada uma única vez numa falha real.
- As pilhas foram lidas sem `gdb`, procurando endereços de retorno. Os nomes de funções internas da `libc` não são confiáveis; os do ns-3 e do NORI vêm das tabelas de símbolos dos binários.

## 7. Onde estão as provas

Ficam no computador da campanha, fora do Git:

| Conteúdo | Local |
| :-- | :-- |
| Tentativas sem valor | `~/rdl/campanha-n1-f1/experiments/runs_failed` (WSL) |
| Tempos e códigos | `cluster-leve/resultados/n1/estado.tsv` |
| Despejos de memória | `cluster-leve/resultados/n1-despejos` |
| Leitores e pilhas | `cluster-leve/analise_falhas` |

Descrição: fontes dos números deste relatório.

Relacionados: achados [99, 101, 103, 105, 106 e 109](07_certificacao_e_achados.md), que tratam de outras falhas de rota e de bancada.
