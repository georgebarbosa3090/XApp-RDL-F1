# R2 — Super Revisão: Conhecimentos Específicos (13 blocos do edital)

> 30 questões × 2 pontos. Uma linha por conceito: **o que é** e **com o que a banca confunde**. Para os detalhes, use o Módulo 17 e os módulos de cada bloco.

## Bloco 1 — Engenharia de software
| Conceito | Em uma linha | Confunde com |
|---|---|---|
| RF × RNF | **O que** o sistema faz × **como** (desempenho, segurança, usabilidade, acessibilidade) | — |
| Engenharia de requisitos | Elicitação → análise → especificação → **validação** (é o requisito certo?) → gerenciamento (rastreabilidade) | Verificação (está construído certo?) |
| Scrum 2020 | **PO** (valor e backlog), **SM** (eficácia do time), **Developers** · Daily de **15 min** · DoD é o compromisso do **Incremento** | — |
| Kanban | **Limitar o WIP** e visualizar o fluxo; métricas de *lead time* e *cycle time* | Scrum (Kanban não tem papéis nem sprints) |
| XP | Par, **TDD**, CI, refatoração, pequenas entregas, ritmo sustentável | — |
| Lean | Eliminar **desperdícios**, decidir o mais tarde possível, entregar rápido | — |
| Design Thinking | Empatia → Definição → Ideação → **Protótipo** → Teste | — |
| SOLID | **S**RP (um motivo para mudar) · **O**CP (aberto à extensão, fechado à modificação) · **L**SP (o subtipo substitui o tipo) · **I**SP (interfaces pequenas) · **D**IP (depender de abstrações) | — |
| Padrões GoF | Criacionais (Singleton, Factory, Builder) · Estruturais (Adapter, Facade, Decorator, Proxy) · Comportamentais (**Strategy**, **Observer**, Command, State) | Adapter (converte interface) × Facade (simplifica um subsistema) |
| UML 2.5 | **14 diagramas**: 7 estruturais (classes, objetos, componentes, implantação, pacotes, estrutura composta, perfil) e 7 comportamentais (casos de uso, atividades, estados; interação: sequência, comunicação, visão geral, tempo) | `include` (obrigatório) × `extend` (opcional); agregação (◇) × **composição** (◆, ciclo de vida) |
| Hexagonal | **Portas e adaptadores**; domínio isolado no centro | Camadas |
| Microsserviços | Implantação independente, **um banco por serviço** | SOA com ESB |
| APF | **ALI** (mantido) · **AIE** (referenciado) · **EE** (mantém ALI) · **SE** (**com cálculo**) · **CE** (**sem cálculo**) | SE × CE |
| Git | `rebase` reescreve o histórico; `revert` desfaz com um **novo commit**; o MR do GitLab equivale ao PR | `reset --hard` (descarta) |

## Bloco 2 — Python e Django
- **Mutáveis**: list, dict, set · **imutáveis**: int, str, **tuple**, frozenset · **valor padrão mutável é compartilhado** entre chamadas · `[::-1]` inverte · `try/except/else/finally` (o `else` roda se não houve exceção) · `python -m venv` · o **GIL** limita threads em tarefas de CPU.
- **Django = MVT**: **View ≈ Controller**, **Template ≈ View** · `makemigrations` (**gera**) × `migrate` (**aplica**) · QuerySet é **lazy** · `get()` lança erro se achar 0 ou mais de 1 · **`select_related`** (FK, JOIN) × **`prefetch_related`** (M2M, consulta separada) · *signals* `post_save` · *middleware* em ordem · CSRF com `{% csrf_token %}` · o ORM previne SQL injection · `DEBUG = False` em produção.
- **DRF**: **Serializer** (valida e converte) · **ModelViewSet** (CRUD completo) · **DefaultRouter** (gera a raiz da API) × SimpleRouter · permissões `IsAuthenticated`, `IsAuthenticatedOrReadOnly` (leitura liberada para anônimos), `has_object_permission`.
- **Django Ninja**: **type hints + Pydantic** · **OpenAPI automático** (`/api/docs`) · **síncrono e assíncrono** · integra-se ao Django ORM.
- **Flask**: microframework (Werkzeug + Jinja2), Blueprints · **Node.js**: V8, *event loop*, E/S não bloqueante, npm, Express.

