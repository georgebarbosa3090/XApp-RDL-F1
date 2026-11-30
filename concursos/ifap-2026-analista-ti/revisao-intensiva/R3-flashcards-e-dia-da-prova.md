# R3 — Flashcards e dia da prova

> Cubra a coluna da direita e responda em voz alta. Marque as que errar e repita **no sábado (05/12)**.

## Legislação (35)
| Pergunta | Resposta |
|---|---|
| Prazo de validade do concurso (CF) | Até 2 anos, prorrogável **uma vez** por igual período |
| Funções de confiança são exercidas por | **Exclusivamente servidores efetivos** |
| Autarquia é criada como? | **Por lei específica** |
| Estabilidade (CF) | **3 anos** de efetivo exercício + avaliação especial por comissão |
| Três formas de o estável perder o cargo | Sentença **transitada em julgado**, **PAD** com ampla defesa e **avaliação periódica** (lei complementar) |
| Prazo para a posse | **30 dias** da publicação do ato de provimento |
| Prazo para entrar em exercício | **15 dias** da posse |
| Não tomou posse → | Ato de provimento **sem efeito** |
| Não entrou em exercício → | **Exoneração** |
| Estágio probatório (texto da Lei 8.112) | **24 meses** |
| Única forma de provimento com posse | **Nomeação** |
| Volta do aposentado | **Reversão** |
| Volta do demitido com demissão invalidada | **Reintegração** |
| Estável inabilitado no estágio de outro cargo | **Recondução** |
| Licença-capacitação | **Até 3 meses** a cada **5 anos**, com remuneração, não acumulável |
| Licença para interesses particulares | **Até 3 anos**, **sem** remuneração |
| Abandono de cargo | Mais de **30 dias consecutivos** |
| Inassiduidade habitual | **60 dias interpolados** em **12 meses** |
| Suspensão máxima | **90 dias** (pode virar multa de 50% por dia) |
| Prescrição da demissão / suspensão / advertência | **5 anos / 2 anos / 180 dias** |
| Prazo do PAD | **60 dias + 60** |
| Comissão do PAD | **3 servidores estáveis** |
| A sindicância pode aplicar | Advertência ou **suspensão de até 30 dias** |
| Prazo para recorrer (Lei 9.784) | **10 dias** |
| Máximo de instâncias recursais | **3** |
| Não podem ser delegados | Atos **normativos**, **decisão de recursos** e competência **exclusiva** |
| Decadência para anular ato favorável | **5 anos** (salvo má-fé) |
| Pena da Comissão de Ética | **Censura** |
| Órgãos da Rede Federal (Lei 11.892) | IFs, UTFPR, CEFET-RJ e MG, escolas técnicas vinculadas às universidades, Colégio Pedro II |
| Percentuais mínimos de vagas do IF | **50%** técnico de nível médio · **20%** licenciaturas |
| Natureza do Conselho Superior / Colégio de Dirigentes | **Consultivo e deliberativo / só consultivo** |
| Quem nomeia o Reitor? Mandato? | **Presidente da República**; **4 anos**, **1 recondução** |
| Níveis da carreira TAE (Lei 11.091) | Classificação **A–E** · capacitação **I–IV** |
| Progressão por mérito depende de | **Avaliação de desempenho** |
| Improbidade (após a Lei 14.230) | **Só dolosa**; rol do art. 11 **taxativo**; prescrição em **8 anos** |

## Português (10)
| Pergunta | Resposta |
|---|---|
| "Haviam problemas" está certo? | Não: **havia** (haver = existir é impessoal) |
| "Fazem dois anos" está certo? | Não: **faz** dois anos |
| "Mais de um servidor" + verbo | **Singular** |
| Há crase antes de "Vossa Senhoria"? | **Não** |
| Teste da crase | Troque por uma palavra masculina: se virar "**ao**", há crase |
| "Assistir" no sentido de ver | **Assistir a** |
| "Preferir" | Preferir X **a** Y (nunca "do que") |
| Próclise obrigatória | Com palavra atrativa (não, que, nunca, quem, advérbio) |
| Prosopopeia | Atribuir características humanas a seres inanimados |
| Derivação regressiva | Substantivo formado do verbo por redução (abandonar → **abandono**) |

