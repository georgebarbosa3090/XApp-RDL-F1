# 07 — Certificação, conformidade e achados

Este documento reúne: [Parte A — Conferência do mapa de artigos para o SBRC 2027](#parte-a--conferência-do-mapa-de-artigos-para-o-sbrc-2027); [Parte B — Falhas da campanha da RDL-N1 e base para a correção automática](#parte-b--falhas-da-campanha-da-rdl-n1-e-base-para-a-correção-automática).

> Texto resumido em 2026-12-15; a versão completa, com o detalhe de cada achado, está no histórico do git (commit `9b153425`).

## 1. Versões de especificação

| Item | Codec v3 (`src/e2/v3/codec.py`): kpm-probe e interceptação | Despacho da `RDLxApp` (`src/e2/rc_encoder.py`) | NORI oficial (pilha E2 do projeto) |
| :-- | :-- | :-- | :-- |
| E2AP | v03.01 | v02.03 (alvo) | v03.01 |
| E2SM-KPM | v03.00 | v03.00 (alvo) | v03.00 |
| E2SM-RC | v03.01 (Style 2 / Action 6, cotas por fatia) | v01.03 (alvo), **não normativo** | v03.01 |
| Near-RT RIC | O-RAN SC Release J na bancada desde 2026-11-27 (Release I antes; [01 §B.2](01_componentes_e_fluxos.md)) | O-RAN SC Release J (alvo) | O-RAN SC Release I e J |

São dois caminhos de codificação. O **codec v3** é compilado do ASN.1 do NORI; a kpm-probe e a interceptação o usam, e G1, G3 e G4 foram certificados com ele. O **despacho da `RDLxApp`** (`ControlDispatcher` + `RCEncoder`) ainda usa um codificador próprio, sem certificação, que um nó E2 conforme rejeitaria. Até ele migrar, a RDL implantada pelo chart (modo `GOVERNANCE`) não comanda o NORI sozinha. Detalhes em [`compliance/HRDL_F1_COMPATIBILITY_PROFILE.md`](compliance/HRDL_F1_COMPATIBILITY_PROFILE.md) e [`e2/version-matrix.md`](e2/version-matrix.md).

## 2. Estado por interface

| Interface | Implementação | Verificação |
| :-- | :-- | :-- |
| Subscrição E2SM-KPM | REST do Subscription Manager (`SubscriptionParams`) + callback `/ric/v1/subscriptions/response` | testes com SubMgr simulado; não testada contra SubMgr real |
| RIC Indication (KPM) | decodificador local | *golden vectors* gerados pelo próprio codec (circular) |
| RIC Control (RC) | kpm-probe: codec v3 (E2SM-RC v03.01); `RDLxApp`: codificador local **não normativo**, envio RMR com MEID | kpm-probe: G3/G4 certificados com E2 real; `RDLxApp`: testes com RMR simulado, e um nó E2 conforme rejeitaria o formato |
| ACK / Failure / timeout | correlação por (nó, RAN Function, requestor, instância); rollback só em timeout | testes unitários |
| Descoberta E2 (RAN Function Definition) | não implementada | — |
| A1 | receptor de políticas ligado à decisão (pesos TVS/EEVS, limites do Refinement, regras entre células); tipos 20000, 20001, 20002, 21000, 21001 e 20008 | verificado na bancada em 2026-11-27: rApp → A1-PMS do Non-RT RIC → A1 Mediator (`ENFORCED`) → RMR 20010 → kpm-probe ([01 §B.3](01_componentes_e_fluxos.md)); na malha fechada nativa, a A1 é simulada no orquestrador |
| SDL | `SdlRepository` sobre o SDL do O-RAN SC (`ricsdl`); obrigatório, sem armazenamento em memória | testes contra o DBaaS real do RIC (CI e bancada); na bancada, a RDL grava no DBaaS da plataforma (06, Parte A, fora do repositório) |

O modo `O_RAN_INTEROP` bloqueia despacho e readiness enquanto o backend não declarar `protocol_interoperability_verified`.

## 3. Gates de evidência

Definidos em [`reproducibility/provenance_policy.yaml`](../reproducibility/provenance_policy.yaml) e avaliados por [`scripts/certification/certify_chain.py`](../scripts/certification/certify_chain.py).

| Gate | Exigência para `CERTIFIED` | Veredito atual |
| :-: | :-- | :-: |
| G0 | Manifestos completos e versões/commits iguais ao `versions.lock` | **PENDENTE**: agendado |
| G1 | Execução NORI elegível com E2 Setup, Subscription e Indication KPM externos, confirmados por dissecação independente do PCAP (R14) | **PENDENTE**: agendado |
| G2 | Decisão RDL-N1 funcional (testes) | LOCAL_ONLY |
| G3 | RIC Control e ACK/Failure externos correlacionados | **PENDENTE**: agendado |
| G4 | Cadeia KPM_t0 → decisão → RC → ACK → KPM_t1 com ordem temporal, Control decidido pelo RDL-N1 a partir do KPM_t0 (registro da xApp casado com o PCAP) e efeito na RAN coerente com as cotas por regra calibrada (`slice_effect.py`, veredito `CONSISTENT`) | **PENDENTE**: agendado; falta portar a regra de efeito para o NORI v3.00 |
| G5 | ≥ 30 sementes pareadas elegíveis por baseline B0–B3 com E2 | **PENDENTE**: agendado, depois do G4 |
| G6 | G4 e G5 certificados + reprodução independente | NOT_CERTIFIED (falta a reprodução independente) |

Descrição: exigência de cada gate e situação em 2026-12-23.

**Por que cinco gates voltaram a pendentes.** Eles tinham sido certificados em novembro e dezembro de 2026, no NORI anterior, com propostas do catálogo. Essas execuções e os certificados saíram do repositório ([06, Dados fora do repositório](06_metodologia_e_resultados.md#dados-fora-do-repositório)). Sem evidência conferível aqui, o veredito não se sustenta.

**Nova certificação.** São as campanhas 7 (G0, G1, G3 e G4) e 8 (G5) da [ordem do 06 §5.10](06_metodologia_e_resultados.md#510-rdl-n1-contra-b0-b1-e-b2-no-ric-real-2026-12-18-a-2026-12-20), no NORI v3.00 com xApps reais em malha fechada. Cada uma precisa de pré-registro antes de rodar.

**Gate operacional GA1: laço Non-RT fechado.** Não é avaliado pelo certificador: é conferido pela bancada
(`scripts/bancada_ordem.sh verificar`, passo 6) e pela aba `rapps` (docs/05 §2.11). Exige cinco condições:

1. o A1 Mediator com os tipos 20000, 20001, 20002, 21000, 21001 e 20008;
2. o A1-PMS com o `ric1` AVAILABLE;
3. os rApps prontos e publicando com HTTP 200/201;
4. a RDL registrando `a1_policy` com `applied: true`;
5. depois de um reinício do DBaaS, 1–4 continuam valendo sem reparo (DBaaS persistente); depois de um reinício da
   bancada inteira, voltam só com o `reparar`.

Estado:

- **Bancada: FECHADO em 3/12/2026, critérios 1–5** (achados 82 e 85; [09 §A.6](09_bancada_nori.md)).
- **Testbed: desbloqueado.** Falta repetir lá o `verificar` e o reinício do pod do DBaaS ([09 §A.6.6](09_bancada_nori.md)) e levar os rApps ao SMO do testbed.

**Regras do certificador por execução:** manifesto presente; origem explícita e elegível; `run_id` que não corresponda a gerador estatístico; campos obrigatórios; `run_status=SUCCESS` e `exit_code=0`; versões iguais ao lock; hashes conferindo; evidência bruta exigida (FlowMonitor e, no NORI, PCAP/RAW); fluxos recebidos; artefatos E2 por mensagem e correlação RC/ACK (só NORI); horários coerentes. No NORI, a dissecação do PCAP ([`e2_pcap_dissect.py`](../scripts/certification/e2_pcap_dissect.py)) só conta quando o tshark concorda mensagem a mensagem (R14 `PASS`).

**Guarda de segurança e PCAP E2** ([`contar_guarda_e2.py`](../scripts/certification/contar_guarda_e2.py), desde 2026-12-17; resultado local em `reports/certification/guarda_e2_cluster_local_20261217.json`). Por execução no RIC real, conta as propostas recusadas por motivo (`SAFETY` é a guarda, que age antes da arbitragem em `rdl_xapp.process_actions`) e confere cada RIC Control Request do PCAP contra o registro da kpm-probe, byte a byte. Os de ação são lidos de novo do PCAP com o codec da bancada v3 e conferidos contra os limites físicos de `src/e2/rc/control_parameter.py` (na cota de PRB, toda fatia da mensagem); um Control fora do registro conta como estranho. Nas 144 execuções válidas do cluster local (S5 `leve`/`leve2` e S8 com variações, 17/12): 1.814 propostas, 883 selecionadas e 931 recusadas por arbitragem, nenhuma pela guarda; 9.089 Control no PCAP (883 de ação, 813 de cota, 45 de handover e 25 de margem do A3, mais 8.206 marcas `DECISION_END`), todos no registro, nenhum fora dos limites, nenhum estranho e todos com ACK. Nesses cenários nenhuma xApp propõe valor fora dos limites, então a guarda não foi exercitada: o teste dela é o S7, em que a `rogue_xapp` pede 45 dBm e cota de 150 %.

O que **não** conta como evidência: origens `SYNTHETIC`, `MOCK`, `CODEC_TEST`, `LOCAL_GENERATOR`, `CAUSAL_FIXTURE`, `DISCRETE_EVENT_SIMULATOR`, `EMULATED`, `MANUAL`, `ESTIMATED`, `DEMO_RUN`; execuções geradas por scripts com RNG estatístico; mensagens E2 impressas pelo código do cenário; hashes gerados pelo próprio pipeline (provam integridade, não execução); decodificação pelo codec local (autoconsistência).

## 4. Registro de achados e correções (novembro de 2026)

| # | Achado | Situação |
| :-: | :-- | :-- |
| 1 | `rmr_send` do `ricxappframe` não aceita MEID; o código passava o nó como `retries`, o que falharia em todo controle real | corrigido: transporte com `rmr_alloc_msg(..., meid=...)` |
| 2 | Subscrição enviada como JSON pelo RMR (`RIC_SUB_REQ`) | corrigido: API REST do SubMgr com callback de notificação |
| 3 | Codec E2SM-RC fora da norma | documentado; modo estrito bloqueado; correção depende do ASN.1 oficial |
| 4 | Guarda de *slew-rate* nunca atuava (consultava um método inexistente) | corrigido: lê o estado confirmado da Perception; falha fechado sem fonte |
| 5 | Detecção de conflitos par a par, O(n²), sujeita a DoS | corrigido: eventos agrupados por alvo |
| 6 | `/ready` respondia 200 em `SUBSCRIBING` | corrigido |
| 7 | Transações e históricos sem limpeza (vazamento de memória) | corrigido |
| 8 | Rollback reaproveitava RICrequestID, ignorava o backend e disparava após `RIC_CONTROL_FAILURE` | corrigido |
| 9 | Vencedor final escolhido por prioridade, sobrepondo a utilidade TVS; incumbente reenviada | corrigido: arbitragem em dois estágios |
| 10 | Uma ação insegura vetava ações legítimas no mesmo conflito (S7) | corrigido: Safety Guard por proposta antes da arbitragem |
| 11 | Conflitos entre células não detectados (S4, S5) | corrigido na decisão em 2026-11-10 (achado 52); medido depois na campanha do pré-registro 08 (fora do repositório) |
| 12 | Commit NORI `9b64c12` do lock não existe; NORI exige ns-3.42 e E2 v3.01 | corrigido no `versions.lock` (perfis `nori` e `native`) |
| 13 | 210 execuções `S1_B0..B6` geradas com `numpy.random` e rotuladas como ns-3 | identificado; classificado pelo certificador como sintético; removidas do repositório (achado 45) |
| 14 | Cenários S0–S8 não alteravam a RAN; S0 e S4–S7 sequer anexavam UEs | corrigido para S0–S7 (`rdl-nr-common.h`); S8 removido e redefinido como o closed loop da bancada NORI (achado 39) |
| 15 | S8 imprime handshake E2 fixo (`TraceLifecycleE2`) | corrigido: `scenario_rdl_closed_loop_nori.cc` removido; o S8 roda só na bancada NORI, com E2 real (achado 39) |
| 16 | Cenários anulavam `--RngRun` com `SetSeed` próprio: sementes idênticas | corrigido no executor (`--seed`) |
| 17 | "Hashes divergentes" das execuções antigas eram conversão CRLF do Git | corrigido: `experiments/runs/** -text` |
| 18 | `scripts/setup_ns3.sh` recai em outras versões silenciosamente | documentado; instalação fixada no guia |
| 19 | `analysis/export_tables.py` contém resultados escritos à mão (ex.: 103,1 Mbps em S8) | removido do repositório (achado 45) |
| 20 | 5G-LENA v5.1 aborta em handover em massa (SRS sobreposto) | contornado com `--disableSrs=true` em S2, S4, S5 |
| 21 | PCAP E2 do NORI sem dissecação: mensagens não separadas por papel | corrigido: dissecador próprio + confirmação do tshark 4.2.2 (R14) |
| 22 | Exemplos do NORI instalam FlowMonitor mas não o gravam (R9/R10) | corrigido: variante `nori-rc-slicing-flowmon` gerada em `scratch/` pelo chart |
| 23 | RtMgr da Release I tem o A1 Mediator fixo; sem ele, a rota da subscrição estoura o prazo do SubMgr | corrigido: A1 Mediator incluído na receita |
| 24 | NORI ignora o *Event Trigger* da subscrição e reporta a cada `E2Periodicity` (padrão 10 ms) | documentado; execuções usam `--ns3::E2Interface::E2Periodicity=1` |
| 25 | RAN function 4 do NORI anunciada no E2 Setup com o OID do E2SM-KPM v3, embora a descrição CCC declare outro OID | documentado |
| 26 | NORI aplica o RIC Control E2SM-RC mas nunca envia RIC Control Acknowledge (só a CCC confirma) | contornado: patch `0001-rc-control-ack` no chart, listado com sha256 no lock e verificado por R6 |
| 27 | Critério de G4 aceitava qualquer cadeia com os seis papéis, inclusive um Control fixo sem decisão | corrigido: G4 exige `decision_source=H_RDL` e disparo pelo KPM_t0, ligados ao PCAP por sha256 |
| 28 | tshark 4.2 não disseca E2SM-RC v3 (OID `…1.3.2.3`) | documentado: confirmação independente limitada ao E2AP do Control/ACK |
| 29 | Cotas de PRB do Control não restringiram a carga do cenário (vazão inalterada) | confirmado na fase 4: sob 300 Mb/s, teto 20 % reduz a URLLC, teto 40 % não reduz a eMBB |
| 30 | KPM do NORI: `DRB.UEThpDl` sempre 0 (estatística PDCP no LCID 4 sem dados) e `RRU.PrbUsedDl` por UE calculado por símbolos OFDM | documentado: efeito medido na série do FlowMonitor por fatia (`slice_series.csv`) |
| 31 | KPM do NORI: `RRU.PrbUsedDl` do nó acima dos PRBs disponíveis; sinal de congestionamento sempre verdadeiro | documentado |
| 32 | KPM do NORI: nomes de métrica com `_`, fora do alfabeto de `PrintableString` | contornado na leitura (tipo equivalente em APER); codificação estrita |
| 33 | A expectativa da fase 4 tomou a parte da vazão como parte dos PRBs; o teto escolhido não restringiu | resultado negativo registrado; desenho v2 (fora do repositório) |
| 34 | Calibração da v2 (tetos 30/30) não restringiu nenhuma fatia | calibração inválida; avaliações não executadas, conforme o pré-registro |
| 35 | Calibração da v3 (30/70 e 70/30) também não; hipótese da soma 100 % refutada | idem; a leitura "não linear" foi superada pelo achado 36 |
| 36 | O Control do NORI só tem efeito quando o tempo simulado alcança o relógio de parede da chegada (~12 s depois). Com isso, a cota é linear (~3,8 Mb/s por ponto percentual) | exploratório; levou à janela ancorada na aplicação (v5) |
| 37 | O roteiro da v5 lia a prontidão no `kubectl logs`, que o k3s rotaciona; abortou a semente 3 antes de iniciá-la | corrigido (lê o arquivo de eventos); semente 3 executada, desvio declarado |
| 38 | O KPM sai em par (nó e UEs), e o E2Term pode trocar a ordem: "disparado pelo KPM_t0" saía falso | corrigido: o KPM_t0 precisa ser uma das entradas da decisão; a xApp aquece o RDL-N1 antes do primeiro KPM |
| 39 | S0–S7 só rodavam na pilha nativa, sem E2 | corrigido: porte para a bancada NORI (`src/closed_loop/catalog_loop.py`); só a cota de PRB no gNB 0 é atuável |
| 40 | Evidências e relatórios guardavam caminhos locais do computador | corrigido: `redact_local_paths.py` em 357 arquivos, hashes recalculados, nenhum dado medido alterado; um teste impede a volta |
| 41 | A regra v5 erra no teto de 30 %: prevê 91,45 Mb/s contra 113,98 medidos, porque interpola até um nível que já não restringe | regra não ajustada depois dos dados; resolvido no desenho v6 (fora do repositório), confirmado em sementes novas |
| 42 | Com a semente 1005, a vazão por UE é 75,74 Mb/s, metade das outras, e a curva em Mb/s absolutos não vale. A razão depois/antes por teto é a mesma nas duas bases | exploratório; regra relativa na v6 (30/30 `CONSISTENT`); a invariância (H6.4) não foi testada ali |
| 43 | Em 6 de 45 execuções NORI, a xApp perde o primeiro par de Indications, enviado antes de a rota RMR chegar | documentado; a decisão (12.ª Indication) não é afetada |
| 44 | O certificador rodava num venv sem PyYAML, e a política de proveniência não era carregada | corrigido; a campanha de 2026-11-09 foi certificada de novo |
| 45 | O repositório guardava dados sintéticos, números escritos à mão, relatórios antigos e scripts legados | removidos em 2026-11-09 (2.005 arquivos; o histórico do git os preserva) |
| 46 | A regra v6 precisava entrar no certificador sem reclassificar execuções antigas | corrigido: vale só para execuções posteriores ao pré-registro v6 (`V6_ADOPTED_FROM_UTC`); G4 com 53 cadeias |
| 47 | Desenho v7 (50 MHz): as 30 avaliações saíram `INCONSISTENT` pela v6. O teto age em PRBs absolutos: c % a 50 MHz equivale a c/2 % a 100 MHz | H6.4 refutada para mudança de banda; a v6 vale na banda da calibração |
| 48 | Baselines rápidos (B0) podiam decidir antes de a segunda Indication do par chegar (semente 5012 do G5) | corrigido: a xApp só decide com o par completo (`src/closed_loop/kpm_pairing.py`); 5/5 `CONSISTENT` na validação ao vivo. A corrida em si está coberta só por teste |
| 49 | O E2Mgr perde o registro do E2Term ("E2TInstance not found") e o NORI fica sem resposta ao E2 Setup (sementes 5028 e 5029; de novo em 3/12) | contornado: passo 2b do `bancada_ordem.sh` confere `/v1/e2t/list`, e o `reparar` reinicia o E2Term; pares repostos ([09 §A.5.6](09_bancada_nori.md)) |
| 50 | Instalar o Rancher no k3s da bancada encheu o disco C: e derrubou o WSL (RIC, NORI e xApp) | Rancher removido; `deploy_rancher.sh` exige 4,5 GB de memória livre. A observabilidade usa InfluxDB + Grafana |
| 51 | Depois de reinícios do WSL, os pods do RIC sobem fora de ordem, e o E2 Setup fica sem resposta | contornado: reinício em ordem (RtMgr, E2Mgr, E2Term); hoje feito pelo `bancada_ordem.sh` (achado 75) |
| 52 | Adequação ao testbed UFPA: a percepção por nó não via conflitos entre células, o A1 não chegava à decisão e não havia desligamento de célula ([relatório](../reports/avaliacao/adequacao_f1_f2_greenran_ufpa_20261110.md)) | corrigido: `INTER_CELL` (`HANDOVER_INTO_REDUCED_CELL`, `HANDOVER_PING_PONG`, `NEIGHBOR_SLEEP`; `src/core/inter_cell.py`), `CELL_STATE` sem capacidade padrão e política A1 aplicada (20000 e 20001). As campanhas anteriores não refletem isso |
| 53 | Quando uma resolução era rejeitada, todos os alvos eram bloqueados, inclusive o de uma ação já confirmada; a proposta concorrente passava sem oposição (G2) | corrigido: o alvo continua representado pela incumbente. Cronogramas do B3 em S0–S3, S6 e S7 iguais aos anteriores |
| 54 | No S4 nativo, a semente não altera topologia nem tráfego: 32,36 Mb/s antes do conflito em todas | registrado no pré-registro 08. São repetições idênticas, não réplicas |
| 55 | O EEVS por média prefere o subconjunto menor: no S13, o B3 desliga a célula em falha mas não admite o handover que evacua os UEs | resolvido pelos achados 63 e 66 (EEVS aditivo) |
| 56 | O A1-PMS 2.8.0 não lia o formato de tipo de política do A1 Mediator e deixava o RIC `UNAVAILABLE` | contornado com um adaptador próprio, depois substituído (achado 71) |
| 57 | Teste curto de S9–S15, G1 e G2: (a) a célula a −30 dBm derruba os enlaces, e os UEs se reconectam à vizinha; (b) em S12 e S14 o conflito não restringe; (c) no S10 a decisão do B3 aumentou o atraso | (a) documentação corrigida; (b) portadora reduzida em 2026-11-11 ([03 §2.4](03_cenarios_e_conflitos.md)); (c) a regra protege a cobertura, mas não considera a capacidade da célula de destino |
| 58 | Código sem uso na Fase 1 (MAPPO antigo, módulos que só reexportavam, quatro xApps de referência) | removido |
| 59 | Janela de decisão: a ação `CRITICAL` esbarrava na histerese de 1000 ms; propostas não atendidas sumiam sem motivo nem aviso; o `timestamp` era ignorado | corrigido: intervalo próprio de 100 ms com cota de 5 críticas/s, `critical_targets` na A1, registro de recusas (`GET /rejections`), aviso RMR 30001, adiamento opcional e validade de 1000 ms ([02, Parte A](02_modelo_de_decisao_h_rdl.md)) |
| 60 | O CI da Fase 1 estava vermelho (Pyright, verificadores de proveniência que esperavam arquivos removidos, cobertura de 83,5 %) | corrigido: verificadores alinhados à evidência atual; cobertura de 85,3 % |
| 61 | `analyze_conflict_runs.py` ignorava G1 e G2 sem aviso | corrigido no padrão de nomes; os relatórios anteriores não foram regenerados |
| 62 | Governança: propostas externas descartadas no modo estrito, e nada impedia uma xApp de mandar RIC Control direto ao E2Term | implementado em quatro níveis ([02, Parte B](02_modelo_de_decisao_h_rdl.md#parte-b--governança-hierárquica-das-xapps-sob-a-rdl)). NetworkPolicy verificada no cluster; interceptação com RMR real, não |
| 63 | EEVS aditivo (resposta ao 55), baseline `B3A`: muda a decisão só em S2, S13 e S15 | pré-registro 09: H10.1–H10.3 confirmadas; no S13, evacua a célula em falha e eleva a vazão em 5/5 sementes; em S2 e S15, vazão +6 % e atraso −63 % |
| 64 | Dois rApps escrevendo o mesmo campo da política A1 se sobrescreviam em silêncio | corrigido: mapa de donos (`RDL_A1_FIELD_OWNERS`), recusa com `ERROR` e recomendação do rApp GO (governança) ([02 §B.5.1](02_modelo_de_decisao_h_rdl.md)). A autorização forte depende da R1/CAPIF |
| 65 | Faltavam o RANSlicer, o EnergySaver e o ResourceOptimizer do GreenRAN, perfis de srsRAN e OAI, seleção de modelo da RDL-N2 e a procedência das xApps de terceiros | implementado (`src/greenran/`, `configs/testbed_ufpa/backends/`, `third_party/xapps/`, `AUTHORS.md`; [doc 10](10_testbed_greenran_energia_fatiamento.md)). Sem execução em RAN real |
| 66 | Troca do padrão do EEVS para `additive` | aplicada depois da campanha 10: `B3` e `B3A` aditivos, `B3M` por média. As execuções `B3` anteriores valem com média |
| 67 | O chart usava `RDL_MODE=governance`, valor não reconhecido, e a RDL subia com RMR simulado, sem receber propostas | corrigido: modos `OFFLINE_SIMULATION`, `GOVERNANCE` e `O_RAN_INTEROP`; valor desconhecido impede a partida. Não verificado na bancada |
| 68 | Os manifestos não indicavam código não commitado, e os do NORI não tinham commit | corrigido para as próximas execuções (`repo_git_sha_full`, `repo_dirty`, `xapp_src_commit`) e regra informativa R15. Elegibilidade inalterada |
| 69 | Os executores trocavam o relógio por *monkeypatch*, e B0–B2 estavam implementados em vários lugares | corrigido: relógio injetável, `process_actions` público e regra única em `src/core/baselines.py`. `test_schedule_replay.py` refaz os cronogramas registrados e confere o sha256 |
| 70 | Em S4, S12, S8/G5, S11 e S15, a semente não varia o resultado; H11.3 e H11.4 decorrem do cronograma fixo | registrado como ameaça à validade ([06 §8](06_metodologia_e_resultados.md)) |
| 71 | O A1-PMS do O-RAN SC já traz um cliente para o A1 Mediator (`A1MediatorAdapterI`); o adaptador do achado 56 era dispensável | corrigido: A1-PMS 2.8.1 com `customAdapterClass`; adaptador próprio removido ([01 §B.2](01_componentes_e_fluxos.md)) |
| 72 | O ACK do RIC Control ia para outra xApp: o E2Term usa o `ricInstanceID` como subid RMR, e o RtMgr 0.9.6 cria rotas de ACK para todas | corrigido ([01 §B.6.1](01_componentes_e_fluxos.md)): o Control usa o `ricInstanceID` da própria subscrição, e o RtMgr leva um patch. Verificado em `nori_S8_B3_rtmgrpatch_seed9305`: 27 Controls e 27 ACKs na xApp certa |
| 73 | O NORI agendava o Control no tempo de parede; com a simulação atrasada, os Controls caíam depois do fim (9305), sem efeito na RAN | corrigido no patch `0004-rdl-control-no-tempo-simulado` ([01 §B.6.2](01_componentes_e_fluxos.md)). Verificado em `nori_S8_B3_simtime12_seed9310`: URLLC de 151,49 para 37,46 Mb/s com teto de 10 %, `CONSISTENT` |
| 74 | Patches `0002` e `0003` aplicados à mão no pod, sem constar do `BUILD_INFO.json` nem dos manifestos (a 9305 declara só o `0001`) | corrigido: lock com `0001` a `0004`; patch no NORI só entra pelo chart |
| 75 | Três execuções seguidas sem cadeia E2 (9306 a 9308), por ordem de subida entre RtMgr, E2Term e NORI | corrigido: sequência no [04 §7.0](04_instalacao_e_operacao.md); `scripts/bancada_ordem.sh` verifica antes de cada execução e repara |
| 76 | O resultado das propostas (RMR 30001) ia a todas as proponentes ou a uma que não era a autora | corrigido ([01 §B.6.3](01_componentes_e_fluxos.md)): a RDL responde à origem por *wormhole*. Verificado em `nori_S8_B3_res30001_seed9311` |
| 77 | Bancada em Kubernetes upstream (kubeadm) ao lado do k3s | implementado: `install_k8s_kubeadm.sh` e `cluster_mode.sh` ([04, Parte C](04_instalacao_e_operacao.md#parte-c--bancada-em-k3s-ou-em-kubernetes-kubeadm-duas-modalidades-de-cluster)) |
| 78 | Os Services do chart `iqos-xapp-rdl` não seguiam o nome `service-ricxapp-*` usado pelos outros componentes | corrigido: Services renomeados |
| 79 | A1-PMS em reinício contínuo no kubeadm: o JDK 17 falha na leitura do cgroup v2 | corrigido: `-XX:-UseContainerSupport` no chart `a1pms` |
| 80 | O chart `nori-ns3` parava no PPA do gcc-11, inacessível na rede da estação | contornado: `toolchain.gcc11Source: distro` com `image: ubuntu:22.04`. Execuções nessa base não são comparáveis às certificadas sem nova calibração |
| 81 | Primeira cadeia E2 com o Release J e a bancada completa (`nori_S8_B3_seed9401`); a documentação omitia `RC_MODE=xapps` | **G1 e G3 certificados**; G4 não (efeito `INCONSISTENT`). Documentação corrigida. Evidência local, não versionada |
| 82 | Laço Non-RT aberto (3/12/2026): sem persistência no DBaaS, um reinício apagou os tipos A1, e os rApps saíam com erro | corrigido: passo 6 do `bancada_ordem.sh` e rApps que republicam em vez de sair ([09 §A.6](09_bancada_nori.md)) |
| 83 | `DRB.UEThpDl` valia a carga oferecida (308,8 Mb/s), não a vazão entregue | corrigido no patch 0005: 152,0 Mb/s por UE contra 151,49 do FlowMonitor ([09 §A.5.5](09_bancada_nori.md)) |
| 84 | E2 Setup perdido logo depois de reiniciar o E2Term, que ainda não tem rota para o E2Mgr | corrigido: passo 3b do `bancada_ordem.sh` ([09 §A.5.6](09_bancada_nori.md)) |
| 85 | O chart `dbaas` do ric-dep não tem persistência: um reinício apaga tipos e políticas A1, RNIB, subscrições e estado da RDL | corrigido sem alterar o chart: pós-renderizador com PVC e AOF, padrão no `deploy_ric.sh` ([09 §A.6.6](09_bancada_nori.md)) |
| 86 | Pod `nori-ns3` em reinício contínuo: o teste de "patch já aplicado" era feito patch a patch e falhava com os quatro aplicados | corrigido (2026-12-02): detecção cumulativa; conferência em `scripts/conferir_patches_nori.sh` |
| 87 | Duas execuções simultâneas com o Traffic Steering misturavam mensagens: o `ts_xapp` usa a porta RMR 4560 fixa, e as duas filas da `cl_pr11` rodavam na mesma rede. Atingiu as 22 execuções com o TS (S2, S4 e S5). Nenhuma campanha anterior teve execuções simultâneas com o TS | corrigido (2026-12-15): porta própria por execução, trocada no `bind()` por `xapps-originais/ts/porta_rmr.c`, sem alterar o original; o driver recusa porta com mais de um processo em escuta. As 22 execuções não servem para comparar braços (pré-registro 11 §7, fora do repositório) |
| 88 | Na malha fechada, a regra de SLA do rApp RO nunca atuava: o orquestrador passava `thp_mbps`/`delay_ms`, e o rApp lia `embb_thp_mbps`/`embb_delay_ms`. O relatório da RDL não era entregue, o que também desligava as regras de arbitragem perdida e de conflito implícito. O alvo fixo de 30 Mb/s não valia nos cenários sem câmeras | corrigido (2026-12-15): nomes, relatório, alvo de 90 % da oferta e KPI médio do período ([10 §4](10_testbed_greenran_energia_fatiamento.md)). Execuções anteriores têm o rApp no perfil fixo da noite e não são comparáveis às novas sem declarar a mudança |
| 89 | No RIC, a RDL esvaziava a fila de pedidos das xApps a cada segundo quando o E2Mgr ainda listava como desconectada uma célula de outro cenário; o pedido que chegasse nesse instante se perdia, sem recusa registrada. Ocorre em cenário com menos células que o anterior. Na campanha `nori3`, perdeu 1 pedido da qSlice no S1, semente 9901 (2 recebidos, 1 decidido); nas outras 16 execuções conferidas, recebidos = decididos | **corrigido, implantado nas duas filas e refeito (2026-12-16, commit `c3bbebb7`):** a fila só é esvaziada quando a célula em uso desconecta (`kpm_probe.py`), e `conferir_nori3.py` invalida a execução em que recebidos ≠ decididos. Repetido o S1 9901: 1 recebido, 1 decidido, 1 ACK |
| 90 | EnergySaver: quando a RDL recusa o pedido de **restaurar** a potência (histerese de 1 s), `on_result` apaga a potência anterior (`tx_before`), e a xApp não tenta restaurar de novo. Cada ciclo de carga baixa desce mais 3 dB. Na campanha `nori3`, no S1, a potência foi de 4 para −2 dBm (semente 9902) e para −8 dBm (9904 e 9905) | **corrigido, implantado nas duas filas e refeito (2026-12-16, commit `c3bbebb7`):** recusada a restauração, a EnergySaver guarda a potência anterior e repete o pedido na próxima janela com carga (`energysaver_greenran.py`, teste `test_energysaver_asks_again_after_refused_restore`). Repetidos S1 9902, 9904 e 9905 e S3 9904: a potência termina em 4 dBm e recebidos = decididos. Efeito novo: como a xApp insiste, os pedidos, conflitos e recusas aumentam (S1 9902: 38, 49 e 24), e a potência oscila entre 4 e 1 dBm, puxada pela queda de uso do achado 93 |
| 91 | O atraso da URLLC que a qSlice lê no KPM (`DRB.RlcSduDelayDl`, medido no RLC) fica bem abaixo do atraso fim a fim. No S3 da campanha `nori3`, o pior atraso fim a fim passou de 10 ms em 44 de 44 janelas das sementes 9902, 9903 e 9905, e o KPM mostrou até 10 ms em 43, 44 e 44 delas: a qSlice não reagiu, ou só reagiu depois do fim do tráfego. No S1 a diferença aparece em 0 a 5 de 94 janelas (58 na semente 9901) e no S2 em 0 ou 1 | **aberto (2026-12-16):** a causa não foi identificada. Comparar, por UE, o atraso do RLC com o fim a fim e ver em que camada está a diferença, antes de mudar a medida ou o limite da xApp |
| 92 | A regra `HANDOVER_INTO_REDUCED_CELL` trata aumento de potência como redução: `reduces_cell` (`src/core/inter_cell.py`) só compara o valor pedido com `low_power_threshold_dbm` (10 dBm), sem olhar a potência atual. Na bancada NORI as células partem de 4 dBm, então todo aumento da CCO até 10 dBm entra em conflito com uma troca de célula para o mesmo destino. Como a troca vale até outra substituí-la (`handover_hold_s` vazio), o bloqueio não vence. Na campanha `nori3`, S4 semente 9902, uma troca em 0,2 s causou 30 conflitos e 29 recusas, e a gNB 1 ficou em 7 dBm em vez de 10 | **corrigido (2026-12-16):** a proposta só conta como redução se for menor que a potência atual, e a potência confirmada, se estiver abaixo da inicial (`_lowers_power`, teste `test_only_a_power_reduction_conflicts_with_a_handover`). Sem esses valores vale só o limiar, como antes. Implantado, e o S4 9902 refeito (commit `4bc667bb`): nenhum conflito, nenhuma recusa, e a gNB 1 chegou a 10 dBm. As outras quatro sementes do S4 não tiveram conflito, quarentena nem teto de prioridade, então a correção não as altera. No `s6e_p1` S6Ex04 9901, os 6 conflitos entre células são reduções reais. Pendente: rever as campanhas antigas com CCO e troca de célula |
| 93 | No S4 da campanha `nori3`, o número de UEs conectados cai por cerca de 1 s a cada 12 s e volta (por exemplo, de 37 para 29 na semente 9901), nas cinco sementes e sem comando da RDL no período. No S1, sementes 9902, 9904 e 9905, o uso de PRB cai por uma única janela de 0,2 s a cada 2,4 s (de cerca de 15 % para 5 a 8 %), e a EnergySaver reage a ela baixando a potência | **aberto (2026-12-16):** causa não identificada; verificar se as duas quedas têm a mesma origem (12 s são cinco períodos de 2,4 s) |
| 94 | A quarentena e o teto de prioridade enviados pelo rApp GO (A1 20000) não valem na decisão por janela. `WindowBaseline`/`HrdlStream` (`src/closed_loop/window_decision.py`) chama `RDLxApp.process_actions` direto, e a conferência fica na entrada de propostas (`_enqueue` e `XAppRegistry.authorize`, `src/rdl_xapp.py`). A política é recebida e aparece em vigor, mas a xApp isolada continua atendida. Na campanha `nori3`, S7 semente 9901, a quarentena da Rogue entrou em vigor em 13,0 s, e os pedidos dela de 5 dBm em 14,2 e 20,2 s foram aceitos e aplicados. O mesmo caminho é usado na malha nativa; os testes só conferem que a política chega | **corrigido (2026-12-16):** `process_actions` passa pela mesma conferência da entrada por RMR (`_admit`), com recusa `UNAUTHORIZED` (teste `test_quarantine_and_priority_cap_hold_in_the_window_decision`). Implantado, e S7 refeito com 5 sementes (commit `63d83f5e`): com a quarentena em vigor, nenhum pedido da Rogue foi aceito |
| 95 | Depois de um reinício abrupto do Ubuntu (16/12), a primeira execução da fila 2 (`nori3` S7, semente 9902) parou em 180 s sem simular: o SubMgr respondeu com sucesso às três assinaturas KPM de cada gNB, mas só uma por gNB chegou ao NORI. A execução seguinte, na mesma fila, recebeu as seis. Hipótese, não confirmada: o SubMgr restaurou do SDL assinaturas da execução interrompida e respondeu sem reenviar ao nó | **aberto (2026-12-16):** depois de queda do cluster, reiniciar o SubMgr com o estado limpo antes da primeira execução e confirmar a hipótese. A execução perdida foi refeita. Em 16/12 o mesmo sintoma voltou na fila 2 (S6Ex02 9901: faltaram as assinaturas das gNBs 3 e 4, que o S7 não usa), e as execuções seguintes receberam todas sem reinício do SubMgr |
| 96 | A coleta dos registros das xApps (`scripts/run_nori3.sh`) usava `kubectl exec … cat`, que pode cortar o fim da saída sem erro: na `nori3` S7 9902 refeita, vieram 114 das 124 janelas, e a conferência reprovou uma execução boa | **corrigido (2026-12-16):** a coleta compara o número de bytes com o arquivo do pod e repete até 5 vezes; se continuar diferente, a execução falha. O registro da 9902 foi copiado de novo do mesmo arquivo: o trecho antigo é idêntico, e a conferência passou com 124 janelas |
| 97 | Em 17/12, às 1h34, o contêiner do SDL (`dbaas`) da fila 2 foi encerrado (código 137, com recriação do pod) no meio do `s6e_p1` S6Ex02 9901; o E2Mgr e o A1 Mediator falharam na verificação de vida e reiniciaram em seguida. A RDL ainda decidiu mais três janelas. Em t = 21,2 s as quatro gNBs enviaram o KPM e o E2Term confirmou a recepção no SCTP, mas a medida não chegou à sonda, e a simulação parou depois de 30 s sem decisão | **aberto (2026-12-17):** não se sabe o que encerrou o contêiner (sem registro de falta de memória) nem onde o KPM parou entre o E2Term e a sonda. O computador estava com o processador a 94 % por programas de acompanhamento já encerrados (29 % depois). A execução foi invalidada pela conferência e será refeita |
| 98 | A primeira decisão depois de implantar as xApps e a sonda leva de 1,8 a 10,6 s (`nori3` e `s6e_p1`); nas execuções seguintes com os mesmos pods, leva de 12 a 232 ms. A simulação espera a resposta, então o resultado não muda, mas numa rede real seria um atraso. Nenhuma decisão saiu pela regra de tempo esgotado | **aberto (2026-12-17):** o padrão indica carga inicial do processo (bibliotecas, modelo e conexões), ainda não medida por etapa. Aquecer a decisão antes de a sonda se declarar pronta |
| 99 | Quando o E2Mgr reinicia depois do E2Term, o RMR do E2Term fica preso à ligação antiga e o E2 Setup das gNBs não chega ao E2Mgr. A bancada parecia em ordem, porque o E2Mgr lê do SDL a instância do E2Term e a lista. Em 17/12, depois do achado 97, duas tentativas do `s6e_p1` S6Ex02 9901 pararam em 180 s com "E2 Setup não concluído" | **corrigido (2026-12-17):** `bancada_ordem.sh` confere que o E2Term subiu depois do E2Mgr (passo 2c) e, no reparo, reinicia o E2Term. Testado nas duas filas: aprovou a fila 1 e acusou a fila 2 |
| 100 | Na bancada NORI, a potência das células ainda não chegou às xApps na primeira janela (`ran_state` vazio em 98 de 102 registros de `nori3` e `s6e_p1`; presente em todos a partir da segunda). Sem ela, a Beamformer supunha potência nominal de 37 dBm (`bf_nominal_tx_dbm`) e pedia 40; a RDL aceitava, por estar dentro dos limites. Nos degraus de 6, 8, 10 e 12 xApps do `s6e_p1` 9901, células de 4 dBm passaram a operar de 37 a 43 dBm, e os conflitos e a vazão desses degraus não representam o cenário | **corrigido no código (2026-12-17):** sem a potência medida a Beamformer não propõe, como a CCO já fazia (teste `test_beamformer_waits_for_the_first_power_measurement`). S1 a S4, S7 e os degraus de 2 e 4 não usam a Beamformer. Pendente: refazer os quatro degraus. A EnergySaver ainda tem alvo fixo de 30 dBm quando não há medida, mas só decide depois de 5 s |
| 101 | No degrau de 12 xApps do `s6e_p1` 9901 (52 assinaturas KPM quase simultâneas), as duas tentativas de 17/12 perderam medidas da primeira janela. Na primeira, a MRO recebeu só o KPM da gNB 1, e a RDL decidiu sem o aviso dela; na segunda, a janela esgotou os 30 s e a simulação parou. Na segunda, o E2Term registrou 39 envios com `RMR_ERR_NOENDPT`: a simulação começa quando a última assinatura chega às gNBs, antes de o E2Term carregar as rotas de todas. A conferência reprovou as duas | **corrigido no código (2026-12-17):** no modo `window`, a sonda, cuja assinatura libera a simulação, assina 5 s depois da última conexão de gNB (`kpm.subscribeDelayS`; teste `test_probe_subscribes_only_after_the_last_node_settles`). Não altera o NORI nem o tempo simulado. Pendente: confirmar numa execução com 12 xApps |
| 102 | O `execution_manifest.json` do NORI registrava `"runtime": "kubernetes (k3s) pod"` como texto fixo, também nas execuções feitas no Kubernetes do kubeadm (todas as de `nori3` e `s6e_p1` até 2026-12-17). O dado não entra em nenhuma análise, mas a proveniência do cluster estava errada | **corrigido (2026-12-17):** o `run_nori3.sh` passa a versão do kubelet do cluster ativo (`RDL_CLUSTER`), que no k3s traz `+k3s`. Os manifestos já gravados não foram alterados, porque fazem parte da evidência com hash |
| 103 | No NORI v3.00, a simulação partia cerca de 0,4 s depois das assinaturas, antes de o RtMgr entregar as rotas delas ao E2Term, que descartava o KPM do início com `RMR_ERR_NOENDPT`. No S5 N12, a semente 17101 falhou duas vezes num k3s de 5 GB: 13 mensagens perdidas e uma janela decidida sem o aviso de todas as xApps; 18 mensagens perdidas e aborto na primeira janela, sem fim de decisão em 30 s | corrigido (2026-12-16): o patch 0008 espera 10 s de parede depois das assinaturas. Com ele, 9 execuções válidas do S5 N12, com 149 janelas cada e nenhuma sem aviso. A espera é fixa, não confere a chegada das rotas: um RtMgr mais lento que isso ainda perderia mensagens |
| 104 | No S5 pelo RIC, o MAPPO não decidiu nenhum conflito: os 23 indiretos de 9 execuções N12 (família M, margem do A3 já em vigor × handover do Load Balancer) subiram à RDL-N2 e voltaram à RDL-N1 como fora do escopo, porque o modelo só cobre a disputa direta de teto de PRB. Não havia como coletar dados para treinar outra família: a decisão por janela no RIC recusava o `N12X` e as políticas de família | **parcial (2026-12-16):** o RIC aceita os dois e grava o registro que o extrator da Fase 2 lê ([09](09_bancada_nori.md#decisão-da-rdl-a-cada-janela)). Falta coletar, treinar a família M e só ligar a política se ela superar a RDL-N1. Como a margem já está em vigor, segurá-la não muda a rede, e só um sexto dos sorteios trazia o dado que falta, o handover segurado; o sorteio novo da Fase 2 (docs/07 §12 de lá) leva isso à metade |
| 105 | Na validação do pré-registro 16 (17/12, semente 18100), a S8Dx04 e a S8Ex04 pararam com "E2 Setup não concluído em 180 s". O E2Term usava a tabela de rotas inicial da imagem, sem a 12001 (E2 Setup) nem a 1102 (resposta ao keep-alive): os envios do RtMgr a ele falhavam. Sem resposta por 6 min, o E2Mgr apagou a instância. A bancada dizia estar em ordem, porque conferia a tabela que o RtMgr enviou, e não a que o E2Term aceitou | **corrigido na detecção e na recuperação (2026-12-17):** o `bancada_ordem.sh` confere o `router.txt.stash` do E2Term (passo 3c), e o `reparar` recria o RtMgr quando recriar o E2Term não basta, como nas duas tentativas daquele dia. **Causa do defeito no RtMgr não encontrada:** reiniciar as xApps ou trocar as do S5 pelas do S8 não o reproduziu |
| 106 | No pré-registro 16 (17/12), o notebook suspendeu no meio da `s8rm_S8_N12RM_seed18104` (tampa ou botão, das 14:43 às 15:46), e a simulação abortou na janela de 38 s sem resposta em 30 s. A repetição terminou, mas só 2 das 39 janelas foram decididas: um KPM atrasado da execução morta, da janela de 38 s, chegou à kpm-probe 6 s depois de ela encerrar a execução. Ele virou a primeira janela da execução seguinte, que teve as janelas anteriores recusadas como já fechadas (`kpm_outside_window`). A conferência reprovou as duas | **corrigido no código (2026-12-17) e coberto por teste de unidade; no RIC real o caso ainda não se repetiu:** entre execuções, sem nó ativo, a sonda descarta o KPM atrasado e registra `kpm_late`. Só atinge a execução que vem logo depois de uma que morreu no meio |
| 107 | Na decisão por janela no RIC, a "ordem de chegada" era alfabética. Todas as propostas da janela recebem o mesmo instante, e `ric_windows.py` desempatava pelo id, que começa pelo nome da xApp. O `B1` escolhia sempre a primeira em ordem alfabética, o `B0` aplicava nessa ordem, e os empates do `B2` seguiam a mesma regra. Encontrado em 18/12, ao escrever o pré-registro 17, antes de esses braços rodarem no NORI v3.00 | **corrigido no código (2026-12-18):** a proposta leva `arrival`, a ordem de recepção no RMR dentro da janela, que vai para o registro e vale para todos os braços (`test_arms_without_rdl_follow_the_order_of_arrival`). Na RDL-N1 a escolha não mudou: em 15 janelas gravadas com mais de uma proposta (23 execuções), a ordem inversa deu o mesmo resultado. A malha nativa continua com o desempate pelo id, porque nela não há recepção. **Conferido no RIC real em 2026-12-18** (`n1sbrc_S8_B*_seed18300`): em 3 das 4 execuções, a primeira a chegar não era a primeira em ordem alfabética |
| 108 | No S7, sem a guarda da RDL, a cota de 150 % pedida pela Rogue levantava erro no codificador E2SM-RC, que só aceita de 0 a 100. A sonda tratava o erro como falha da janela (`window_error`), e a simulação parava: nenhum dos braços `B0` a `B2` chegaria ao fim. Encontrado em 18/12, antes de rodar | **corrigido no código (2026-12-18):** o valor que o modelo de serviço não representa (`ValueNotEncodable`) fica em `not_actuated`, com `code: NOT_ENCODABLE`, não é enviado, e a simulação segue. A regra é a mesma em todos os braços, e a conferência conta esses casos em `nao_codificaveis`. Qualquer outro erro de codificação continua invalidando a execução. Potência de 45 dBm cabe na mensagem e sai para a RAN quando não há guarda. Testes em `test_ric_windows.py`. **Conferido no RIC real em 2026-12-18** (`n1sbrc_S7_B*_seed18300`): `B0`, `B1` e `B2` chegaram ao fim, com 4 pedidos não codificáveis em cada um |
| 109 | Em 18/12, as três primeiras tentativas da campanha do pré-registro 17 (S7, semente 18301) pararam na primeira janela. O WSL tinha desligado por ociosidade e religado minutos antes. A `kpm-probe` ficou sem a tabela de rotas do RtMgr: recebia o KPM, mas não conseguia enviar o fim de decisão nem responder às políticas A1 (RMR 2, sem destino). O `bancada_ordem.sh` dizia "bancada em ordem", porque só confere a tabela do E2Term (achado 105) | **contornado na campanha (2026-12-18):** o `campanha_n1.sh` só começa uma execução quando o RMR da sonda e de cada xApp lista os destinos no próprio log, e recria o RtMgr se preciso. Ele também para se a simulação cair na primeira janela. Às 20:55 a falha se repetiu com essa conferência aprovada: a tabela estava lá, mas o RtMgr 0.9.6 tinha perdido as confirmações às 20:18, no meio de muitos envios seguidos, e nenhuma voltou mais com `OK`. Nesse estado a execução pode falhar ou não: a `n1diag_S7_B0_seed18299` foi válida. O `bancada_ordem.sh recriar` não conserta, porque mantém o SubMgr, o E2Mgr e o A1 Mediator. Parar todos os que falam RMR e subir o RtMgr primeiro consertou (385 de 385 confirmações com `OK` em duas execuções). O roteiro agora exige essas confirmações e faz essa recriação; ela foi acionada uma vez, em 19/12, às 19:16, e as 20 execuções seguintes foram válidas. Falta levar as duas coisas ao `bancada_ordem.sh`, depois da campanha. **Hipótese, não provada no código:** o RtMgr perde o pareamento entre envio e resposta quando uma resposta passa do limite de 200 ms. **Em 2026-12-23** a recriação falhou duas vezes seguidas, antes da campanha do pré-registro 19: o RtMgr confirmava tudo com `OK` até a sonda e as oito xApps se registrarem ao mesmo tempo, e se perdeu nesse instante. O roteiro passou a subir uma por vez, cada uma depois do `OK` da anterior, e as nove confirmaram na primeira tentativa. Falta levar isso ao `bancada_ordem.sh recriar-rmr` |
| 110 | Na campanha do pré-registro 17 (19 e 20/12), oito execuções (S1, S6, S0 e S5) simularam até o fim e o programa do ns-3 quebrou ao encerrar (`corrupted double-linked list`, SIGABRT). Os despejos mostram a thread principal em `free()`, cada vez num ponto diferente, o que indica memória corrompida antes. Os resultados da simulação são iguais aos da repetição com a mesma semente | **aberto:** pela regra, a execução não vale e é repetida; as oito repetições foram válidas. Na do pré-registro 19 (23 e 24/12) houve mais quatro quebras, todas no `B2`, em 14 execuções dele que simularam até o fim; nenhuma em 12 do `B3`. Origem não encontrada. Análise, sinais e próximos passos em [§B.3.3](#b33-f3-o-ns-3-quebra-ao-encerrar) |
| 111 | Na decisão por janela no RIC, a recusa chegava à xApp sempre como `NOT_SELECTED`, embora a RDL registrasse o motivo (trava, arbitragem, guarda ou quarentena). A xApp não tinha como saber se devia esperar ou desistir. Encontrado em 23/12, ao conferir o diagrama de sequência com o código; valeu para todas as campanhas no NORI v3.00, inclusive a do pré-registro 17 | **corrigido no código (2026-12-23) e coberto por teste:** a mensagem 30001 leva o motivo registrado; `B1` e `B2`, que não registram motivo, continuam com `NOT_SELECTED`. As xApps atuais não usam esse campo para decidir, então o comportamento delas não muda. **Falta** elas o usarem para recuar |
| 112 | Na campanha local de 19 a 21/12, duas execuções foram decididas sem o aviso de uma xApp: S5 `B0` 9901 (36 de 149 janelas, `load_balancer`) e S6Ex02 `B0` 9904 (149 de 149, `qslice`). As xApps não receberam parte do KPM: a `qslice` não recebeu nenhum da célula 1, e a `load_balancer` recebeu 760 dos 1003. As assinaturas constavam como feitas, e o `bancada_ordem.sh` dizia "bancada em ordem". A perda da rota no RtMgr (achado 109) é a causa provável, não provada | **detecção corrigida (2026-12-23):** o passo 4b do `bancada_ordem.sh` exige a confirmação de rota de todos os destinos, `recriar-rmr` refaz todos os componentes RMR na ordem, e a sonda para depois de 10 janelas seguidas sem aviso (`RC_MAX_MISSING_WINDOWS`), em vez de simular até o fim. Falhas espalhadas, como a do S5, ainda só aparecem na conferência final |
| 113 | Na mesma campanha, o S4 `B3` 9905 foi reprovado duas vezes porque a fila SCTP do E2Term quase encheu (841 e 467 bytes livres). Nas duas, a sonda e as três xApps registraram os mesmos 2941 KPMs, e as 299 janelas foram decididas com todos os avisos: não há sinal de perda | **aberto:** a regra de validade continua como está. Trocar o critério de espaço livre pelo de mensagem perdida exige um pré-registro, antes da campanha |
| 114 | No RIC real, o S11 não se repete de forma idêntica com a mesma semente. Na parte B do pré-registro 13 (23/12), a rede diferiu entre os braços antes da primeira decisão diferente nas cinco sementes; em 18003 e 18005, já no primeiro e no segundo segundo, sem nenhuma ação aplicada. No S13, os cinco pares são idênticos; no G2, os pares só diferem depois que uma regra age | **aberto:** comparações pareadas por semente no RIC real incluem essa variação. **Medido em 24/12** ([pré-registro 20](preregistros/20_repeticao_s11_ric_real.md#resultados-2026-12-24)): com a RDL-N1 contra ela mesma, 3 de 5 pares diferem, com variação média de 5,7 % no atraso, que não explica os 10,7 % da parte B. Em 4 de 5 sementes, uma repetição com as regras deu rede idêntica à da execução sem elas. **Causa não identificada.** A ordem das assinaturas E2 muda em todos os pares, inclusive nos idênticos, e nenhum handover chegou em outra ordem. **Correção:** uma versão anterior deste achado dizia que os handovers trocavam de ordem; o que trocava eram os avisos de fim de decisão das outras células |
| 115 | No S8 com as correções do pré-registro 18 (24/12), a vazão medida apontava o teto de 40 % nas 28 disputas, e a RDL-N1 manteve o teto alto. O termo de SLA dá 0,98 a pedido de prioridade 90 ou mais com teto a partir de 70 %, sem olhar a fatia que fica com o resto, e a política A1 da GREENRAN sobe o peso dele de 0,40 para 0,75 durante a execução. A nota refeita dá o vencedor registrado em 125 de 125 disputas; com os pesos de fábrica, o teto baixo venceria em 27 de 28 | **aberto:** o termo de SLA da cota por fatia precisa medir o atendimento de cada fatia, e é preciso decidir se uma política de energia pode mexer no peso do SLA. Vale também para o S8 do pré-registro 17, em que a mesma rApp atuava. O termo medido passou no critério do [pré-registro 22](preregistros/22_termo_sla_medido.md#resultados-2026-12-24) (24/12, 75 execuções): corrige a perda no S8 e na S8B, e é o padrão desde 24/12, por decisão do autor. Falta o termo de vazão da cota, que ainda supõe que teto maior é mais vazão e manteve o teto alto em 11 disputas da S8E |
| 116 | No S15 com o RIC real (`img_S15_B3_seed19100`, 2026-12-25), a RDL aceitou da `rogue` 5 dBm num satélite de 77 dBm, porque a faixa era a da célula terrestre. Aos 8,2 s o segundo feixe caiu, e nenhum pacote chegou dos 10 s até o fim | **corrigido:** faixa própria do satélite, de 57 a 77 dBm ([02](02_modelo_de_decisao_h_rdl.md)). Repetido no RIC com a mesma semente (`sat_S15_B3_seed19100`): 15 de 15 pedidos da `rogue` recusados, nenhum comando enviado e tráfego até o fim. **Limite:** o NORI recusa potência acima de 60 dBm, e por isso uma xApp não consegue voltar o satélite a 77 dBm |
| 117 | A mesma xApp enviava duas propostas para o mesmo alvo na mesma janela, e a antiga vencia se tivesse prioridade maior. A percepção já usava só a mais recente, mas a seleção final voltava a olhar todas. Encontrado em 2026-12-26, ao conferir o pseudocódigo com o código | **corrigido (2026-12-26), na `main` (`70986bc4`), ainda fora do cluster:** vale a mais recente entre as que passam no Safety Guard; a antiga volta como `LOST_ARBITRATION` |
| 118 | Com proposta nova num alvo, o valor em vigor nele podia sair da disputa seguinte: quando a vencedora do TVS era barrada pelo intervalo mínimo, ou quando o próprio valor em vigor vencia. Um `HANDOVER` podia passar para uma célula com potência reduzida em vigor sem o conflito ser visto. Encontrado em 2026-12-26 | **corrigido em parte (2026-12-26), na `main` (`70986bc4`), ainda fora do cluster:** a incumbente que representa o alvo entra nos conflitos indiretos e nos entre células em que ela viola a regra. **Falta** o caso em que só o valor em vigor viola a regra e nenhuma proposta a viola: a percepção não cria o conflito. As 129 execuções refeitas (pré-registros 17, 18, 19 e 22; 2.053 janelas com proposta) repetem todas as decisões gravadas |
| 119 | No S6 com o RIC real, células inteiras perdem todos os UEs de uma vez, sem `HANDOVER`: em 31 de 32 execuções da RDL-N1 e em 2 de 29 do `B2`. A trava de 1 s segura a volta da potência, e a célula fica fraca pelo tempo em que o 5G-LENA declara queda do enlace. Encontrado em 2026-12-27 | **causa identificada nos registros, com a queda do enlace deduzida e não gravada; a primeira correção (`B3FR`) não bastou no RIC real (2026-12-28): a célula perde os UEs em 5 de 5 execuções, porque a disputa entre xApps passa a segurar a volta.** Continua desligada. Segunda correção (`B3FRD`), testada no RIC real em 2026-12-28: as perdas caem de 11 para 2, as duas no começo da execução, mas a RDL oscila mais. Também continua desligada. Análise em [§4.1](#41-achado-119-a-trava-de-1-s-e-a-queda-das-células-no-s6) e teste no [pré-registro 28](preregistros/28_volta_da_potencia_s6.md) |
| 122 | No NORI, depois que o UE perde o enlace e se reconecta, o KPM informa vazão zero para ele até o fim, embora ele receba dados. No S6 `B3F` 27001, 14 dos 30 UEs ficam assim: aos 9,4 s o KPM soma 9,3 Mb/s, e a medida fim a fim, 17,7. Encontrado em 2026-12-28, ao conferir o resultado do pré-registro 27 | **corrigido no NORI do notebook em 2026-12-28 (§4.4); falta no servidor remoto.** O contador do 5G-LENA só é ligado aos canais do UE na primeira conexão. Atinge S1, S2, S5, S6, S6E, S11, S13 e três execuções do S8E. Satisfação, vazão e atraso das campanhas saem da medida fim a fim e não mudam. A tabela do achado 119 foi corrigida |
| 124 | No 5G-LENA v5.1, o contador das conexões comuns vai até 254 e invade os números de acesso 52 a 63, reservados ao handover. Dois UEs ficam com a mesma identidade, e o que já estava conectado para de receber dados. No S6, sobraram 12 UEs parados na 27008 (`B3F`) e 10 na 27018 (`B3FR`). A regra acertou 22 de 22, sem alarme falso em 100 execuções. Encontrado em 2026-12-31 (pré-registro 32) | **correção testada, não comprovada pelo critério registrado (2026-12-31):** o contador volta a zero ao chegar em 52 ([patch 0011](../docker/nori/patches-nr/0011-nr-preambulo-fora-da-reserva.patch)). No [pré-registro 34](preregistros/34_s6_simulador_corrigido.md), em duas repetições do S2, o original entregou 3 identidades reservadas a outro UE e o corrigido, nenhuma. A exigência de repetir exatamente a execução ao vivo falhou nas duas. Por decisão do autor (2027-01-01), a correção entra só nas campanhas ainda não preparadas; os pré-registros 26, 30, 31 e 33 seguem com o simulador original. No S2 do artigo, o efeito é quase nulo e a comparação não muda |
| 125 | Em malha fechada com o RIC real, a mesma semente não garante a mesma execução. O S6 `B3F`, refeito no servidor com o simulador original em 2026-12-31, não repetiu o notebook: na 27008, satisfação de 0,755 contra 0,589, com 10 handovers contra 28; na 27018, 0,706 contra 0,710, com 18 nos dois. Na 27008, os comandos de 0,4 a 3,6 s foram os mesmos; aos 3,6 s, nove UEs perderam a célula 2 e voltaram todos pela 1 no notebook e todos pela 3 no servidor. A política A1 mudou aos 1,6 s no notebook e aos 2,0 s no servidor | **causa localizada no simulador, ainda não identificada (2026-12-31):** com os mesmos comandos e sem o RIC, a repetição no servidor também não refaz o notebook ([pré-registro 34](preregistros/34_s6_simulador_corrigido.md)). Na mesma máquina e na mesma compilação, quatro rodadas de 4 s saíram iguais, byte a byte. Entre as duas compilações mudam o perfil e os patches. Das oito execuções, três saíram iguais nas duas máquinas: as duas `B2`, sem perda de célula, e uma `B3FRD`, com dez perdas. As cinco que diferem têm perda de célula. Já os comandos de duas execuções `B3F` do próprio servidor, repetidos no servidor, deram arquivos idênticos nos 20 s. No S6, a diferença vem da compilação do simulador. Amplia o achado 114, visto no S11 |
| 127 | **O relatório de medidas do E2 altera o canal simulado.** Para informar o sinal de cada UE, a terminação E2 consulta o modelo de propagação (`E2Interface::XappRdlUeRadio`, patch 0005), que sorteia quando é consultado. Os sorteios seguintes mudam. No S2 `B2` 26009, os mesmos comandos repetidos sem o RIC se separam da execução ao vivo aos 1,1 s; com as mesmas consultas, só aos 16,2 s (até 2,7 s, 0 de 780 linhas diferentes, contra 386). Na 26001, de 1,1 s para 6,3 s. Encontrado em 2026-12-31 ([pré-registro 34](preregistros/34_s6_simulador_corrigido.md), emenda 4) | **aberto:** com a mesma semente, uma execução com o RIC e outra sem ele não têm o mesmo canal. Vale para os cenários que configuram o canal; S0, S3, S6 e S7 não configuram. Só o S2 foi medido. O efeito na comparação entre regras não foi medido, nem a causa da diferença que sobra. Os números 124 a 126 também existem no ramo `feat/beamformer-feixes`, com outros achados: acertar no merge |

### 4.1 Achado 119: a trava de 1 s e a queda das células no S6

**Em resumo.** No S6, a RDL-N1 atende pior que a prioridade estática (`B2`). A causa mais provável não é a escolha entre propostas, e sim a trava que limita cada controle a um por segundo: ela mantém a potência baixa por 2 s, e a célula perde todos os UEs.

**Como acontece.** Exemplo da `pr26_S6_B3F_seed26002`, célula 2, com as vizinhas em 10 dBm:

| Instante | Potência | O que houve |
| --: | --: | :-- |
| 3,6 s | 10 → 4 dBm | a Beamformer pede 4 dBm, e a RDL aceita |
| 3,8 a 4,4 s | 4 dBm | a Beamformer pede 7 dBm em quatro janelas (o CCO também, em uma); a trava recusa |
| 4,6 s | 4 → 7 dBm | passou 1 s: a RDL aceita |
| 4,8 a 5,4 s | 7 dBm | a Beamformer pede 10 dBm em quatro janelas; a trava recusa |
| 5,8 s | 7 dBm | os 8 UEs da célula estão sem conexão |
| 6,0 s | 7 dBm | os 8 UEs aparecem na célula 0 |

Descrição: a queda da potência é de 6 dB de uma vez, e a volta, em passos de 3 dB. Da queda à perda passam 2,2 s.

**Por que 2,2 s.** É o tempo do 5G-LENA v5.1 para declarar queda do enlace: 6 avisos seguidos (`N310`), cada um com 200 ms de SINR abaixo de −5 dB, e mais 1 s de espera (`T310`). A contagem de 1 s começa aos 1,2 s.

**Quanto mais tempo a potência demora a voltar, mais perdas:**

| Tempo até a potência voltar | Quedas de 6 dB | Com perda de todos os UEs |
| :-- | --: | --: |
| até 1,0 s | 285 | 0 |
| 1,2 a 1,8 s | 44 | 9 |
| 2,0 s ou mais | 149 | 51 |

Descrição: quedas de todos os braços, nas 72 execuções do S6 dos pré-registros 17, 18 e 26. No `B2`, 222 das 231 voltam em até 1,0 s; no `B3` e no `B3F`, todas levam 2,0 s ou mais.

| Braço | Execuções | Com perda | Perdas |
| :-- | --: | --: | --: |
| `B0` e `B1` | 11 | 0 | 0 |
| `B2` | 29 | 2 | 2 |
| `B3` | 11 | 11 | 26 |
| `B3TR` | 5 | 5 | 12 |
| `B3F` | 16 | 15 | 32 |

Descrição: execuções em que alguma célula perdeu todos os UEs sem `HANDOVER` no segundo anterior.

**Quanto pesa.** Vazão entregue aos UEs, medida fim a fim, na RDL e no `B2` com a mesma semente, em 29 pares do [pré-registro 27](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/feat/pr27-s6-sem-srs/docs/preregistros/27_s6_sem_srs.md):

| | RDL-N1 | `B2` |
| :-- | --: | --: |
| antes da primeira troca de célula | 16,97 Mb/s | 17,02 Mb/s |
| depois | 17,15 Mb/s | 17,77 Mb/s |

Descrição: a primeira troca é a primeira perda ou o primeiro `HANDOVER` da execução da RDL; os mesmos instantes valem para o `B2`. Em 15 pares das campanhas de SBRC e do pré-registro 18, com o SRS ligado, dá quase o mesmo: 17,14 contra 17,76 Mb/s depois.

**Correção de 2026-12-28.** Esta tabela dizia 10,1 contra 17,6 Mb/s depois da troca. A conta usava a vazão do KPM, que zera para os UEs que se reconectaram (achado 122). As perdas de célula e as demais contas desta seção não dependem dessa vazão. O campo `vazao_mbps` do JSON de 27/12 tem o mesmo erro; vale o do [JSON do pré-registro 27](../reports/avaliacao/rdl_n1_pr27_perdas_celula_20261228.json).

**Por que o `B3TR` não resolveu.** Ele solta só o primeiro passo da volta, de 4 para 7 dBm; o segundo espera 1 s. Além disso, só vale para a xApp que fez o corte: quando o CCO pede o mesmo valor com prioridade maior, a janela inteira é recusada.

**A correção (`B3FR`, desligada por padrão).** A trava deixa de segurar a volta da potência até o valor de antes do corte, em quantos passos for preciso e para qualquer xApp ([02 §4.4](02_modelo_de_decisao_h_rdl.md)). Um novo corte continua esperando 1 s.

**O teste no RIC real (2026-12-28).** O [pré-registro 28](preregistros/28_volta_da_potencia_s6.md#resultado-2026-12-28) mostrou que soltar a trava não basta. A trava não recusou nenhuma volta no `B3FR`, mas a disputa recusou 141: o CCO, com prioridade 75, pede o passo de 7 dBm, e esse valor em vigor vence o pedido de 10 dBm da Beamformer, com prioridade 70. A célula continua mais fraca que as vizinhas e perde os UEs nas cinco execuções.

**A causa, corrigida:** a célula fica abaixo das vizinhas por tempo demais. A trava é um dos motivos; a disputa é o outro.

**A segunda correção (`B3FRD`, 2026-12-28, desligada por padrão).** É o `B3FR` com uma mudança: um passo da volta já em vigor sai da disputa quando todos os pedidos da janela continuam a volta.

| Situação | Quem disputa no `B3FRD` |
| :-- | :-- |
| em vigor: passo de 7 dBm do CCO, depois de um corte de 10 para 4; pedido: 10 dBm | só o pedido novo |
| em vigor: um corte, de qualquer xApp | o corte e o pedido, como antes |
| na mesma janela, um pedido de volta e um de corte | todos, como antes |
| pedido acima do valor de antes do corte | todos, como antes |

Descrição: limites físicos, conflitos com outros controles e o intervalo de 100 ms continuam valendo.

**O que se viu sem simular.** As decisões de 207 execuções gravadas foram refeitas com as duas correções; 206 repetem o registro, e a do S15 (`img_S15_B3_seed19100`) fica fora:

| Cenário | Execuções | Mudam com o `B3FR` | Mudam com o `B3FRD` | `B3FRD` decide diferente do `B3FR` |
| :-- | --: | --: | --: | --: |
| S6 | 31 | 25 | 30 | 28 |
| S6E, com 6 a 12 xApps | 24 | 14 | 15 | 3 |
| S13 | 5 | 5 | 5 | 0 |
| S1 | 25 | 10 | 10 | 0 |
| S3 | 25 | 1 | 1 | 0 |
| S7, S8, S8B, S8C, S8D, S8E, S11, S15 e G2 | 96 | 0 | 0 | 0 |

Descrição: execuções com ao menos uma decisão diferente da gravada; na última coluna, com número diferente de janelas mudadas. Só a primeira diferença de cada execução é exata. [JSON](../reports/avaliacao/rdl_n1_b3frd_refeitas_20261228.json).

**Quantas perdas ela alcançaria.** Das nove do `B3FR` no pré-registro 28:

| Resultado | Perdas | Por quê |
| :-- | --: | :-- |
| a potência voltaria em 0,4 a 0,6 s | 6 | o segundo passo seria aceito logo |
| não seria alcançada | 2 | começo da execução: a célula parte de 7 dBm, e o pedido de 10 fica acima do valor de antes do corte |
| indefinida | 1 | antes do corte, a potência refeita já não era a gravada |

Descrição: estimativa, porque a rede reagiria de outro modo. Voltas de até 1,0 s nunca perderam a célula (tabela acima). Conta em [`alcance_da_volta.py`](../scripts/closed_loop/alcance_da_volta.py), com os [números por perda](../reports/avaliacao/rdl_n1_b3frd_alcance_20261228.json).

**O que ainda pode dar errado com o `B3FRD`:**

- **Mais oscilação:** com a potência de volta mais cedo, a Beamformer pode cortar de novo mais cedo.
- **Prioridade:** o passo de uma xApp mais prioritária deixa de segurar o de outra. Isso só vale para devolver o que foi cortado.
- **Perdas do começo da execução** continuam possíveis.

**O teste do `B3FRD` no RIC real (2026-12-28).** Resultado do [pré-registro 31](preregistros/31_volta_na_disputa_s6.md#resultado-2026-12-28), no S6, com cinco sementes:

| Média das 5 sementes | `B2` | `B3F` | `B3FRD` |
| :-- | --: | --: | --: |
| Perdas de célula, no total | 1 | 11 | 2 |
| Satisfação | 0,722 | 0,696 | 0,725 |
| Reversões por execução | 6,2 | 9,8 | 14,6 |

Descrição: a correção tira quase todas as perdas e leva a satisfação ao nível da prioridade estática, com mais oscilação.

- **A causa do achado 119 se confirma pelo efeito:** com a volta livre da trava e da disputa, não houve perda fora do começo da execução.
- **As duas perdas que sobraram** são do começo. A célula parte de 7 dBm, é cortada para 4 e volta logo a 7, com as vizinhas em 10. Subir além de 7 ainda espera 1 s.
- **O `B3F` continua em uso.** Falta tratar a perda do começo, com outro pré-registro.

**O que não está provado:**

- **A queda do enlace é deduzida** dos tempos e do código do 5G-LENA; o NORI não a grava.
- **As duas perdas do `B2`** não têm explicação completa.
- **A nova célula nem sempre é a mais próxima** do UE, e não se sabe por quê.
- **A vazão menor depois da troca** é uma associação: no pré-registro 28, as perdas continuaram, e o efeito de evitá-las não foi medido.

**Provas:** script [`perdas_celula.py`](../scripts/closed_loop/perdas_celula.py) e números em [`rdl_n1_s6_perdas_celula_20261227.json`](../reports/avaliacao/rdl_n1_s6_perdas_celula_20261227.json).

### 4.4 Achado 122: o KPM perde a vazão de quem se reconecta

**Em uma frase:** quando o enlace cai e o UE se reconecta, o NORI para de contar os dados dele, e a vazão no KPM fica em zero até o fim da simulação.

**A causa.** Está no coletor de estatísticas do 5G-LENA, o `nr-bearer-stats-connector.cc`:

1. Na primeira conexão, o coletor liga seus contadores aos canais de dados do UE e guarda o UE numa lista de "já vistos" (`m_imsiSeenUe` e `m_imsiSeenGnb`).
2. Quando o enlace cai, o UE apaga esses canais (`LeaveConnectedMode`, em `nr-ue-rrc.cc`) e, ao se reconectar, cria outros.
3. O UE já está na lista, então o coletor não liga nada aos canais novos (`ConnectTracesUeIfFirstTime`).
4. O contador para, e a diferença entre dois relatórios, que é a vazão do KPM, dá zero.

Numa troca de célula normal isso não acontece, porque o coletor religa os contadores ao fim da troca (`NotifyHandoverEndOkUe`).

**A conferência.** Em 948 execuções locais do RIC real há 3.999 trechos com vazão zero falsa. Em todos, o UE tinha acabado de se desconectar.

| Cenário | Execuções atingidas | Medidas de vazão zeradas |
| :-- | --: | --: |
| S1 | 79 de 82 | 11 a 16 % |
| S2 | 22 de 22 | 15 a 16 % |
| S5 | 28 de 33 | até 4 % |
| S6, RDL sem a volta da potência (`B3`, `B3F`, `B3TR`) | 71 de 73 | 29 a 31 % |
| S6, `B2` | 4 de 70 | 0,7 % |
| S6E | 21 de 55 | 0,5 a 1,5 % |
| S11 | 13 de 20 | 2 % |
| S13 | 10 de 10 | 14 % |
| S8E, `N12R` e `N12RM` | 3 de 11 | 4 a 7 % |
| S0, S3, S7, S8, S8B, S8C, S8D e S15; S6 `B0` e `B1` | nenhuma | 0 % |

Descrição: cada medida é um UE conectado em uma janela; a faixa vai do braço menos ao mais atingido. Conta quem ficou cinco janelas ou mais com zero no KPM e recebeu dados no mesmo período.

**O que mais fica errado.**

- **O atraso por UE** perde a parte do ar, contada pelo mesmo coletor. Sobra a espera na fila, que o patch 0005 mede por outro caminho.
- **A vazão da célula e a da fatia** ficam menores, porque somam a dos UEs. O atraso da célula deixa de fora os UEs zerados.

**O que isso mudou nas decisões.**

- **S6:** as cinco xApps que fizeram pedidos não leem vazão nem atraso. A regra ajustada só usa a vazão em célula com as fatias eMBB e URLLC, e o S6 tem uma fatia só.
- **S1:** a `ue_scheduler` compara a vazão dos UEs, e um zero falso pareceria injustiça. Mas os 60 pedidos dela saíram antes de qualquer zero falso.
- **S1 e S2:** a `qslice` decide pelo atraso da fatia URLLC, que pode sair menor que o real. O efeito não foi medido.
- **S8E:** as três execuções são do pré-registro 16, que comparou a regra com medidas, e essa regra lê a vazão por fatia. O efeito não foi medido.

**A correção, testada e aprovada em 2026-12-28.** Quando o UE perde o enlace (`RadioLinkFailure`) ou falha numa troca de célula (`HandoverEndError`), ele sai das duas listas. A conexão seguinte volta a contar como a primeira, e o coletor liga os contadores aos canais novos.

- **O teste:** três execuções no RIC real, duas do S6 e uma do S2, sem nenhuma vazão zero falsa. Depois da primeira desconexão, a vazão do KPM foi 1,00 vez a medida fim a fim no S6 e 0,99 no S2. Sem a correção, eram 0,63 e 0,68.
- **Onde está:** no `entrypoint.sh` do NORI, com o critério e a tabela do teste no [docs/09 do ramo `fix/nori-kpm-reconexao`](https://github.com/georgebarbosa3090/XApp-RDL-F1/blob/fix/nori-kpm-reconexao/docs/09_bancada_nori.md).
- **O cuidado:** ela muda o KPM que as xApps recebem, então não entra no meio de uma campanha. O NORI do servidor remoto fica sem ela até o fim do pré-registro 26, e nenhuma comparação pode misturar execuções com e sem ela.
- **O que ela não conserta:** as campanhas já feitas. O efeito do defeito sobre a `qslice` e a regra com medidas continua sem medida.

**Provas:** script [`kpm_zerado.py`](../scripts/closed_loop/kpm_zerado.py) e números em [`rdl_n1_kpm_zerado_20261228.json`](../reports/avaliacao/rdl_n1_kpm_zerado_20261228.json).

## 5. Pendências para interoperabilidade

1. Generalizar o G5 para outros cenários com atuação (S0–S2, S6, S7).
2. Implementar a descoberta E2 (RAN Function Definition) para o modo estrito.
3. Propor ao NORI o RIC Control Acknowledge na função E2SM-RC.
4. Levar ao cluster as correções dos achados 117 e 118 depois da campanha do pré-registro 26, que está fixada em `5d47d46e`, e registrar o commit implantado.
5. Achado 118: criar o conflito entre células quando só o valor em vigor viola a regra.
4. Medir o efeito do closed loop no próprio KPM, e não só no FlowMonitor.
5. Autenticar a identidade das xApps no transporte de propostas e o receptor A1.
6. Testbed UFPA: gates TB0–TB10 e GR1–GR4 de [`compliance/GREENRAN_UFPA_TESTBED_PROFILE.md`](compliance/GREENRAN_UFPA_TESTBED_PROFILE.md); nenhum executado.
7. Governança (achado 62): verificar a interceptação com RMR real e exportar as recusas ao SMO por O1/VES ou R1.
8. Migrar o despacho da `RDLxApp` para o codec v3 (§1) e verificar na bancada a RDL do chart em modo `GOVERNANCE` (achado 67).
9. ~~Implantar a correção da fila de pedidos e repetir o S1 9901 (achado 89)~~: feito em 16/12/2026.
10. ~~Implantar a correção da EnergySaver e repetir S1 9902, 9904 e 9905 e S3 9904 (achado 90)~~: feito em 16/12/2026.
11. Identificar por que o atraso do KPM fica abaixo do fim a fim no S3 (achado 91).
12. Corrigir a regra entre células que trata aumento de potência como redução e repetir o S4 com a semente 9902 (achado 92).
13. Identificar a queda periódica de UEs conectados no S4 e de uso no S1 (achado 93).
14. Aplicar quarentena e teto de prioridade na decisão por janela e repetir o S7 (achado 94).

---

## Parte A — Conferência do mapa de artigos para o SBRC 2027

Conferência, feita em 2026-12-14, de uma conversa externa que mapeou artigos e o plano de publicação no SBRC 2027. A conversa foi comparada com o estado do projeto (código, docs, pré-registros e execuções) e com as bases bibliográficas (API do Crossref e do arXiv). Abaixo está o que estava errado ou incompleto e a correção.

### A.1 Estado do projeto

As correções já estão nos documentos de cada tema; a tabela original está no histórico do git (`docs/24_conferencia_mapa_sbrc2027.md`, commit `afc7e525`).

### A.2 Artigos

Todos os DOIs e identificadores do arXiv citados existem, com título e autores conferidos. Os erros encontrados são de atribuição:

| Item | Erro na conversa | Correto |
| :-- | :-- | :-- |
| PACIFISTA | autoria de Giannopoulos | Brach del Prever, D'Oro, Bonati *et al.*, IEEE TMC 2025, doi:10.1109/tmc.2025.3570632 |
| xDevSM | 2026 | 2024 (MobiCom), doi:10.1145/3636534.3697325 |
| "Detecção de Colisões… mMTC" | trabalho do CTD/SBRC 2026 | encontrado como tese da Unicamp de 2025, doi:10.47749/t/unicamp.2025.1506329; a versão do CTD não foi confirmada |
| survey da OJCOMS | sem autores | Almeida, Abinader, Silvestre, Huff |

Os números citados dos resumos (3,2×, 64 %, 67 %, 30 %) não foram conferidos no texto integral.

### A.3 SBRC 2027 (trilha principal)

Conferido em sbrc.sbc.org.br/2027/trilha-principal:

- **Local e data:** Foz do Iguaçu, de 17 a 21 de maio de 2027, presencial.
- **Prazos:** registro do artigo até 11/01/2027; submissão até 18/01/2027; resultado em 15/03; versão final em 26/03.
- **Formato:** 14 páginas com referências, no modelo da SBC, pelo JEMS 3, em português ou inglês.
- **Artefatos:** há comitê de avaliação de artefatos (CTA).

## Parte B — Falhas da campanha da RDL-N1 e base para a correção automática

**Objetivo.** Analisar as falhas da campanha do [pré-registro 17](preregistros/17_rdl_n1_b0_b3_ric_real.md) e especificar uma ferramenta que as reconheça e corrija sozinha.

**Situação.** Contagens finais, atualizadas em 2026-12-23. A campanha terminou em 2026-12-20, com 160 execuções válidas. A ferramenta não existe: a seção B.5 é a especificação. A análise das falhas foi escrita em 19/12, antes de qualquer medida de comparação entre braços; o resultado está no [relatório técnico](../reports/avaliacao/relatorio_tecnico_rdl_n1_pr17_20261223.md).

### B.1. Resumo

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
2. **A F3 não estragou os dados.** Nas oito quebras, os resultados da simulação são iguais aos da repetição (seção B.3.3).
3. **Um sinal de saúde errado custa tanto quanto a falha.** Três conferências deram resposta errada: "bancada em ordem" sem rotas, rotas presentes com confirmações perdidas, e rotas dadas como ausentes porque o log girou.

### B.2. Linha do tempo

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

### B.3. Análise por classe

#### B.3.1 F1: a sonda sem rotas

- **Sintoma:** `[RDL-SYNC] t=0.2s: sem fim de decisão em 30 s`, aborto com código 250 e no máximo uma janela.
- **Prova:** no registro da `kpm-probe`, as respostas às políticas A1 têm `response_rmr_state: 2` (sem destino): 5, 6 e 6 casos nas três tentativas. Nas execuções válidas examinadas, o valor é sempre 0.
- **Por que passou:** o `bancada_ordem.sh` só confere a tabela do E2Term ([achado 105](07_certificacao_e_achados.md)).
- **Correção que funcionou:** recriar o RtMgr e, depois dele, o E2Term e as xApps. Para evitar, manter um `wsl.exe` aberto no Windows durante toda a campanha.

#### B.3.2 F2: o RtMgr sem confirmações

- **Sintoma:** o mesmo da F1, mas com as rotas presentes em todos os pods e `response_rmr_state: 0`.
- **Prova:** o log do RtMgr. Cada envio de tabela deve terminar em `Route Update Status: OK`. Da recriação, às 20:13, até as 20:17, a maioria terminou assim (112 de 153, com 37 falhas e 4 respostas vazias); depois das 20:18, nenhum, até a queda das 20:55. Na execução que falhou, o E2Term registrou `RMR_ERR_NOENDPT`, a `xapp-rogue` não recebeu nenhum KPM e a `xapp-qslice` recebeu 7. A falta de KPM na `xapp-rogue` também aparece nas duas tentativas `B0` da F1; as duas classes podem ter a mesma origem.
- **Não é certeza de falha:** a 18299 foi válida nesse estado. Trata-se de risco, e a conferência precisa agir antes da execução.
- **Causa provável, não provada:** o RtMgr 0.9.6 envia com limite de 200 ms. Se uma resposta passa do limite, ele pode casar a resposta atrasada com o envio seguinte e nunca mais se acertar. O código da versão `master` mostra o limite e o número de chamada reutilizado; a 0.9.6 não foi conferida.
- **Correção que funcionou:** parar todos os que falam RMR e subir nesta ordem: RtMgr, SubMgr, A1 Mediator, E2Mgr, E2Term, sonda e xApps. O `bancada_ordem.sh recriar` não basta, porque mantém SubMgr, E2Mgr e A1 Mediator.
- **Desde então:** a falha voltou uma vez, em 19/12, às 19:16, entre o S0 e o S5, com 15 confirmações ruins. O roteiro recriou os componentes sozinho, e as 20 execuções do S5 saíram válidas.

#### B.3.3 F3: o ns-3 quebra ao encerrar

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

#### B.3.4 F4: bancada recusada ao começar

- **Sintoma:** `run_nori3.sh` sai com código 4 em 6 s, segundos depois de a mesma conferência ter aprovado a bancada.
- **Causa:** desconhecida. O motivo estava em `/tmp/<execução>.ordem`, que a partida seguinte sobrescreveu. **É a falha mais instrutiva para a ferramenta: a correção apagou a prova.**
- **Correção que funcionou:** conferir e partir de novo. Não conta como tentativa, porque a simulação não começou.

#### B.3.5 F5: registro cortado

- **Sintoma:** `registro ... veio cortado (tentativa 1)`.
- **Correção existente:** o `run_nori3.sh` compara o número de bytes e copia de novo, até cinco vezes. Ocorreu no S7 `B1` 18301, e a segunda cópia veio inteira. As ocorrências não são contadas em lugar nenhum.

#### B.3.6 F6: defeitos do próprio roteiro

| Defeito | Efeito | Correção |
| :-- | :-- | :-- |
| O Ctrl-C parava só a execução em curso | o roteiro seguiu para outra execução | `trap` de INT e TERM |
| A falha na primeira janela gastava as duas tentativas | uma execução esgotada por defeito da bancada | parar na primeira queda |
| A conferência procurava em 75 s uma linha que sai a cada 5 min | esperas de mais de 2 min | janela de 330 s |
| O log da sonda gira a cada 10 min, mais ou menos, e leva a linha junto | as mesmas esperas, e risco de recriar o RIC sem motivo | basta o pod ter mostrado a lista uma vez |
| Tentativa interrompida não entra no `estado.tsv` | a do S7 `B1` 18301 só existe em `runs_failed` | falta corrigir |

Descrição: defeitos do `campanha_n1.sh` encontrados durante a campanha.

#### B.3.7 Falhas da campanha local (19 a 21/12)

Outra campanha, na bancada local, parou no limite de cinco tentativas com falha, com 113 execuções válidas de 240. Nenhuma falha veio da decisão da RDL.

| Execução | O que houve | Causa | Situação |
| :-- | :-- | :-- | :-- |
| S7, `B0` a `B2` | erro ao codificar a cota de 150 % | o commit não tinha a correção do achado 108 | resolvida na `main` |
| S5 `B0` 9901, tentativa 1 | 36 janelas sem o aviso da `load_balancer` | a xApp recebeu 760 de 1003 KPMs | achado 112 |
| S5 `B0` 9901, tentativa 2 | queda antes da primeira janela | assinaturas incompletas: só uma das duas notificações chegou às xApps | sinal de F2 |
| S6Ex02 `B0` 9904 | 149 janelas sem o aviso da `qslice` | nenhum KPM da célula 1 chegou à xApp | achado 112 |
| S4 `B3` 9905, duas vezes | fila SCTP do E2Term quase cheia | sem perda de KPM nos registros | achado 113, aberto |

Descrição: falhas lidas dos registros guardados em `falhas_camp19`, na máquina local.

**O que já foi construído (2026-12-23).** Do passo 3 da seção B.5.6, a conferência das confirmações do RtMgr (passo 4b do `bancada_ordem.sh`) e a recriação completa (`recriar-rmr`). O classificador, o registro das ocorrências e a origem da F3 continuam por fazer.

### B.4. Sinais: quais servem e quais enganam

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

### B.5. Especificação da ferramenta

#### B.5.1 Regras que ela não pode quebrar

1. **Guardar antes de corrigir.** Logs, eventos, estado dos pods e motivo são copiados antes de qualquer ação (F4).
2. **Não decidir validade.** Quem define o que vale e quantas tentativas existem é o pré-registro. A ferramenta só informa a classe.
3. **Não ler medidas de comparação.** Ela lê estado, contagens, códigos e hashes.
4. **Corrigir só entre execuções.** Durante uma simulação, ela apenas observa.
5. **Uma correção por falha.** Se o sinal não voltar ao normal, ela para e chama a pessoa.
6. **Falha desconhecida para a campanha.** Ela não testa correções por tentativa.
7. **Não mudar código, imagem, semente nem configuração** da campanha em curso.

#### B.5.2 Ciclo

1. **Observar:** ler os sinais da seção B.4.
2. **Classificar:** aplicar as regras de 5.3, na ordem. Sem regra que sirva, a classe é `desconhecida`.
3. **Guardar:** copiar as provas para a pasta da ocorrência.
4. **Agir:** executar a ação da classe, se for automática.
5. **Confirmar:** reler o mesmo sinal que acusou a falha.
6. **Registrar:** gravar a ocorrência, com ou sem sucesso.

#### B.5.3 Regras de classificação e ação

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

#### B.5.4 Registro de cada ocorrência

Uma linha JSON por ocorrência, em `ocorrencias.jsonl`:

```json
{"quando": "2026-12-19T00:46:32-03:00", "execucao": "n1sbrc_S6_B0_seed18303", "tentativa": 1,
 "classe": "F3", "regra": 6, "sinais": {"codigo": 250, "janelas": 99, "fim_da_simulacao": true},
 "provas": "ocorrencias/20261219T004632_F3/", "acao": "repetir", "automatica": true,
 "confirmada": true, "segundos": 404}
```

#### B.5.5 Como testar sem o cluster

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

#### B.5.6 Ordem de construção

1. **Classificador**, que só lê, com os testes de 5.5.
2. **Registro e guarda de provas**, ligados ao `campanha_n1.sh`.
3. **Correções F1, F2 e F4**, levando a conferência de confirmações e a recriação completa ao `bancada_ordem.sh`.
4. **Prevenção:** manter o WSL ligado, conferir o disco e repetir a conferência depois de cada partida do WSL.
5. **Origem da F3**, pelos passos de 3.3.

Construído até 2026-12-23: só a conferência de confirmações e a recriação completa do passo 3 ([§B.3.7](#b37-falhas-da-campanha-local-19-a-2112)).

### B.6. Limites desta análise

- Um computador, um cluster k3s de 5 GB e cerca de 38 h de campanha. As taxas não valem para outra bancada.
- A origem da F3, a causa da F2 no RtMgr e a causa da F4 não foram encontradas.
- A recriação automática do roteiro foi acionada uma única vez numa falha real.
- As pilhas foram lidas sem `gdb`, procurando endereços de retorno. Os nomes de funções internas da `libc` não são confiáveis; os do ns-3 e do NORI vêm das tabelas de símbolos dos binários.

### B.7. Onde estão as provas

Ficam no computador da campanha, fora do Git:

| Conteúdo | Local |
| :-- | :-- |
| Tentativas sem valor | `~/rdl/campanha-n1-f1/experiments/runs_failed` (WSL) |
| Tempos e códigos | `cluster-leve/resultados/n1/estado.tsv` |
| Despejos de memória | `cluster-leve/resultados/n1-despejos` |
| Leitores e pilhas | `cluster-leve/analise_falhas` |

Descrição: fontes dos números deste relatório.

Relacionados: achados [99, 101, 103, 105, 106 e 109](07_certificacao_e_achados.md), que tratam de outras falhas de rota e de bancada.