## Bloco 3 — Frontend e UX
- **Flexbox** (1 dimensão) × **Grid** (2 dimensões) · `let`/`const` (bloco) × `var` (função) · `===` · Promise e `async/await` · **TypeScript** = tipagem estática, transpilado para JS.
- **React**: componentes, **props somente leitura**, `useState`, `useEffect`, Virtual DOM, `key` em listas, fluxo **unidirecional**.
- **SPA** (rotas no cliente) · **PWA** (**Service Worker + Manifest + HTTPS**, *offline*) · **WebSocket** (*full-duplex*, **101 Switching Protocols**).
- **CORS**: aplicado **pelo navegador**; *preflight* `OPTIONS`; `Access-Control-Allow-Origin`; **não substitui** a autenticação.
- **WCAG 2.2 (POUR)**, **eMAG** · **10 heurísticas de Nielsen** · tokens em cookie **HttpOnly + Secure + SameSite**.

## Bloco 4 — Integração e sistemas distribuídos
| Item | Resumo |
|---|---|
| REST | ***Stateless***, interface uniforme, cacheável, em camadas |
| Idempotentes | GET, PUT, DELETE, HEAD, OPTIONS · **POST não é** |
| Status | 200 · **201** criado · **204** sem conteúdo · 304 · 400 · **401 não autenticado** · **403 sem permissão** · 404 · 409 · 422 · **429 *rate limit*** · 500 · 502 · **503** · 504 |
| OpenAPI × Swagger | Especificação × ferramentas |
| Webhook | O servidor **chama você** quando há um evento (*push*) |
| API Gateway | Entrada única: autenticação, *rate limit*, roteamento |
| Fila × tópico | Um consumidor por mensagem × *publish/subscribe* |
| RabbitMQ | AMQP; *exchanges* **direct, fanout (para todas as filas), topic, headers** |
| Redis | Em memória, chave-valor, TTL; usado como cache e para sessões |
| Saga × 2PC | Compensação × *commit* em duas fases (bloqueante) |
| *Circuit breaker* | **Fechado** (normal) → **aberto** (falha rápido) → **meio-aberto** (teste) |

## Bloco 5 — DevOps, containers e CI/CD
- **CI** → **entrega contínua (deploy manual)** → **implantação contínua (deploy automático)**.
- **GitLab**: `.gitlab-ci.yml`, *stages*, *jobs* e **runners** · **Jenkins**: `Jenkinsfile`, *agents*, *plugins* · **Terraform** (declarativo, *state*) · **Ansible** (sem agente, SSH, YAML, idempotente).
- **Docker**: `CMD` (padrão, substituível) × `ENTRYPOINT` (fixo) · `ADD` (URL e tar) × `COPY` · `ENV` (*build* e execução) × `ARG` (só *build*) · **`EXPOSE` só documenta** · *multi-stage* **reduz** a imagem · redes bridge, host, none e overlay · volumes × *bind mounts*.
- **Kubernetes**: **apiserver**, **etcd** (estado), **scheduler** (escolhe o node), **controller-manager** · **kubelet** e **kube-proxy** nos nodes · **Pod** = menor unidade · **Deployment** (*rolling update* e *rollback*) · **DaemonSet** (um pod por node) · **StatefulSet** · Service **ClusterIP (padrão)**, **NodePort (30000–32767)**, LoadBalancer · **Ingress** (L7, exige *controller*) · **ConfigMap** × **Secret (base64)** · PV/PVC · **HPA** · *probes liveness* (reinicia) × *readiness* (tira do balanceamento).
- **Segurança de containers**: usuário não root, imagem mínima, **Trivy**, SBOM, sem `--privileged`.