## Específicos (45)
| Pergunta | Resposta |
|---|---|
| 401 × 403 | **Não autenticado** × **sem permissão** |
| Código de "criado" | **201** |
| POST é idempotente? | **Não** |
| `makemigrations` × `migrate` | **Gera** × **aplica** |
| `select_related` × `prefetch_related` | FK com **JOIN** × M2M com **consulta separada** |
| Django: a View equivale a | **Controller** do MVC |
| Django Ninja usa | **Type hints + Pydantic**, **OpenAPI automático**, síncrono e assíncrono |
| DefaultRouter × SimpleRouter | O DefaultRouter gera a **raiz da API** |
| Tupla é mutável? | **Não** (a concatenação gera uma **nova** tupla) |
| `"ifap"[::-1]` | **"pafi"** |
| PWA exige | **Service Worker + Manifest + HTTPS** |
| Status do *handshake* do WebSocket | **101** |
| CORS protege a API de clientes que não são navegadores? | **Não** |
| Estados do *circuit breaker* | **Fechado, aberto, meio-aberto** |
| *Exchange fanout* | Entrega a **todas as filas** vinculadas |
| `EXPOSE` publica a porta? | **Não** (só documenta; quem publica é o `-p`) |
| `ARG` × `ENV` | **Só no build** × build **e execução** |
| Menor unidade do Kubernetes | **Pod** |
| Onde fica o estado do cluster | **etcd** |
| Faixa do NodePort | **30000–32767** |
| Secret do Kubernetes é criptografado? | **Não** por padrão (é **base64**) |
| Escala pods por CPU | **HPA** |
| Entrega contínua × implantação contínua | Deploy **manual** × **automático** |
| Arquivo de pipeline do GitLab | **`.gitlab-ci.yml`** |
| SAST × DAST | Código estático (caixa branca) × aplicação em execução (caixa preta) |
| Formato do BDD | **Given–When–Then** |
| Bloquear conta Linux | **`usermod -L`** |
| Tamanho de uma pasta | **`du -sh`** |
| SELinux permanente | **`/etc/selinux/config`** |
| DROP × REJECT | Silencioso × avisa a origem |
| Ordem de processamento da GPO | **LSDOU** (a última prevalece) |
| FSMO únicas na floresta | **Schema Master** e **Domain Naming Master** |
| HA × FT (VMware) | Reinicia com breve parada × **sem parada** |
| RPO × RTO | **Perda de dados** tolerada × **tempo** de recuperação |
| /26: hosts utilizáveis | **62** |
| OSPF × BGP | Estado de enlace, IGP × vetor de caminho, **EGP, TCP 179** |
| STP × LACP | **Evita loops** × **agrega** enlaces |
| Coleta do Prometheus | ***Pull*** em `/metrics` |
| Porta do *trap* SNMP | **UDP 162** (do agente para o gerente) |
| Severidade 0 do Syslog | **Emergência** |
| Viola a 2FN | **Dependência parcial** de chave composta |
| Isolamento padrão do PostgreSQL | **Read Committed** |
| OAuth × OIDC | **Autorização** × **autenticação** (ID Token) |
| MCP × A2A | Agente ↔ **ferramentas** × agente ↔ **agente** |
| "Princípios e diretrizes" no PDTIC | Fase de **Preparação** |

## ✅ Checklist do dia da prova (domingo, 06/12)
- [ ] **Documento oficial original com foto** (RG, CNH, passaporte, carteira de trabalho, carteira funcional ou de conselho). **Não valem** cópia nem documento digital em captura de tela.
- [ ] **Caneta esferográfica de tinta azul ou preta, de material transparente** (leve duas).
- [ ] Local conferido na **convocação de 30/11** (concursopublico.ifap.edu.br).
- [ ] Chegar até **13h30**. **Portões fecham às 14h15**; prova das **14h30 às 18h30**.
- [ ] Almoço leve; água; agasalho.
- [ ] Celular **desligado** e guardado, conforme as regras do edital (item 9.5, materiais proibidos).
- [ ] Na prova: **Específicos primeiro** (≈ 1 h 50) → Legislação (55 min) → Português (35 min) → cartão (30 min).
- [ ] Depois: gabarito preliminar em **09/12** e recursos em **10 e 11/12**.
