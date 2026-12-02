# 21 — Demonstração: S8 com a RDL no SDL real

Execução de 2026-12-02 do cenário S8 (conflito de PRB entre xApps) pelo Near-RT RIC real, com o gNB do NORI, as xApps proponentes em pods e a RDL na `kpm-probe` gravando no SDL do RIC (DBaaS). Esta é a validação do SDL obrigatório (PR #8) antes de outras campanhas. O roteiro é um script só: [`scripts/demo_s8_validacao_sdl.sh`](../scripts/demo_s8_validacao_sdl.sh). A saída completa, sem cortes, está em [`assets/demo_s8_validacao_sdl/s8_validacao_20261202.log`](assets/demo_s8_validacao_sdl/s8_validacao_20261202.log).

Resultado em uma linha: **cadeia E2 completa pelo RIC, decisão da RDL-N1 num conflito direto, RIC Control com ACK correlacionado em 3,1 ms, 25 chaves novas da RDL no DBaaS do RIC e G0, G1 e G3 certificados. G4 não foi certificado**: o efeito na RAN deu `NOT_TESTABLE` porque o Control saiu cedo demais na simulação (§5.5).

Uma segunda execução no mesmo dia (`nori_S8_B3_seed9403`, §9) adiou o Control para a 12.ª Indication (6,21 s simulados). A série passou a cobrir as janelas, mas a vazão das fatias não mudou com as cotas: a regra v5 deu `INCONSISTENT`, a v6 deu `NOT_TESTABLE`, e o G4 continua não certificado.

## 1. O que a demonstração prova

| Afirmação | Onde se vê |
| :-- | :-- |
| O gNB simulado faz E2 Setup e Subscription com o RIC real (E2Term, E2Mgr, SubMgr, RtMgr) | PCAP SCTP e dissecação: `e2_setup=#002`, `subscription=#013` (§5.1) |
| A RDL decide a partir do KPM real e o Control sai por E2SM-RC | `kpm_t0=#082` → `control_request=#095`; evento `control_request` com `decision_source=H_RDL` (§5.2) |
| O NORI confirma o Control e a confirmação chega correlacionada à xApp | `control_ack=#096`, mesmo RICrequestID/RANfunctionID; `latency_ms: 3.096` (§5.3) |
| A RDL usa o SDL do RIC, sem armazenamento local de reserva | chaves `{iqos-xapp-rdl},*` no `statefulset-ricplt-dbaas-server-0`: 1 → 26 (§5.4) |
| A execução tem proveniência verificável | manifesto com `repo_git_sha` e `xapp_src_commit`, hashes, patches do lock, tshark concordando mensagem a mensagem (§6) |

## 2. Bancada

| Item | Versão nesta execução |
| :-- | :-- |
| Repositório | `35d3cd1` no branch [`bancada/sdl`](https://github.com/georgebarbosa3090/XApp-RDL-F1/tree/bancada/sdl): `feat/k8s-kubeadm` (`fda19c38`) + SDL obrigatório (PR #8) + detecção cumulativa dos patches do NORI (PR #10) |
| `src/` da xApp | `0452738` (`xapp_src_commit` do manifesto) |
| Cluster | Kubernetes v1.36.7 via kubeadm no WSL2 (Ubuntu 24.04), nó único 10.250.0.10 ([20](20_clusters_k3s_e_k8s.md)) |
| Near-RT RIC | O-RAN SC Release J; DBaaS 0.6.4; RtMgr 0.9.6 com o patch de rotas de ACK ([17 §6](17_ric_real_em_todas_simulacoes.md)) |
| RAN | NORI `8a30867` + patches 0001–0004 do lock, ns-3 3.42 (`ab4cce0`), 5G-LENA `78b7179`, E2AP v03.01, E2SM-KPM v03.00, E2SM-RC v03.01; imagem `ubuntu:22.04`, g++ 11.4 |
| xApps registradas no AppMgr | 13: `kpm-probe` (RDL-N1+N2) e 12 proponentes ou de apoio (`xapp-beamformer`, `-cco`, `-embb-throughput`, `-energysaver`, `-isac-radar`, `-load-balancer`, `-mro`, `-qslice`, `-ranslicer`, `-ts-adqp`, `-ts-original`, `-ue-scheduler`) |
| SDL | `ricsdl` 3.1.3 na `kpm-probe`, `DBAAS_SERVICE_HOST=service-ricplt-dbaas-tcp.ricplt`, namespace `iqos-xapp-rdl` |

## 3. Como reproduzir

No host do cluster, na raiz do repositório, com a bancada implantada ([18](18_implantacao_em_servidor.md), [20 §4](20_clusters_k3s_e_k8s.md)):

```bash
bash scripts/demo_s8_validacao_sdl.sh 9402 2>&1 | tee /tmp/s8_validacao.log
```

O script só lê o estado do cluster, exceto nos reparos que ele mesmo anuncia (reinício do E2Term, das xApps, do AD/QP e dos rApps, e registro dos tipos A1). Ele não reinstala charts. Os códigos de saída estão no cabeçalho do script.

## 4. Passo a passo, com os tempos de 2026-12-02

Horários locais (UTC−3); o manifesto usa UTC.

| Passo | Início | Duração | O que aconteceu |
| :-- | :-- | :-- | :-- |
| 1. Reparo pós-reinício | 09:32:06 | 14 s | tipos A1 20000, 20001, 20002, 21000 e 21001 registrados (`HTTP 201`); AD/QP e rApps reiniciados. Depois de um reinício do WSL o DBaaS volta vazio e perde os tipos A1 ([20 §9.2](20_clusters_k3s_e_k8s.md)) |
| 2. Espera do NORI | 09:32:20 | 166 min | o pod `nori-ns3` estava em reinício contínuo; ver §7 |
| 3. Ordem da bancada | 12:18:52 | 3 min 20 s | 11 falhas: o E2Term e 10 xApps tinham subido antes do RtMgr. `bancada_ordem.sh reparar` reiniciou o E2Term (tabela com `12001 -> E2Mgr` distribuída às 12:21:14) e as 10 xApps; a segunda verificação passou às 12:22:05 |
| 4. S8 | 12:22:12 | 3 min 26 s | 1 chave da RDL antes; simulação de 40 s simulados de 12:22:36 a 12:25:12; dissecação e veredito de efeito; 26 chaves depois |
| 5. Certificação | 12:25:38 | 1 s | `certify_chain.py --run nori_S8_B3_seed9402` |

Trecho do passo 3 (a primeira verificação; a saída completa está no log):

```text
[12:18:54] 2. E2Term subiu depois do RtMgr (registro do E2T no RtMgr)
  FALHA E2Term (09:20:34) é anterior ao RtMgr (09:20:44): reinicie o E2Term
[12:18:55] 4. xApps: subiram depois do RtMgr; AppMgr só com xApps que têm pod
  OK    registradas = com pod: kpm-probe xapp-beamformer xapp-cco xapp-embb-throughput ...
  FALHA xapp-beamformer subiu antes do RtMgr: reinicie a xApp
  ...
[12:19:00] 11 verificação(ões) falharam
[12:19:00] E2Term anterior ao RtMgr: reiniciando o E2Term
[12:21:21] tabela com 12001 -> E2Mgr distribuída às 12:21:14
[12:21:24] xApps anteriores ao RtMgr: reiniciando deploy/xapp-beamformer deploy/xapp-cco ...
[12:22:05] bancada em ordem
```

## 5. Resultado

### 5.1 Cadeia E2

Saída do passo 4, sem edição:

```text
[12:25:13] hashes.sha256 conferido (7 arquivos)
Cadeia: e2_setup=#002, subscription=#013, kpm_t0=#082, control_request=#095, control_ack=#096, kpm_t1=#107
tshark (TShark (Wireshark) 4.2.2 (Git v4.2.2 packaged as 4.2.2-1.1build3).): 1028 mensagens; concordância SIM
```

Mensagens E2AP no PCAP: 1 E2 Setup Request e 1 Response, 12 Subscription Request e 12 Response, 960 Indications, 21 Control Requests e 21 ACKs. A `kpm-probe` recebeu 78 Indications por RMR, e as 78 casam por sha256 com o PCAP.

### 5.2 Decisão da RDL

No primeiro Control, duas xApps disputavam a cota de PRB do mesmo gNB (`gnb_268_341_00000001#g0`):

| Proposta | xApp | Valor | Prioridade | Resultado |
| :-- | :-- | :-- | :-- | :-- |
| `embb_throughput-PRB_QUOTA-1` | `embb_throughput` | 80 | 60 | rejeitada: `LOST_ARBITRATION` ("lower utility or priority") |
| `ranslicer_greenran-PRB_QUOTA-2` | `ranslicer_greenran` | 90 | — | selecionada e atuada |

A RDL classificou o conflito como `DIRECT`. O roteamento hierárquico mandou a decisão para o nível N1 (família A, complexidade 1,0, "baixa complexidade"), com a N2 carregada (checkpoint `mappo_seed101`, sha256 `77f88301…`) mas sem precisar ser usada. O Control levou as cotas `sst 1: max_prb_ratio 90` e `sst 2: max_prb_ratio 10`. A xApp perdedora recebeu o resultado `NOT_SELECTED` por RMR. Ao longo da execução chegaram 23 propostas: 1 da `embb_throughput`, 1 da `ranslicer_greenran` e 21 da `isac_radar`.

### 5.3 Control e ACK

Do evento `control_outcome` da `kpm-probe`:

```text
outcome=ACK  control_seq=1  ric_requestor_id=1003  ric_instance_id=4  ran_function_id=300
correlated_with_request=true  latency_ms=3.096  sub_id_matches_own=true
```

O certificador confere a correlação de forma independente do codec da xApp: o Control Request #095 e o ACK #096 têm o mesmo RICrequestID e RANfunctionID (R12). Os 21 Controls do PCAP foram aplicados dentro da simulação.

### 5.4 SDL do RIC

```text
[12:22:12] chaves da RDL no DBaaS do RIC antes: 1
[12:25:38] FIM nori_S8_B3_seed9402 (código 0); chaves da RDL no DBaaS: 1 -> 26
     23 action_proposals
      1 conflict_
      1 decisions
      1 rejection
```

A chave anterior é uma proposta gravada às 09:31, antes da S8. A execução acrescentou 25: 22 `action_proposals`, o conflito, a decisão (`{"strategy": "TVS"}`) e a rejeição da `embb_throughput`, que guarda o vencedor (`winner_action_id: ranslicer_greenran-PRB_QUOTA-2`). Todas estão no `statefulset-ricplt-dbaas-server-0`, o mesmo DBaaS das outras componentes do RIC. Não existe armazenamento local de reserva.

### 5.5 Efeito na RAN

As duas regras (v5 e v6) deram `NOT_TESTABLE`. O motivo não é falta de efeito, mas falta de série para comparar: o Control foi aplicado em t = 2,277 s simulados, e a janela "antes" de 4 s seria [−1,72 s; 2,28 s]. A série de fatias começa em 0,5 s e só cobre 1,5 s dessa janela, menos que a metade exigida. Nos arquivos [`slice_effect.json`](../experiments/e2_dissection/nori_S8_B3_seed9402/slice_effect.json) e [`slice_effect_v6.json`](../experiments/e2_dissection/nori_S8_B3_seed9402/slice_effect_v6.json):

```text
control_apply_time_s: 2.277   window_before: [-1.723, 2.277]   window_after: [4.277, 8.277]
simulation_end_s: 39.5        realtime_lag_end_s: 111.628       controls_applied_within_simulation: 21
```

A simulação ficou 111,6 s atrás do relógio de parede: 40 s simulados levaram cerca de 151 s numa estação de 4 vCPUs.

### 5.6 Certificação

[`reports/certification/certificate_20261202T152539Z.md`](../reports/certification/certificate_20261202T152539Z.md):

| Gate | Veredito | Motivo |
| :-: | :-: | :-- |
| G0 | CERTIFIED | manifesto completo e versões do lock |
| G1 | CERTIFIED | KPM e subscrição |
| G2 | LOCAL_ONLY | decisão reprodutível coberta por testes unitários |
| G3 | CERTIFIED | RC Request/ACK correlacionados |
| G4 | NOT_CERTIFIED | cadeia completa decidida pela RDL-N1, mas efeito `NOT_TESTABLE` (§5.5) |
| G5 | BLOCKED | uma só execução; exige 30 pares (cenário, semente) nos quatro baselines |
| G6 | BLOCKED | exige G4 e G5 |

Regras da execução: R1–R6 e R8–R15 `PASS`. R7 deu `WARN` porque o lock fixa Ubuntu 20.04 e a imagem é 22.04 (achado 80 de [07](07_certificacao_e_achados.md)).

## 6. Evidência versionada

| Caminho | Conteúdo |
| :-- | :-- |
| [`experiments/runs/nori_S8_B3_seed9402/`](../experiments/runs/nori_S8_B3_seed9402/) | manifesto, `hashes.sha256`, PCAP SCTP do E2 (1028 mensagens), `flowmonitor.xml`, `slice_series.csv`, saída do ns-3 |
| [`experiments/e2_dissection/nori_S8_B3_seed9402/`](../experiments/e2_dissection/nori_S8_B3_seed9402/) | dissecação do PCAP (sem o codec da xApp), campos do tshark e vereditos de efeito |
| [`experiments/xapp_logs/nori_S8_B3_seed9402/`](../experiments/xapp_logs/nori_S8_B3_seed9402/) | eventos da `kpm-probe` (KPM, propostas, decisões, Controls, ACKs) e das 12 outras xApps |
| [`reports/certification/certificate_20261202T152539Z.*`](../reports/certification/certificate_20261202T152539Z.md) | certificado em JSON e Markdown |
| [`docs/assets/demo_s8_validacao_sdl/s8_validacao_20261202.log`](assets/demo_s8_validacao_sdl/s8_validacao_20261202.log) | saída completa do script |
| `experiments/{runs,e2_dissection,xapp_logs}/nori_S8_B3_seed9403/`, [`reports/certification/certificate_20261202T154821Z.*`](../reports/certification/certificate_20261202T154821Z.md) e [`s8_validacao_9403_20261202.log`](assets/demo_s8_validacao_sdl/s8_validacao_9403_20261202.log) | o mesmo conjunto para a segunda execução (§9) |

## 7. Ocorrência durante a demonstração: NORI em reinício contínuo

Entre 09:20 e 12:16 o pod `nori-ns3` reiniciou 46 vezes e nunca ficou READY. Depois do apt, o entrypoint saía com código 7 (`patch 0001-rc-control-ack.patch não se aplica`). A árvore do NORI estava correta, idêntica ao NORI `8a30867` mais 0001→0004. O defeito estava no teste de "já aplicado", feito patch a patch, que falha quando patches posteriores alteram as mesmas linhas (achado 82 de [07](07_certificacao_e_achados.md)). A correção (PR #10) entrou na bancada às 12:16 com `helm upgrade` e os mesmos valores. O pod novo ficou READY às 12:18 sem recompilar, e o script seguiu sozinho. Por isso o log começa no commit `04527382` e o manifesto registra `35d3cd1`.

## 8. Limites

- **Uma execução, um baseline (B3), uma semente.** Isto demonstra a cadeia e o SDL; não é resultado estatístico (G5).
- **Efeito na RAN não certificado** (G4): na 9402 o primeiro Control sai em ~2,3 s simulados, sem série antes dele. Na 9403, decidindo na 12.ª Indication, a série cobre as janelas, mas as cotas escolhidas (55/45 e depois 40/60) não alteraram a vazão, e os tetos ficam fora dos níveis em que a calibração da v6 viu restrição (§9).
- **Um Control por par de Indications** no modo `xapps` (até 20 por execução): a janela "depois" do primeiro Control pode incluir os seguintes. Na 9403 o segundo Control (40/60) foi aplicado em ~8,2 s, no início da janela.
- **Tempo real:** a simulação atrasou 111,6 s em 40 s simulados. Com o patch 0004 os Controls são aplicados no tempo simulado corrente, então o atraso não desloca a aplicação, mas limita a duração útil das execuções nesta estação.
- **Ambiente:** imagem `ubuntu:22.04` em vez da 20.04 do lock (R7 `WARN`). Execuções nesta base não se comparam às certificadas sem nova calibração.

## 9. Segunda execução: Control depois da 12.ª Indication (`nori_S8_B3_seed9403`)

Para ter série antes do Control, a `kpm-probe` passou a decidir a partir da 12.ª Indication, como nos pré-registros. Só mudou esse valor; os outros valores da release e o `src/` (`0452738`) ficaram iguais:

```bash
helm upgrade kpm-probe deploy/helm/xapp-kpm-probe -n ricxapp \
  -f <(helm -n ricxapp get values kpm-probe -o yaml) --set rc.afterIndications=12
bash scripts/demo_s8_validacao_sdl.sh 9403 2>&1 | tee /tmp/s8_9403.log
```

O repositório estava em `cd7dbbe` ([`bancada/sdl`](https://github.com/georgebarbosa3090/XApp-RDL-F1/tree/bancada/sdl), com o cache do apt do PR #9). O NORI já estava pronto e a bancada em ordem: o script foi do início ao fim em 4 min 46 s (12:43:36–12:48:22). A simulação rodou de 15:44:55Z a 15:47:56Z.

### 9.1 Cadeia, decisão e SDL

```text
Cadeia: e2_setup=#002, subscription=#008, kpm_t0=#174, control_request=#175, control_ack=#176, kpm_t1=#199
tshark (TShark (Wireshark) 4.2.2 ...): 1026 mensagens; concordância SIM
Control: enviado pela xApp=True; fonte da decisão=H_RDL; disparado pelo KPM_t0=True; ACK recebido pela xApp=True (ACK, correlacionado=True, 1.198 ms); cotas=[{'sst': 1, 'max_prb_ratio': 55, ...}, {'sst': 2, 'max_prb_ratio': 45, ...}]
[12:48:21] FIM nori_S8_B3_seed9403 (código 0); chaves da RDL no DBaaS: 27 -> 53
```

O primeiro Control (`trigger_kpm_seq: 12`) resolveu um conflito direto entre três xApps:

| Proposta | Valor | Prioridade | Resultado |
| :-- | :-- | :-- | :-- |
| `ranslicer_greenran` | 55 | 90 | selecionada (estratégia TVS) |
| `isac_radar` | 40 | 85 | não selecionada |
| `embb_throughput` | 80 | 60 | não selecionada |

Depois disso só a `isac_radar` continuou propondo (23 propostas de 40 %), e a partir do segundo Control (`trigger_kpm_seq: 16`) as cotas passaram a 40/60. Foram 20 Controls e 20 ACKs. O DBaaS terminou com 46 `action_proposals`, 2 conflitos, 2 decisões e 3 rejeições da RDL (somando as duas execuções).

### 9.2 Efeito na RAN

O Control foi aplicado em t = 6,215 s simulados. As janelas ficaram inteiras dentro da série: antes [2,21 s; 6,21 s], depois [8,21 s; 12,21 s].

| Fatia | Teto do 1.º Control | Vazão antes | Vazão depois | Previsão da v5 | v5 | v6 |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | 55 % | 151,488 Mb/s | 151,490 Mb/s | 137,4 Mb/s | não atendida | teto fora dos níveis que restringem (10–30 %) |
| 2 | 45 % | 151,488 Mb/s | 151,488 Mb/s | 128,0 Mb/s | não atendida | idem |

Veredito: **v5 `INCONSISTENT`** (a curva previa queda de 9 % e 15 %, e a variação foi 0,0 %) e **v6 `NOT_TESTABLE`**, que é a regra usada pelo G4. Arquivos: [`slice_effect.json`](../experiments/e2_dissection/nori_S8_B3_seed9403/slice_effect.json) e [`slice_effect_v6.json`](../experiments/e2_dissection/nori_S8_B3_seed9403/slice_effect_v6.json).

O que os dados mostram: nem 55/45 nem 40/60 alteraram a vazão das fatias nesta condição (300 Mb/s por UE, `E2Periodicity=1`). O segundo Control (40/60) já valia no início da janela "depois", então a janela mede a sequência de Controls, não só o primeiro. A simulação atrasou 137,9 s em relação ao relógio de parede.

### 9.3 Certificação

[`reports/certification/certificate_20261202T154821Z.md`](../reports/certification/certificate_20261202T154821Z.md): G0, G1 e G3 `CERTIFIED`; G2 `LOCAL_ONLY`; G4 `NOT_CERTIFIED` (`NOT_TESTABLE (v6-ratio-apply)`); G5 e G6 `BLOCKED`. R7 `WARN` (Ubuntu 22.04.5 em vez da 20.04 do lock); as outras regras `PASS`.

### 9.4 Comparação das duas execuções

| | 9402 | 9403 |
| :-- | :-- | :-- |
| `rc.afterIndications` | 4 | 12 |
| Control aplicado em | 2,28 s | 6,21 s |
| Cotas do 1.º Control | 90/10 | 55/45 |
| Vencedora | `ranslicer_greenran` (90) | `ranslicer_greenran` (55) |
| ACK | 3,1 ms | 1,2 ms |
| Série cobre as janelas | não | sim |
| v5 / v6 | `NOT_TESTABLE` / `NOT_TESTABLE` | `INCONSISTENT` / `NOT_TESTABLE` |
| G0, G1, G3 | certificados | certificados |
| G4 | não certificado | não certificado |

Para o G4, o primeiro Control precisa ter série antes dele (9403) e um teto dentro dos níveis calibrados da v6, como o de 10 % da 9402. Nesta bancada, a decisão sobre esse teto vem das propostas das xApps no momento: a mesma `ranslicer_greenran` propôs 90 % numa execução e 55 % na outra.