## Bloco 6 — Testes, qualidade e segurança de software
- **Pirâmide**: muitos unitários, alguns de integração, poucos E2E · **regressão** (não quebrou o que já funcionava) · **TDD**: *red → green → refactor* · **BDD**: *Given–When–Then* (Gherkin).
- **Mock** (verifica chamadas) × **stub** (respostas prontas) × **fake** (implementação simplificada) × dummy.
- **SAST** = estático, código, **caixa branca** (SonarQube, Bandit) × **DAST** = em execução, **caixa preta** (**OWASP ZAP**) × **SCA** = dependências.
- **OWASP Top 10 2021**: A01 Broken Access Control · A02 Falhas criptográficas · A03 Injeção (inclui XSS) · A04 Design inseguro · A05 Má configuração · A06 Componentes vulneráveis · A07 Falhas de autenticação · A08 Integridade de software e dados · A09 Falhas de log e monitoramento · A10 SSRF. Na **versão 2025**, A01 continua sendo Broken Access Control (detalhes no Módulo 14).
- **OWASP API 2023**: **API1 BOLA** (trocar o ID na URL dá acesso ao objeto de outra pessoa).
- **SSDLC**: requisitos de segurança → **modelagem de ameaças (STRIDE)** → código seguro → testes → deploy · NIST SSDF (SP 800-218), OWASP SAMM.

## Bloco 7 — SO, virtualização e infraestrutura
| Linux | Comando |
|---|---|
| Serviços | `systemctl restart / enable / status x` · logs: `journalctl -u x` |
| Pacotes | **RHEL**: `dnf`/`yum`, `rpm` · Debian: `apt` |
| Bloquear conta | **`usermod -L`** / `passwd -l` · incluir em grupo: `usermod -aG grupo u` |
| Permissões | `chmod 750` (rwx r-x ---) · umask 022 → 644 e 755 · **SUID 4**, SGID 2, ***sticky* 1** (`/tmp`) |
| Espaço | `df -h` (disco) × **`du -sh dir`** (tamanho da pasta) |
| Processos | `kill -15` (padrão) × **`kill -9`** (forçado) · `nice` de -20 (mais prioridade) a 19 |
| Rede | `ip a` · **`ss -tulpn`** · `nmcli` |
| cron | **minuto, hora, dia do mês, mês, dia da semana** · `0 2 * * 1-5` = 02:00 de segunda a sexta |
| iptables | filter (INPUT, OUTPUT, FORWARD) · nat · **DROP** (silencioso) × **REJECT** (avisa) · `-A` (anexa) × `-I` (insere no topo) · a primeira regra que casar vale |
| SELinux | ***enforcing*, *permissive*, *disabled*** · `setenforce` = **temporário** · `/etc/selinux/config` = **permanente** · `restorecon` e `semanage fcontext` · `setsebool -P` |
| SSH | `PermitRootLogin no`, `PasswordAuthentication no`, chave ed25519 |
| Logs RHEL | `/var/log/messages` e **`/var/log/secure`** |

- **AD**: floresta, domínio, **OU** · **5 FSMO** (Schema e Domain Naming na floresta; **RID, PDC Emulator, Infrastructure** no domínio) · **Kerberos (88)** · **GPO LSDOU** (a última prevalece; *Enforced*; *Block Inheritance*) · `gpupdate /force` · **AGDLP** · NTFS × compartilhamento (vale **a mais restritiva**) · **DHCP DORA** (UDP 67/68), reservas · **WSUS** (o administrador **aprova** as atualizações; clientes apontados por GPO) · **PowerShell** Verbo-Substantivo, *pipeline* de **objetos**.
- **Virtualização**: tipo 1 (**ESXi, Hyper-V, KVM, AHV**) × tipo 2 (VirtualBox) · **vMotion** (VM ligada entre hosts) · **HA** (reinicia, com **breve parada**) × **FT** (**sem parada**) · DRS · **Nutanix HCI** (CVM por nó, Prism, AHV) · ***snapshot* não é backup**.
- **Backup**: incremental (desde o **último backup de qualquer tipo**) × diferencial (desde o **último completo**) · **3-2-1** · **RPO** = perda de dados · **RTO** = tempo de volta · replicação síncrona (RPO ≈ 0) × assíncrona.

