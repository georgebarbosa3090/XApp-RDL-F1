# 07 — Certificação, conformidade e achados

Este documento reúne: [Parte A — Conferência do mapa de artigos para o SBRC 2027](#parte-a--conferência-do-mapa-de-artigos-para-o-sbrc-2027).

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
| SDL | `SdlRepository` sobre o SDL do O-RAN SC (`ricsdl`); obrigatório, sem armazenamento em memória | testes contra o DBaaS real do RIC (CI e bancada); na bancada, a RDL grava no DBaaS da plataforma ([06, Parte A](06_metodologia_e_resultados.md#parte-a--demonstração-s8-com-a-rdl-no-sdl-real)) |

O modo `O_RAN_INTEROP` bloqueia despacho e readiness enquanto o backend não declarar `protocol_interoperability_verified`.

## 3. Gates de evidência

Definidos em [`reproducibility/provenance_policy.yaml`](../reproducibility/provenance_policy.yaml) e avaliados por [`scripts/certification/certify_chain.py`](../scripts/certification/certify_chain.py).

| Gate | Exigência para `CERTIFIED` | Veredito atual |
| :-: | :-- | :-: |
| G0 | Manifestos completos e versões/commits iguais ao `versions.lock` | CERTIFIED (pilhas nativa e NORI) |
| G1 | Execução NORI elegível com E2 Setup, Subscription e Indication KPM externos, confirmados por dissecação independente do PCAP (R14) | CERTIFIED |
| G2 | Decisão RDL-N1 funcional (testes) | LOCAL_ONLY |
| G3 | RIC Control e ACK/Failure externos correlacionados | CERTIFIED (NORI com o patch `0001-rc-control-ack` do lock) |
| G4 | Cadeia KPM_t0 → decisão → RC → ACK → KPM_t1 com ordem temporal, Control decidido pelo RDL-N1 a partir do KPM_t0 (registro da xApp casado com o PCAP) e efeito na RAN coerente com as cotas por regra calibrada (`slice_effect.py`, veredito `CONSISTENT`) | CERTIFIED (certificado inicial com 3 execuções v5, ressalvas em [`preregistros/04_fase4_v5.md`](preregistros/04_fase4_v5.md); o certificado de 2026-11-13, `reports/certification/certificate_20261113T051926Z.md`, conta 85 cadeias) |
| G5 | ≥ 30 sementes pareadas elegíveis por baseline B0–B3 com E2 | CERTIFIED (S8, 30 pares; [pré-registro do G5](preregistros/07_campanha_g5_s8.md)) |
| G6 | G4 e G5 certificados + reprodução independente | NOT_CERTIFIED (falta a reprodução independente) |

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
| 11 | Conflitos entre células não detectados (S4, S5) | corrigido na decisão em 2026-11-10 (achado 52); medido depois na campanha do [pré-registro 08](preregistros/08_conflitos_entre_celulas_s4_s5.md) |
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
| 33 | A expectativa da fase 4 tomou a parte da vazão como parte dos PRBs; o teto escolhido não restringiu | resultado negativo registrado; desenho [v2](preregistros/01_fase4_v2.md) |
| 34 | Calibração da v2 (tetos 30/30) não restringiu nenhuma fatia | calibração inválida; avaliações não executadas, conforme o pré-registro |
| 35 | Calibração da v3 (30/70 e 70/30) também não; hipótese da soma 100 % refutada | idem; a leitura "não linear" foi superada pelo achado 36 |
| 36 | O Control do NORI só tem efeito quando o tempo simulado alcança o relógio de parede da chegada (~12 s depois). Com isso, a cota é linear (~3,8 Mb/s por ponto percentual) | exploratório; levou à janela ancorada na aplicação (v5) |
| 37 | O roteiro da v5 lia a prontidão no `kubectl logs`, que o k3s rotaciona; abortou a semente 3 antes de iniciá-la | corrigido (lê o arquivo de eventos); semente 3 executada, desvio declarado |
| 38 | O KPM sai em par (nó e UEs), e o E2Term pode trocar a ordem: "disparado pelo KPM_t0" saía falso | corrigido: o KPM_t0 precisa ser uma das entradas da decisão; a xApp aquece o RDL-N1 antes do primeiro KPM |
| 39 | S0–S7 só rodavam na pilha nativa, sem E2 | corrigido: porte para a bancada NORI (`src/closed_loop/catalog_loop.py`); só a cota de PRB no gNB 0 é atuável |
| 40 | Evidências e relatórios guardavam caminhos locais do computador | corrigido: `redact_local_paths.py` em 357 arquivos, hashes recalculados, nenhum dado medido alterado; um teste impede a volta |
| 41 | A regra v5 erra no teto de 30 %: prevê 91,45 Mb/s contra 113,98 medidos, porque interpola até um nível que já não restringe | regra não ajustada depois dos dados; resolvido no desenho [v6](preregistros/05_fase4_v6.md), confirmado em sementes novas |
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
| 87 | Duas execuções simultâneas com o Traffic Steering misturavam mensagens: o `ts_xapp` usa a porta RMR 4560 fixa, e as duas filas da `cl_pr11` rodavam na mesma rede. Atingiu as 22 execuções com o TS (S2, S4 e S5). Nenhuma campanha anterior teve execuções simultâneas com o TS | corrigido (2026-12-15): porta própria por execução, trocada no `bind()` por `xapps-originais/ts/porta_rmr.c`, sem alterar o original; o driver recusa porta com mais de um processo em escuta. As 22 execuções não servem para comparar braços ([pré-registro 11 §7](preregistros/11_campanha_malha_fechada_s0_s15.md)) |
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
| 109 | Em 18/12, as três primeiras tentativas da campanha do pré-registro 17 (S7, semente 18301) pararam na primeira janela. O WSL tinha desligado por ociosidade e religado minutos antes. A `kpm-probe` ficou sem a tabela de rotas do RtMgr: recebia o KPM, mas não conseguia enviar o fim de decisão nem responder às políticas A1 (RMR 2, sem destino). O `bancada_ordem.sh` dizia "bancada em ordem", porque só confere a tabela do E2Term (achado 105) | **contornado na campanha (2026-12-18):** o `campanha_n1.sh` só começa uma execução quando o RMR da sonda e de cada xApp lista os destinos no próprio log, e recria o RtMgr se preciso. Ele também para se a simulação cair na primeira janela. A mensagem "Updating Routes ... failed" do RtMgr não serve de sinal, porque aparece também quando a tabela chegou. Falta levar a conferência ao `bancada_ordem.sh`, depois da campanha. **Causa no RtMgr não encontrada** |

## 5. Pendências para interoperabilidade

1. Generalizar o G5 para outros cenários com atuação (S0–S2, S6, S7).
2. Implementar a descoberta E2 (RAN Function Definition) para o modo estrito.
3. Propor ao NORI o RIC Control Acknowledge na função E2SM-RC.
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
