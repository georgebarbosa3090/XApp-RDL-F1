# xApp RDL — Resource and Decision Layer (Fase 1: RDL-N1)

Camada de governança hierárquica e multinível para o Near-RT RIC (O-RAN). Ela recebe as propostas de controle de várias xApps, detecta conflitos entre elas e decide quais ações chegam à RAN:
- **Nível 1 (RDL-N1):** decide por regras e políticas, com guardas de segurança;
- **Nível 2 (RDL-N2):** acrescenta uma política aprendida com restrições, que usa o nível 1 como reserva.

Projeto de mestrado — PPGCOMP / UFPA. Autor: George Alexandro Ferreira Barbosa. Orientador: Prof. Dr. André Riker.

| Nível / fase | Abordagem | Repositório |
| :-- | :-- | :-- |
| N1 — RDL-N1 (Fase 1) | Regras e políticas (Safety Guard, TVS/EEVS, Refinement, políticas A1) | este repositório |
| N2 — RDL-N2 (Fase 2) | Política aprendida com restrições (MAPPO, CMDP-Lagrangiano), com a RDL-N1 como reserva | [XApp-RDL-F2](https://github.com/georgebarbosa3090/XApp-RDL-F2) |
| Fase 3 | RDL autônoma/federada (6G) | planejamento |

**Nomes (desde 13/11/2026):**
- **Nomes novos:** RDL-N1 substitui H-RDL, e RDL-N2 substitui CA-RDL. Os nomes antigos sugeriam "heurística" e "baseada em contexto", e não descreviam a hierarquia.
- **O que mantém o nome antigo e por quê:**
  - **Registros congelados:** pré-registros 01–10 (`docs/preregistros/`), evidências (`experiments/`) e relatórios datados (`reports/`). Mudá-los alteraria registros.
  - **Identificadores de máquina:** `HRDL_RUNTIME`, `HRDL_F1_*`, o pacote `cardl` da F2 e as pastas dos artigos. Eles são validados por manifestos e políticas de proveniência.

---

## Estado atual (2026-12-15)

O que existe, o que foi verificado e onde está a evidência. Os vereditos dos gates vêm do certificador ([`scripts/certification/certify_chain.py`](scripts/certification/certify_chain.py)); os certificados ficam em [`reports/certification/`](reports/certification/).

| Item | Situação | Evidência |
| :-- | :-- | :-- |
| Pipeline de decisão da RDL-N1 (Safety Guard, percepção, TVS/EEVS, Refinement, despacho) | implementado; 620 testes passam no CI (11 pulados), contra o DBaaS real do RIC: o SDL é obrigatório, sem armazenamento em memória | [docs/02](docs/02_modelo_de_decisao_h_rdl.md), `tests/` |
| **Campanha em malha fechada S0–S15, G1 e G2** (B0, B3, N12, N12G; 340 execuções nativas, mais o S8 no NORI) | **em execução** desde 2026-12-14 | [pré-registro 11](docs/preregistros/11_campanha_malha_fechada_s0_s15.md) |
| Malha fechada na pilha nativa: xApps em execução propondo a partir do KPM do ns-3, rApps com A1 simulada no laço | implementada (orquestrador em processo; a troca por um nó E2 por gNB no NORI está pendente, [docs/17](docs/17_ric_real_em_todas_simulacoes.md)); xApps: uma xApp original de terceiros (Traffic Steering do O-RAN SC, com AD e QP originais), as demais próprias ou derivadas | [docs/12](docs/12_xapps_originais_malha_fechada.md), [docs/16](docs/16_deteccao_de_anomalias.md) |
| RDL-N2 integrada (braço N12: conflitos de alta complexidade vão ao MAPPO da Fase 2) | integrada; checkpoint `bbbef58d…` retreinado com o SDL real em 2026-12-14 | [docs/12](docs/12_xapps_originais_malha_fechada.md), [Fase 2, docs/06](https://github.com/georgebarbosa3090/XApp-RDL-F2/blob/main/docs/06_rdl_hierarquica_malha_fechada.md) |
| RIC real em toda simulação (E2Term, RMR, xApps em pods, A1 real; Release J) | implementado; caminho rApp → A1-PMS → A1 Mediator (`ENFORCED`) → RMR 20010 → kpm-probe verificado em 2026-11-27 | [docs/17](docs/17_ric_real_em_todas_simulacoes.md), [docs/09](docs/09_smo_non_rt_ric_e_rapp.md) |
| E2 real com NORI (E2 Setup, E2SM-KPM, RIC Control E2SM-RC com ACK) | verificado, com os patches do NORI registrados no lock; mensagens confirmadas pelo tshark e casadas byte a byte com a xApp | [docs/23](docs/23_relatorio_tecnico_patches_nori.md), [`experiments/e2_dissection/`](experiments/e2_dissection/) |
| Campanha S0–S8 na bancada NORI com o SDL real (2026-12-02) | 55 execuções certificadas: G0, G1, G3 e G4 (30 cadeias) | [docs/21](docs/21_demo_s8_validacao_sdl.md), [docs/22](docs/22_avaliacao_nori_s0_s15_oran.md), [certificado](reports/certification/certificate_20261202T194028Z.md) |
| G5: S8 com 30 pares B0–B3 e E2 real | certificado em 2026-11-09 (RIC Release I); falta repetir na Release J | [pré-registro 07](docs/preregistros/07_campanha_g5_s8.md) |
| Avaliação em malha aberta, pilha nativa (S0–S7, B0–B3) | concluída: 160 execuções (5 sementes) | [docs/06 §4](docs/06_metodologia_e_resultados.md#4-resultados-da-pilha-nativa-malha-aberta-sem-e2), [`reports/conflicts/`](reports/conflicts/) |
| Conflitos entre células (S4, S5) | campanha pré-registrada, 40 execuções: no S5 o ping-pong suprimido melhora vazão e atraso em 5/5; no S4 a vazão do B3 ficou **menor** que a do B0 (H9.3 refutada) | [pré-registro 08](docs/preregistros/08_conflitos_entre_celulas_s4_s5.md) |
| Governança hierárquica das xApps e conflito entre rApps na A1 | implementados (testes); NetworkPolicy verificada no cluster | [docs/10](docs/10_governanca_hierarquica_xapps.md) |
| Grafo de conhecimento (exportação para NetworkX e Neo4j) | implementado; usado no roteamento da N12 e na supervisão sob demanda; a ablação é o braço N12G | [docs/10 §6](docs/10_governanca_hierarquica_xapps.md), [docs/24](docs/24_conferencia_mapa_sbrc2027.md) |
| GreenRAN (RANSlicer, EnergySaver, rApp Resource_Optimizer_GR; perfis srsRAN e OAI) | implementado (testes); sem RAN real. Gates TB0–TB10 e GR1–GR4 pendentes | [docs/11](docs/11_greenran_xapps_rapp_e_testbed.md), [perfil](docs/compliance/GREENRAN_UFPA_TESTBED_PROFILE.md) |
| Modelo de energia | desenho: 3GPP TR 38.864 como principal e EARTH como robustez, sobre a ocupação medida no ns-3. A implementação (amostrador no ns-3 e métricas) está no ramo `modelo-energia-c17` (2026-11-13), ainda fora do `main` | [docs/13](docs/13_modelo_de_energia.md) |

Gates, no estado acumulado registrado em [docs/07](docs/07_certificacao_e_achados.md):

| Gate | Exigência | Veredito |
| :-: | :-- | :-: |
| G0 | Ambiente reproduzível (versões e commits por execução) | CERTIFIED (pilhas nativa e NORI) |
| G1 | E2SM-KPM externo (E2 Setup, Subscription, Indication) | CERTIFIED (249 execuções NORI) |
| G2 | Decisão RDL-N1 funcional | LOCAL_ONLY (testes) |
| G3 | E2SM-RC externo (Control + ACK correlacionados) | CERTIFIED (230 execuções; NORI com patch do lock) |
| G4 | Closed loop causal (Control decidido pelo RDL-N1 a partir do KPM_t0, com efeito na RAN coerente com as cotas) | CERTIFIED (84 cadeias decididas pelo RDL-N1: 3 da v5 e 20 da campanha S0–S8 pela regra v5; 30 da avaliação v6 e 31 do B3 da campanha do G5 pela regra v6, adotada sem efeito retroativo) |
| G5 | Campanha ≥ 30 sementes pareadas com E2 | CERTIFIED (S8: 30 pares B0–B3 com E2 real; [pré-registro e resultado](docs/preregistros/07_campanha_g5_s8.md)) |
| G6 | Artefato reproduzível por terceiros | NOT_CERTIFIED (falta reprodução independente) |

Importante para leitura de resultados antigos:

- Em 2026-11-09 saíram do repositório os dados sintéticos (as 210 execuções `S1_B0..B6`, geradas com `numpy.random` e não simuladas), as tabelas com números escritos à mão, os relatórios e auditorias antigos com números não verificados, os scripts legados e os cenários S9–S15 nunca executados ([docs/07, achado 45](docs/07_certificacao_e_achados.md)). Eles continuam no histórico do git e não devem ser usados como evidência.
- As afirmações científicas C1–C6 permanecem `NOT_VERIFIED` em [`specs/claims.yaml`](specs/claims.yaml).

---

## Como a RDL-N1 decide

```mermaid
flowchart LR
    X["xApps<br/>(xSlice, Energy Saving,<br/>Traffic Steering, ...)"] -->|propostas| W["Janela de decisão<br/>200 ms"]
    W --> S0["Safety Guard<br/>por proposta"]
    S0 --> P["Percepção<br/>conflitos por alvo"]
    P --> D["Estágio 1: TVS<br/>1 vencedor por<br/>(nó, parâmetro)"]
    D --> I["Estágio 2: EEVS<br/>conflitos indiretos<br/>entre vencedores"]
    I --> R["Refinement<br/>limites + histerese"]
    R --> E["Despacho E2SM-RC<br/>(MEID, RICrequestID)"]
    E --> RAN["E2 Node"]
    RAN -->|"E2SM-KPM"| P
```

1. As propostas de cada janela de 200 ms são processadas em lote; uma proposta urgente (prioridade ≥ 80) antecipa o fechamento da janela.
2. Cada proposta fora dos limites físicos é descartada individualmente antes da arbitragem, para que uma xApp maliciosa não vete ações legítimas.
3. A percepção agrupa conflitos por alvo: um conflito **direto** por (nó, parâmetro) e um **indireto** por par de parâmetros do mesmo nó que afetam os mesmos KPIs. A última ação confirmada pela RAN entra como incumbente.
4. **TVS** escolhe um vencedor por alvo; **EEVS** resolve os conflitos indiretos só entre os vencedores. Se a incumbente vence, nada é reenviado.
5. O Refinement aplica limites, histerese de 1 s por alvo e, opcionalmente, *slew-rate*.
6. O despacho envia `RIC_CONTROL_REQUEST` com o MEID do E2 Node, acompanha ACK/Failure e, só em caso de timeout, envia rollback para o último valor confirmado.

Detalhes e fórmulas em [`docs/02_modelo_de_decisao_h_rdl.md`](docs/02_modelo_de_decisao_h_rdl.md).

**Conflitos entre células** (desde 2026-11-10): além dos conflitos por gNB, a percepção detecta handover para uma célula que outra xApp desliga ou reduz, ping-pong de handover entre duas células e vizinhas desligadas ao mesmo tempo; o EEVS só admite subconjuntos compatíveis. Isso cobre os cenários S4 e S5, mas as campanhas registradas antes dessa data não refletem a mudança. A RDL-N1 não reverte uma ação já aplicada que perde a arbitragem ([docs/02 §4.1](docs/02_modelo_de_decisao_h_rdl.md#41-percepção-conflitos-agrupados-por-alvo)).

---

## Simulação

Duas pilhas, porque o NORI oficial não compila sobre ns-3.48 / 5G-LENA v5.1 ([`reproducibility/versions.lock`](reproducibility/versions.lock)):

| Pilha | Versões | Uso |
| :-- | :-- | :-- |
| Nativa (`NS3_5GLENA`) | ns-3.48 `d2add90` + 5G-LENA v5.1 `cedcead` | Cenários S0–S7, S9–S15, G1 e G2, em malha aberta ou fechada; sem E2. Na malha fechada, xApps, rApps e A1 rodam no processo do orquestrador, e o estado da RDL fica no SDL do RIC real |
| NORI (`NORI_NS3`) | ns-3.42 `ab4cce0` + 5G-LENA `78b7179` + NORI `8a30867` com patches (E2AP/E2SM v3.01) | E2 real até o Near-RT RIC, via Helm; S8 e a cadeia E2 de S0–S8 (só a cota de PRB do gNB 0 é atuável) |

Há dois modos de avaliação:

- **Malha aberta:** as propostas vêm de um catálogo fixo (`simulations/ns3/conflicts/catalog.json`), iguais para todos os baselines e sementes. É a avaliação descrita abaixo.
- **Malha fechada:** as propostas vêm das xApps em execução, lendo o KPM do ns-3 a cada janela de 0,2 s (`scripts/closed_loop/orchestrator.py`). Os braços são B0, B3, N12 (RDL-N1 com a RDL-N2) e N12G (N12 sem o critério do grafo). Ver [docs/12](docs/12_xapps_originais_malha_fechada.md) e o [pré-registro 11](docs/preregistros/11_campanha_malha_fechada_s0_s15.md).

Nos dois modos, as ações decididas são aplicadas na RAN durante a simulação por [`simulations/ns3/rdl-nr-common.h`](simulations/ns3/rdl-nr-common.h): cota de PRB pela máscara de RBGs do escalonador, potência do gNB e handover X2. Quatro baselines são comparados com as mesmas propostas e sementes:

| Baseline | Regra |
| :-- | :-- |
| B0 | sem coordenação: cada proposta é aplicada ao chegar |
| B1 | FIFO por janela e alvo |
| B2 | prioridade estática por janela e alvo |
| B3 | RDL-N1: o pipeline real da xApp (`RDLxApp._process_action_group`) no relógio simulado |

Em malha aberta não há E2 nem realimentação de KPM. Metodologia, métricas e resultados em [`docs/06_metodologia_e_resultados.md`](docs/06_metodologia_e_resultados.md).

---

## Início rápido

Pré-requisitos: Python 3.10+, [`uv`](https://docs.astral.sh/uv/), WSL2/Ubuntu com ns-3.48 + 5G-LENA v5.1 compilados (ver o [guia operacional](docs/04_instalacao_e_operacao.md)).

```bash
uv sync --extra test                     # dependências
uv run pytest -q                         # testes (exigem o DBaaS do RIC; ver docs/04)

# Um experimento de conflito, com saída ao vivo e evidência em experiments/runs/
python scripts/certification/run_conflict_experiment.py --scenario S1 --baseline B3 --seed 1001

# Campanha: cenários × baselines × sementes (retomável, paralela)
python scripts/certification/run_conflict_campaign.py --seeds 1001-1005 --jobs 2

# Análise por cenário × baseline e certificação dos gates
python scripts/certification/analyze_conflict_runs.py
python scripts/certification/certify_chain.py
python scripts/certification/generate_campaign_report.py   # relatório: hipóteses, tabelas por semente, conclusões, comandos

# Pilha E2 (NORI + Near-RT RIC + xApp kpm-probe no k3s): trazer uma execução, dissecar o E2 e certificar
bash scripts/collect_nori_run.sh nori_kpm_flowmon_seed1_p1s
python scripts/certification/certify_chain.py

# Cenários de conflito na bancada NORI, ao vivo (Ubuntu do WSL): um cenário, ou a campanha S0–S8 × 5 sementes com certificação
bash scripts/run_nori_scenario.sh S1 1001
bash scripts/run_nori_campaign.sh
bash scripts/run_native_campaign.sh        # campanha nativa S0–S7 × B0–B3 + análise, certificação e relatório
bash scripts/observe/panel.sh              # painel padrão (tmux, 6 abas): NORI, RDL, KPM e cotas, RIC, rApps e A1, E2AP (docs/05 §1)
bash scripts/observe/abas.sh k8s           # qualquer aba avulsa (lista: bash scripts/observe/abas.sh); no Windows Terminal: bash scripts/observe/abas.sh abrir-wt (docs/05 §1)
bash scripts/observe/deploy_observability.sh   # InfluxDB + Grafana (Helm); depois influx_live.sh e grafana.sh -> http://localhost:3000 (guia de comandos: docs/05 §2.7; Rancher: §2.8)
```

Executar a xApp (modo local, sem RIC):

```bash
python -m src.main
```

Variáveis principais: `RDL_MODE` (`OFFLINE_SIMULATION`, `GOVERNANCE` ou `O_RAN_INTEROP`; um valor desconhecido impede a partida; ver [docs/02 §2](docs/02_modelo_de_decisao_h_rdl.md#2-modos-de-operação)), `RDL_E2_NODE` (nó E2 assinado, padrão `gnb_01`), `RDL_SERVE_HTTP` (`false` não sobe os servidores 8080/8081), `RAN_BACKEND`, `SUBMGR_URL` (subscrição E2SM-KPM pela API REST do Subscription Manager), `XAPP_HTTP_HOST`, `XAPP_HTTP_PORT`, `XAPP_RMR_PORT`. No modo `O_RAN_INTEROP` a xApp permanece bloqueada enquanto o codec E2 não for validado contra o ASN.1 oficial.

---

## Estrutura do repositório

| Caminho | Conteúdo |
| :-- | :-- |
| `src/` | xApp RDL: `rdl_xapp.py` (orquestração), `core/` (percepção, raciocínio, refinamento), `e2/` (E2AP, KPM, RC, despacho), `infrastructure/` (RMR, SubMgr, SDL), `observability/` |
| `tests/` | testes unitários, de codec, integração e interoperabilidade local |
| `simulations/ns3/` | cenários ns-3 S0–S7, cabeçalho de atuação, catálogo de conflitos (S0–S8; S8 só na bancada NORI) |
| `scripts/certification/` | executor com proveniência, driver de experimentos, campanha, análise e certificador |
| `experiments/runs/` | evidência por execução (manifesto, logs, saídas brutas, hashes) |
| `reports/` | relatórios gerados (`certification/`, `conflicts/`) |
| `reproducibility/` | política de proveniência, versões fixadas, roteiro de reprodução |
| `deploy/` | Helm e Kubernetes (xApp RDL, xApps de referência, bancada NORI) |
| `reference-xapps/` | implementações locais das xApps que geram propostas |
| `docs/` | documentação ([índice](docs/README.md)) |

---

## Documentação

Comece pelo [índice](docs/README.md). Os documentos são numerados na ordem de leitura:

| # | Documento | Conteúdo |
| :-: | :-- | :-- |
| 01 | [Componentes e fluxos](docs/01_componentes_e_fluxos.md) | o que é simulado, emulado ou real; quem registra em quem; protocolos, portas e mensagens RMR; ações; NORI; PCAP e tshark; cada fluxo |
| 02 | [Modelo de decisão da RDL-N1](docs/02_modelo_de_decisao_h_rdl.md) | Safety Guard, percepção, TVS/EEVS, Refinement, despacho e limitações |
| 03 | [Cenários e conflitos](docs/03_cenarios_e_conflitos.md) | tipos de conflito, S0–S8 e o que cada cenário atua na bancada NORI |
| 04 | [Instalação e operação](docs/04_instalacao_e_operacao.md) | pilha nativa, Near-RT RIC, NORI, xApp, dissecação, solução de problemas |
| 05 | [Observabilidade e campanhas](docs/05_observabilidade_e_campanhas.md) | abas ao vivo, InfluxDB e Grafana, campanhas NORI e nativa |
| 06 | [Metodologia e resultados](docs/06_metodologia_e_resultados.md) | desenho, resultados da pilha nativa e da bancada com E2 real |
| 07 | [Certificação, conformidade e achados](docs/07_certificacao_e_achados.md) | gates G0–G6 e registro de achados |
| 08 | [Frameworks e ações críticas](docs/08_frameworks_e_acoes_criticas.md) | frameworks avaliados; ações que não podem esperar a janela (dentro e fora da RDL) |
| 09 | [SMO, Non-RT RIC e rApp](docs/09_smo_non_rt_ric_e_rapp.md) | A1-PMS na bancada, fluxo de ML do MAPPO, passo a passo do SMO completo para o testbed |
| 10 | [Governança hierárquica das xApps](docs/10_governanca_hierarquica_xapps.md) | registro e NetworkPolicy, interceptação por rota, conflito implícito, rApp de governança, supervisão sob demanda; dbaas, NetworkX e Neo4j |
| 11 | [xApps do GreenRAN, rApp e testbed](docs/11_greenran_xapps_rapp_e_testbed.md) | RANSlicer-GreenRAN, EnergySaver-GreenRAN, rApp Resource_Optimizer_GR, backends srsRAN (GERCOM) e OAI (LACIS), passo a passo por laboratório |
| 12 | [xApps originais em malha fechada](docs/12_xapps_originais_malha_fechada.md) | xApps originais propondo em malha fechada nas simulações; baselines B0/B3/N12 |
| 13 | [Modelo de energia](docs/13_modelo_de_energia.md) | instrumentação no ns-3, potência da estação base, métrica por cenário |
| 14 | [Calibração de pesos](docs/14_calibracao_de_pesos.md) | pesos do TVS/EEVS calibrados com dados |
| 15 | [Plano de fatiamento P1 e P4](docs/15_plano_fatiamento_p1_p4.md) | testbed sem slicing: fatia no núcleo (P1) e fatiamento na pilha aberta (P4) |
| 16 | [Detecção de anomalias](docs/16_deteccao_de_anomalias.md) | AD original, AD emulado e conflito implícito na governança |
| 17 | [RIC real em todas as simulações](docs/17_ric_real_em_todas_simulacoes.md) | E2Term, RMR, xApps em pods e A1 real em toda simulação; Release J; RtMgr corrigido |
| 18 | [Implantação em servidor](docs/18_implantacao_em_servidor.md) | bancada completa numa estação maior com `implantar_servidor.sh` |
| 19 | [Comandos no servidor](docs/19_comandos_no_servidor.md) | sequência pronta para copiar e colar |
| 20 | [Clusters k3s e k8s](docs/20_clusters_k3s_e_k8s.md) | k3s ou Kubernetes (kubeadm) e como alternar; manutenção do cluster e diagnóstico de erros |
| 21 | [Demonstração: S8 com a RDL no SDL real](docs/21_demo_s8_validacao_sdl.md) | execução de 2026-12-02 pelo RIC real, passo a passo, com a certificação |
| 22 | [Avaliação do NORI para S0–S15 e do O-RAN SC](docs/22_avaliacao_nori_s0_s15_oran.md) | o que o NORI cobre de S0–S15 e a compatibilidade de KPM, RC, CCC, xApps e rApps com o O-RAN SC |
| 23 | [Patches do NORI](docs/23_relatorio_tecnico_patches_nori.md) | problema, decisão e resultado medido de cada patch do NORI |
| 24 | [Conferência do mapa de artigos para o SBRC 2027](docs/24_conferencia_mapa_sbrc2027.md) | correções de estado do projeto e de atribuição de artigos; datas do SBRC 2027 |
| — | [Pré-registros](docs/preregistros/README.md) | 01 a 11, fixados antes das execuções: desenhos da fase 4 (v2–v7), campanha do G5, conflitos entre células, EEVS aditivo, S9–S15 com G1 e G2, e a campanha em malha fechada S0–S15 |

---

## Licença e autoria

Autor: George Barbosa. Software próprio e código de terceiros (com licença e procedência) em [`AUTHORS.md`](AUTHORS.md).


Apache License 2.0 — ver [`LICENSE`](LICENSE).