## Bloco 8 — Redes
| Item | Resumo |
|---|---|
| OSI | Física, Enlace, Rede, Transporte, Sessão, Apresentação, Aplicação · TCP/IP tem 4 camadas |
| Faixas privadas | **10/8 · 172.16/12 · 192.168/16** · APIPA 169.254/16 |
| Sub-redes | /24 = 256 (254 hosts) · /25 = 128 (126) · **/26 = 64 (62)** · /27 = 32 (30) · /28 = 16 (14) · /29 = 8 (6) · /30 = 4 (2) |
| IPv6 | **128 bits**, sem broadcast · link-local **fe80::/10** · global 2000::/3 · loopback ::1 · **Hop Limit** (equivale ao TTL) · **NDP** (ICMPv6) substitui o ARP · SLAAC |
| VLAN 802.1Q | Tag com VID de **12 bits** · access × **trunk** |
| STP / RSTP | **Evita loops** · *root bridge* = **menor Bridge ID** |
| LACP | **Agrega** enlaces |
| OSPF | **Estado de enlace**, **área 0**, custo, IGP |
| BGP | **Vetor de caminho**, **EGP**, **TCP 179**, entre Sistemas Autônomos |
| RIP | Vetor de distância, até 15 saltos |
| RADIUS | **AAA**, UDP **1812/1813**, 802.1X · TACACS+ usa TCP 49 |
| ACL | **Negação implícita** no fim · padrão perto do **destino** · estendida perto da **origem** |
| IDS × IPS | Alerta (passivo) × **bloqueia (em linha)** |
| WAF | Camada **7**, web (SQLi, XSS) |
| NGFW × UTM | Reconhece **aplicações**, DPI, IPS × tudo em um equipamento |
| SD-WAN | *Overlay* sobre vários links, controle central, rotas por aplicação |
| NOC × SOC | Disponibilidade × **segurança** |
| Cabos | **Cat6A = 10 Gbps a 100 m** · canal de 100 m = 90 m permanentes + 10 m de cordões |

**Portas**: 20/21 FTP · **22 SSH** · 23 Telnet · 25 SMTP · **53 DNS** · 67/68 DHCP · 80 HTTP · 88 Kerberos · 110 POP3 · 123 NTP · 143 IMAP · **161/162 SNMP** · **389 LDAP** · **443 HTTPS** · 445 SMB · **514 Syslog** · 587 SMTP com autenticação · **636 LDAPS** · 993 IMAPS · 995 POP3S · 1433 SQL Server · **1812/1813 RADIUS** · 3306 MySQL · 3389 RDP · **5432 PostgreSQL** · 5672 AMQP · 6379 Redis · 9090 Prometheus · **10050/10051 Zabbix** · **27017 MongoDB**.

## Bloco 9 — Monitoramento e nuvem
- **Zabbix**: server, agent (passivo 10050 / ativo 10051), proxy, *templates*, ***triggers***, SNMP e ICMP · **Prometheus**: ***pull***, `/metrics`, ***exporters***, **PromQL**, **Alertmanager** · **Grafana**: **dashboards** · **EFK/ELK**: Elasticsearch (busca), **Fluentd**/Logstash (coleta), Kibana (visualização) · **Syslog**: UDP 514, severidade **0 Emergência … 7 Depuração** · **SNMP**: 161 (consulta) e **162 (*trap* do agente para o gerente)**; **só o v3 é seguro**.
- **Observabilidade**: métricas, logs e **traces** (OpenTelemetry) · sinais de ouro: latência, tráfego, erros, saturação · SLI → SLO → SLA · 99,9% ≈ 8 h 46 min de parada por ano.
- **NIST**: 5 características (autosserviço, acesso amplo, *pool*, **elasticidade**, serviço medido), IaaS/PaaS/SaaS, nuvem privada, comunitária, pública e híbrida · responsabilidade compartilhada.
- **GCP**: **Compute Engine** (VMs) · **GKE** · **Cloud Run** (contêiner *serverless*) · App Engine · **Cloud Storage** (objetos: Standard, Nearline 30 dias, Coldline 90, Archive 365) · **Cloud SQL** (relacional gerenciado) · BigQuery (DW) · Pub/Sub · VPC **global** · **IAM** (papéis básicos, predefinidos e personalizados; *service accounts*; **herança** Organização → Pasta → Projeto) · **Vertex AI** · custos: *budgets*, descontos por uso contínuo e por compromisso, VMs Spot.

## Bloco 10 — Banco de dados
- **1FN** atômico · **2FN** sem dependência **parcial** (chave composta) · **3FN** sem dependência **transitiva** · **FNBC** todo determinante é chave candidata.
- **ACID**: Atomicidade, Consistência, Isolamento, Durabilidade · anomalias: leitura **suja**, **não repetível** e **fantasma** · **PostgreSQL usa Read Committed por padrão**.
- **DDL** (CREATE, ALTER, DROP, TRUNCATE) · **DML** (INSERT, UPDATE, DELETE, MERGE) · **DCL** (GRANT, REVOKE) · **TCL** (COMMIT, ROLLBACK, SAVEPOINT).
- **PostgreSQL**: MVCC · **VACUUM** (o FULL bloqueia a tabela) · ANALYZE · `EXPLAIN ANALYZE` · índices B-tree (padrão), **GIN** (jsonb, texto) e **BRIN** (tabelas enormes ordenadas) · **`pg_dump`** (um banco) × **`pg_dumpall`** (todos + *roles*) · `pg_basebackup` + WAL = **PITR** · replicação ***streaming*** (*hot standby*) × **lógica** · **`pg_hba.conf`** (scram-sha-256) · **RLS** · PgBouncer · Patroni.
- **PL/pgSQL**: função de trigger `RETURNS trigger`, com `NEW`/`OLD` e `TG_OP` · ***procedure*** é chamada com **`CALL`** e **pode fazer COMMIT**.
- **MongoDB**: documentos BSON, coleções, `_id` · embutir × referenciar · **replica set** (primário + secundários, eleição automática) · **sharding** (*shard key*, `mongos`) · `mongodump` · **habilitar autenticação e restringir `bindIp`**.

## Bloco 11 — Segurança, identidade e LGPD
- **CID** + autenticidade + **não repúdio** (assinatura digital).
- Criptografia **simétrica** (AES; mesma chave; rápida) × **assimétrica** (RSA, ECC; par de chaves). **Sigilo**: cifra com a chave **pública do destinatário**. **Assinatura**: *hash* cifrado com a chave **privada do remetente**. *Hash*: SHA-256 (MD5 e SHA-1 estão quebrados).
- **TLS 1.3**: *handshake* de 1-RTT, só cifras AEAD, **sigilo perfeito (*forward secrecy*) obrigatório**, sem troca de chaves RSA · **ICP-Brasil**: AC-Raiz no **ITI**; certificado **A1** (software) × **A3** (token ou cartão); X.509; CRL e OCSP.
- **OAuth 2.0 = autorização** · **OIDC = autenticação (ID Token JWT)** · **Authorization Code + PKCE** · *Implicit* e *Password* desaconselhados · **JWT** assinado ≠ criptografado · **SAML** = XML (IdP e SP) · **LDAP** 389/636 · **SSO** · **MFA** (fatores de **categorias diferentes**).
- **PAM** (privilegiados, cofre, gravação de sessão) · **ZTNA** (*zero trust*, acesso por aplicação) · **SIEM** (correlação de logs) · NGAV, EDR e XDR · **Wireshark**: filtro de captura BPF (`host`, `port`) × filtro de exibição (`ip.addr ==`, `tcp.port ==`).
- **Varredura de vulnerabilidades** (Nessus, OpenVAS; CVE, CVSS) × **pentest** (exploração autorizada; caixa preta, cinza e branca) · **honeypot** · resposta a incidentes (NIST 800-61: preparação → detecção e análise → contenção, erradicação e recuperação → lições aprendidas).
- **LGPD**: aplica-se a pessoas de direito **público e privado** (arts. 1º e 23) · **dado sensível** inclui saúde, origem racial, religião, opinião política, filiação sindical, vida sexual, genético e biométrico · **10 princípios** (finalidade, adequação, **necessidade**, livre acesso, qualidade, transparência, **segurança**, **prevenção**, não discriminação, **responsabilização**) · **10 bases legais** (art. 7º; o consentimento é só uma delas) · **encarregado (DPO)** · **RIPD** · incidente com risco relevante → comunicar à **ANPD e aos titulares** em até **3 dias úteis** (Resolução CD/ANPD 15/2024) · multa de até **2% do faturamento, limitada a R$ 50 milhões**, **não aplicável a órgãos públicos** (art. 52, § 3º).

## Bloco 12 — IA, IA generativa e agentes
- Aprendizado **supervisionado** (rótulos: classificação, regressão) × **não supervisionado** (agrupamento) × **por reforço** (recompensa).
- **LLM**, **tokens**, **janela de contexto**, **embeddings** (similaridade de cosseno), bancos vetoriais (pgvector, HNSW) · **temperatura** baixa = respostas mais determinísticas · *top-p*.
- **Prompts**: *zero-shot*, *one-shot*, ***few-shot*** (exemplos no prompt), instruções de sistema, **saída estruturada (JSON)**.
- **RAG**: ingestão → ***chunking*** → embeddings → indexação com **metadados** → busca semântica ou **híbrida** → ***reranking*** → geração **ancorada (*grounding*)** com citações → avaliação. **Reduz alucinações** sem precisar de fine-tuning.
- ***Function calling***: o modelo **propõe** a chamada em JSON e **a aplicação executa** · **agente** = LLM + ferramentas + memória + planejamento · **multiagentes** · ***human-in-the-loop*** para ações sensíveis.
- **MCP** (Anthropic, 2024): host → cliente → servidor, **JSON-RPC 2.0**, ***tools, resources, prompts***, transportes stdio e Streamable HTTP · **A2A** (Google, 2025): **agente ↔ agente**, *Agent Card*.
- **N8N**: automação de fluxos *low-code*, auto-hospedável, com nós de agente de IA.
- **Fine-tuning** × **LoRA/PEFT** (**congela o modelo base** e treina adaptadores; QLoRA = 4 bits) × **quantização** (menos VRAM) × **inferência local** (Ollama, vLLM; os dados ficam na instituição).
- **Riscos**: ***prompt injection*** direta × **indireta** (conteúdo recuperado ou externo) · *jailbreak* · ***data poisoning*** · vazamento e exfiltração · **agência excessiva**. **Defesas**: *guardrails*, validação e sanitização de entradas e saídas, **menor privilégio**, isolamento de ferramentas, aprovação humana. Referência: **OWASP Top 10 para LLM (2025)**, em que LLM01 é Prompt Injection.

## Bloco 13 — Governança e contratação de TIC
- **Governança** (avaliar, dirigir, monitorar: **EDM** no COBIT, alta direção) × **gestão** (planejar, construir, executar, monitorar: APO, BAI, DSS e MEA) · **COBIT 2019**: **40 objetivos**.
- **ITIL 4**: Sistema de Valor de Serviço, **7 princípios orientadores**, **34 práticas**, cadeia de valor de 6 atividades, **4 dimensões** · **incidente** (restaurar) × **problema** (causa raiz, erro conhecido, solução de contorno) × **mudança** (padrão = pré-aprovada; normal; emergencial) · **CMDB/IC**.
- **Projetos** (temporários, resultado único) × **programas** (projetos relacionados) × **portfólio** (alinhamento estratégico).
- **BPMN**: evento (círculo), atividade (retângulo arredondado), **gateway XOR "X" (um caminho) / AND "+" (todos) / OR "O" (um ou mais)** · fluxo de **sequência** (dentro do *pool*) × de **mensagem** (tracejado, **entre *pools***) · *pool* × ***lane***.
- **PDTIC (Guia do SISP)**: **Preparação** (equipe, documentos de referência, **princípios e diretrizes**, plano de trabalho) → **Diagnóstico** (resultados do PDTIC anterior, **SWOT**, **capacidade de execução**, **inventário de necessidades**) → **Planejamento** (priorização, metas e ações, pessoal, **orçamento**, **riscos**, aprovação e publicação).
- **IN SGD/ME 94/2022**: **planejamento** (**DFD → ETP → análise de riscos → TR**) → **seleção do fornecedor** → **gestão do contrato** · equipe de planejamento com integrantes **requisitante, técnico e administrativo** · na gestão: **gestor, fiscais técnico, requisitante e administrativo** e **preposto** · pagamento por **resultado e níveis de serviço**.
- **Lei 14.133**: ETP, matriz de riscos, **pregão** para bens e serviços comuns, **Sistema de Registro de Preços**, recebimento provisório e definitivo, sanções.
