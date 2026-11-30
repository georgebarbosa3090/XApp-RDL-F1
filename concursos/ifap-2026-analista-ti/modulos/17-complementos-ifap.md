# Módulo 17 — Complementos IFAP (itens do edital que os módulos 4 a 16 não cobrem)

> Este módulo foi escrito **especificamente para o edital do IFAP**. Ele cobre o que o edital nomeia e os outros módulos não tratam: **Python/Django/DRF/Django Ninja**, frontend, integração, **Kubernetes**, **Linux RHEL e Windows Server**, **virtualização (VMware, Hyper-V, Nutanix)**, redes avançadas, **Zabbix/Prometheus/Grafana/EFK**, **GCP**, PostgreSQL administrado, MongoDB em operação, identidade (SAML, JWT, PAM, ZTNA), **MCP/A2A/LoRA/N8N**, **BPMN**, **Ponto de Função** e o **Guia de PDTIC do SISP**.
> **Item do edital com ferramenta nomeada = prioridade A.** O edital do IFAP cita mais de 100 ferramentas; as bancas costumam cobrar **definições e comandos básicos** de cada uma.

## 1. Engenharia de software — complementos (edital, bloco 1)

### 1.1 Métricas: Análise de Pontos de Função (APF, IFPUG / SISP)
| Função | Sigla | O que é | Complexidade baixa / média / alta (PF) |
|---|---|---|:-:|
| Arquivo Lógico Interno | **ALI** | Grupo de dados **mantido** dentro da fronteira da aplicação | 7 / 10 / 15 |
| Arquivo de Interface Externa | **AIE** | Grupo de dados **apenas referenciado**, mantido por **outra** aplicação | 5 / 7 / 10 |
| Entrada Externa | **EE** | Processa dados vindos de fora e **mantém ALI** (incluir, alterar, excluir) | 3 / 4 / 6 |
| Saída Externa | **SE** | Envia dados para fora **com cálculo, dado derivado ou alteração de ALI** | 4 / 5 / 7 |
| Consulta Externa | **CE** | Recupera e apresenta dados **sem cálculo** nem dado derivado | 3 / 4 / 6 |

- A complexidade vem de **TD** (tipos de dados), **TR** (tipos de registro, para ALI e AIE) e **AR** (arquivos referenciados, para EE, SE e CE).
- **Tipos de contagem**: projeto de **desenvolvimento**, projeto de **melhoria** e **aplicação** (*baseline*).
- **Contagem indicativa (NESMA)**: usa só as funções de dados (ALI = 35 PF, AIE = 15 PF). **Contagem estimativa**: identifica todas as funções e assume complexidade **baixa** para as de dados e **média** para as transacionais.
- O **fator de ajuste** (VAF, 14 características gerais) é **opcional** nas versões atuais e não entra na contagem ISO.
- No setor público federal, a referência é o **Roteiro de Métricas de Software do SISP**.

### 1.2 Lean, Kanban, Design Thinking e XP
- **Lean Software Development** (Poppendieck), 7 princípios: **eliminar desperdícios**, **amplificar o aprendizado**, **decidir o mais tarde possível**, **entregar o mais rápido possível**, **dar poder à equipe**, **construir integridade** e **otimizar o todo**.
- **Kanban**: **visualizar o fluxo**, **limitar o WIP** (trabalho em progresso), gerenciar o fluxo, tornar as políticas explícitas, criar ciclos de feedback e melhorar colaborativamente. **Lead time** = do pedido à entrega; **cycle time** = do início do trabalho à entrega.
- **Design Thinking** (d.school, Stanford): **Empatia → Definição → Ideação → Prototipação → Teste**. O **Duplo Diamante** tem as fases Descobrir, Definir, Desenvolver e Entregar (divergir e convergir duas vezes).
- **XP**: valores de **comunicação, simplicidade, feedback, coragem e respeito**. Práticas: **programação em par**, **TDD**, **integração contínua**, **refatoração**, pequenas entregas (*releases*), propriedade coletiva do código, design simples, **ritmo sustentável**, padrões de código, cliente presente e jogo do planejamento.
- **Scrum (Guia 2020)**: 3 responsabilidades (**Product Owner, Scrum Master e Developers**), 5 eventos (a **Sprint** contém a **Planning**, a **Daily de 15 min**, a **Review** e a **Retrospective**), 3 artefatos com seus compromissos (**Product Backlog → Meta do Produto**; **Sprint Backlog → Meta da Sprint**; **Incremento → Definição de Pronto**). Para Sprint de 1 mês: Planning até **8 h**, Review até **4 h**, Retrospective até **3 h**.

### 1.3 Arquiteturas
| Arquitetura | Ideia central |
|---|---|
| **Em camadas** | Apresentação → negócio → dados; cada camada só usa a de baixo |
| **Hexagonal** (Portas e Adaptadores, Alistair Cockburn) | O **domínio fica no centro**, isolado. **Portas** são interfaces; **adaptadores** as implementam. Há adaptadores **primários (*driving*)**, como API REST e CLI, e **secundários (*driven*)**, como banco e fila. Facilita testes e a troca de tecnologia |
| **SOA** | Serviços corporativos reutilizáveis, muitas vezes integrados por um **ESB** (barramento inteligente) |
| **Microsserviços** | Serviços pequenos, **implantáveis de forma independente**, cada um com o **seu próprio banco** ("*smart endpoints, dumb pipes*") |
| **Modular (monólito modular)** | Uma única implantação, com módulos de fronteiras bem definidas |
| **Cliente-servidor** | O cliente pede e o servidor processa; base da web |

- **Teorema CAP**: em sistema distribuído com **partição** de rede, escolhe-se entre **consistência** e **disponibilidade**.
- **Interoperabilidade no governo**: padrões **e-PING**, integração por APIs, Conecta gov.br.

### 1.4 Git e GitLab
| Comando | Função |
|---|---|
| `git init` / `git clone url` | Cria ou copia um repositório |
| `git add` → `git commit -m` | Prepara (área de *staging*) e grava a alteração |
| `git branch nome` / `git switch -c nome` | Cria um branch / cria e muda para ele |
| `git merge` | Junta históricos (pode gerar um *merge commit*) |
| `git rebase` | **Reaplica** commits sobre outra base (histórico linear; **não use em branch compartilhado**) |
| `git pull` = `fetch` + `merge` | Traz e integra as mudanças do remoto |
| `git stash` | Guarda alterações temporariamente |
| `git revert` | Cria commit que **desfaz** outro (seguro em histórico publicado) |
| `git reset --hard` | Volta o branch e **descarta** as alterações |
| `git cherry-pick` | Aplica um commit específico |
| `git tag v1.2.0` | Marca uma versão (**SemVer**: MAJOR.MINOR.PATCH) |

- **GitLab**: o **Merge Request (MR)** equivale ao *Pull Request* do GitHub. Tem revisão de código, **aprovações obrigatórias**, **branches protegidos** e pipeline executado no MR.
- **Fluxos de trabalho**: **GitFlow** (branches *main*, *develop*, *feature*, *release* e *hotfix*) × ***trunk-based*** (branches curtos e integração frequente no tronco, o fluxo favorável a CI/CD).

## 2. Python, Django e APIs (edital, bloco 2) — prioridade A

### 2.1 Python essencial
| Tema | Ponto de prova |
|---|---|
| Tipos **mutáveis** | `list`, `dict`, `set`, `bytearray` |
| Tipos **imutáveis** | `int`, `float`, `str`, `tuple`, `frozenset`, `bytes` |
| Estrutura | Blocos por **indentação**; tipagem **dinâmica e forte** (`"1" + 1` gera `TypeError`) |
| Funções | `def f(a, b=2, *args, **kwargs)`; **lambda**; *closures*; **decoradores** (`@`) |
| Exceções | `try / except / else / finally`; `raise`; o `else` roda **se não houve exceção** e o `finally` roda **sempre** |
| Compreensões | `[x*2 for x in lst if x > 0]`; `{k: v for …}` |
| Geradores | `yield` produz valores sob demanda (*lazy*) |
| POO | `class A(B):`; `__init__`; `self`; herança múltipla com MRO; `@property`, `@staticmethod`, `@classmethod` |
| Módulos e pacotes | Um arquivo `.py` é um módulo; uma pasta de módulos é um pacote (com ou sem `__init__.py`) |
| **Ambientes virtuais** | `python -m venv .venv` → `source .venv/bin/activate` → `pip install -r requirements.txt`. Alternativas: `pyproject.toml`, Poetry, `uv`, pip-tools |
| Assíncrono | `async def` / `await` com o módulo `asyncio` |
| GIL | Limita threads em tarefas de **CPU**; para isso use *multiprocessing*. Em tarefas de **E/S**, threads e *async* funcionam bem |

```python
# Fatiamento e comportamento de mutáveis — cai muito
a = [1, 2, 3]; b = a; b.append(4)   # a == [1, 2, 3, 4]  (mesma referência)
c = a[:]                            # cópia rasa
print("abcdef"[1:4], "abcdef"[::-1])  # bcd  fedcba
def f(x, lst=[]):                   # armadilha: o valor padrão mutável é compartilhado entre chamadas
    lst.append(x); return lst
```

### 2.2 Django (padrão MVT)
| Camada | No Django | Equivale no MVC a |
|---|---|---|
| **Model** | Classe em `models.py` (ORM) | Model |
| **View** | Função ou classe que recebe o `request` e devolve a `response` | **Controller** |
| **Template** | HTML com a linguagem de templates do Django | **View** |

| Recurso | O que saber |
|---|---|
| Projeto × app | `django-admin startproject` / `python manage.py startapp` |
| **URLs** | `urls.py` com `path("exames/<int:pk>/", views.detalhe, name="detalhe")` e `include()` |
| **Migrations** | `makemigrations` (gera os arquivos) → `migrate` (aplica no banco); `showmigrations`, `sqlmigrate` |
| **ORM / QuerySets** | `Model.objects.filter()`, `.exclude()`, `.get()` (erro se achar 0 ou mais de 1), `.all()`, `.order_by()`, `.values()`, `.annotate()`, `.aggregate()`, `F()`, `Q()` (lógica OR/AND). **QuerySets são *lazy***: só consultam o banco quando avaliados |
| **N+1** | `select_related` (FK e um-para-um: **JOIN**) × `prefetch_related` (muitos-para-muitos e relação reversa: **consulta separada**) |
| Relacionamentos | `ForeignKey` (com `on_delete=CASCADE / PROTECT / SET_NULL`), `OneToOneField`, `ManyToManyField` |
| **Middleware** | Camadas que processam toda requisição e resposta, **em ordem** (`SecurityMiddleware`, `SessionMiddleware`, `CsrfViewMiddleware`, `AuthenticationMiddleware` etc.) |
| **Formulários** | `forms.Form` / `ModelForm`; `is_valid()` e `cleaned_data` |
| **Autenticação e autorização** | `django.contrib.auth` (`User`, grupos, permissões); `@login_required`, `LoginRequiredMixin`, `@permission_required`; senhas com **PBKDF2** por padrão (Argon2 opcional) |
| Sessões | Guardadas no banco por padrão (também em cache, arquivo ou cookie assinado) |
| **Signals** | `pre_save`, `post_save`, `pre_delete`, `post_delete`, `m2m_changed`; desacoplam ações ("ao salvar X, faça Y") |
| **Cache** | Backends Redis, Memcached, local e banco; cache por view (`@cache_page`), por fragmento de template e de baixo nível |
| **Segurança** | **CSRF** (`{% csrf_token %}`), **XSS** (*autoescape* dos templates), **SQL injection** (o ORM parametriza as consultas), *clickjacking* (`X-Frame-Options`), `SECURE_SSL_REDIRECT`, HSTS, `DEBUG = False` em produção, `ALLOWED_HOSTS`, `SECRET_KEY` fora do código |
| Admin | `django.contrib.admin`, interface administrativa gerada automaticamente |

### 2.3 Django REST Framework (DRF) e Django Ninja
| DRF | Função |
|---|---|
| **Serializer / ModelSerializer** | Converte objetos em JSON e vice-versa, com **validação** (`is_valid()`, `validated_data`) |
| `APIView` / `GenericAPIView` + *mixins* | Views baseadas em classe |
| **ViewSet / ModelViewSet** | Agrupa as ações `list`, `create`, `retrieve`, `update`, `partial_update` e `destroy` |
| **Routers** | `DefaultRouter` (gera as URLs **e** uma página raiz da API) × `SimpleRouter` (sem a raiz) |
| **Autenticação** | `SessionAuthentication`, `BasicAuthentication`, `TokenAuthentication`; JWT por pacote externo (*simplejwt*) |
| **Permissões** | `AllowAny`, `IsAuthenticated`, `IsAdminUser`, `IsAuthenticatedOrReadOnly`, `DjangoModelPermissions` e **permissões por objeto** (`has_object_permission`) |
| Outros | *Throttling* (limite de requisições), paginação, filtros, API navegável no browser |

**Django Ninja**: framework de APIs para Django, inspirado no FastAPI. Usa **type hints** e **Schemas Pydantic** para **validação** e serialização, gera **documentação OpenAPI automaticamente** (Swagger UI em `/api/docs`), aceita **views síncronas e assíncronas** (`async def`) e integra-se ao **Django ORM**.

```python
from ninja import NinjaAPI, Schema
api = NinjaAPI()
class ExameOut(Schema):
    id: int
    resultado: str
@api.get("/exames/{exame_id}", response=ExameOut)
def detalhe(request, exame_id: int):
    return Exame.objects.get(id=exame_id, titular=request.user)  # autorização por objeto!
```

### 2.4 Flask e Node.js
- **Flask**: **microframework** WSGI (Werkzeug + Jinja2). Rotas com `@app.route("/x", methods=["GET"])`; **Blueprints** para modularizar; extensões para ORM (SQLAlchemy), login e outras funções.
- **Node.js**: *runtime* JavaScript sobre o **V8**, com **event loop**, **E/S não bloqueante** e *single-thread* (há *worker threads*). Gerenciador de pacotes **npm** (`package.json`); framework **Express**. Indicado para E/S intensiva, como APIs e tempo real.

## 3. Frontend e experiência do usuário (edital, bloco 3)
| Tema | Ponto de prova |
|---|---|
| **HTML5** | Tags semânticas (`header`, `nav`, `main`, `article`, `section`, `footer`), `video` e `audio`, `canvas`, novos tipos de `input`, `localStorage` e `sessionStorage` |
| **CSS3** | **Flexbox** (uma dimensão) × **Grid** (duas dimensões); *media queries* (responsividade, *mobile first*); especificidade: inline > id > classe > tag |
| **JavaScript** | `let` e `const` (escopo de bloco) × `var` (escopo de função, *hoisting*); `===` (sem coerção de tipo); `Promise`, `async/await`, `fetch`; *closures*; o DOM |
| **TypeScript** | Superconjunto do JS com **tipagem estática**, **transpilado** para JS; *interfaces*, *generics*, *enums* |
| **Ajax** | Requisição **assíncrona** sem recarregar a página (`XMLHttpRequest` ou `fetch`) |
| **React** | **Componentes** (funções que retornam **JSX**); **props** (somente leitura, de pai para filho); **estado** (`useState`); **efeitos** (`useEffect`); **Virtual DOM**; `key` em listas; **fluxo de dados unidirecional**; estado global com **Context API**, Redux ou Zustand |
| **SPA** | Uma única página com rotas no cliente (React Router); carrega dados por API |
| **PWA** | **Service Worker** (cache e funcionamento **offline**, *push*), **Web App Manifest** (instalável) e **HTTPS obrigatório** |
| **WebSockets** | Comunicação **bidirecional (*full-duplex*) e persistente** sobre TCP; *handshake* HTTP com **`101 Switching Protocols`**; `ws://` e `wss://` |
| **CORS** | O navegador aplica a **Política de Mesma Origem**. O servidor libera outras origens com `Access-Control-Allow-Origin`. Requisições "não simples" disparam um ***preflight* `OPTIONS`**. CORS **protege o usuário no navegador**; **não é autenticação** da API |
| Autenticação no frontend | Tokens guardados em **cookie `HttpOnly`, `Secure`, `SameSite`** (mais seguro contra XSS que `localStorage`); fluxo **Authorization Code + PKCE** para SPAs |
| **Acessibilidade** | **WCAG 2.2** (princípios **POUR**: Perceptível, Operável, Compreensível, Robusto; níveis A, AA, AAA); **eMAG** (governo federal); ARIA; texto alternativo; contraste; navegação por teclado |
| **Usabilidade e UX** | **10 heurísticas de Nielsen** (visibilidade do status do sistema, correspondência com o mundo real, controle e liberdade, consistência, prevenção de erros, reconhecer em vez de lembrar, flexibilidade, design minimalista, ajudar a recuperar de erros, ajuda e documentação); **arquitetura da informação** (organização, rotulagem, navegação e busca); *wireframes* e protótipos |

## 4. Integração e sistemas distribuídos (edital, bloco 4)
**REST (Fielding)**: cliente-servidor, ***stateless***, *cacheável*, interface uniforme, sistema em camadas e código sob demanda (opcional).

| Método | Seguro? | Idempotente? | Uso |
|---|:-:|:-:|---|
| GET | ✔ | ✔ | Ler |
| POST | ✘ | **✘** | Criar ou processar |
| PUT | ✘ | ✔ | Substituir |
| PATCH | ✘ | não necessariamente | Alterar parcialmente |
| DELETE | ✘ | ✔ | Remover |
| HEAD / OPTIONS | ✔ | ✔ | Cabeçalhos / métodos aceitos (*preflight*) |

| Código | Significado |
|---|---|
| 200 / **201** / **204** | OK / **Criado** (com o cabeçalho `Location`) / **Sem conteúdo** |
| 301 / 302 / 304 | Movido permanentemente / temporariamente / **Não modificado** (cache) |
| 400 / **401** / **403** / 404 / 405 | Requisição inválida / **não autenticado** / **autenticado, mas sem permissão** / não encontrado / método não permitido |
| **409** / 415 / **422** / **429** | Conflito / tipo de mídia não suportado / entidade não processável (validação) / **excesso de requisições** (*rate limit*) |
| 500 / **502** / **503** / **504** | Erro interno / *bad gateway* / **serviço indisponível** / *gateway timeout* |

| Conceito | Definição |
|---|---|
| **OpenAPI / Swagger** | **OpenAPI** é a especificação (YAML/JSON) que descreve a API; **Swagger** é o conjunto de ferramentas (UI, Editor, Codegen) |
| **Webhook** ("API reversa") | O **servidor chama o cliente** (HTTP POST para uma URL cadastrada) quando ocorre um evento: *push* em vez de *polling* |
| **API Gateway** | Ponto único de entrada: roteamento, autenticação, *rate limiting*, agregação e logs |
| **Service Discovery** | Registro e localização dinâmica de serviços (Consul, Eureka, DNS do Kubernetes) |
| Síncrona × assíncrona | Requisição e resposta (HTTP, gRPC) × **mensageria** (desacoplamento no tempo) |
| **Fila × tópico** | Fila: **ponto a ponto** (cada mensagem vai para **um** consumidor). Tópico: ***publish/subscribe*** (cada assinante recebe a sua cópia) |
| **RabbitMQ** | *Message broker* **AMQP**. *Exchanges* **direct, fanout, topic e headers** → *bindings* (com *routing key*) → filas; **ack** de consumo; *dead-letter queue* |
| Kafka | ***Log* distribuído** particionado e persistente; consumidores em grupos; alta vazão e reprocessamento |
| **Transações distribuídas** | **2PC** (*two-phase commit*: bloqueante) × **Saga** (transações locais com **compensação**, por coreografia ou orquestração); padrão ***Outbox*** |
| **Redis** | Armazenamento **em memória** chave-valor (*strings*, *hashes*, listas, *sets*, *sorted sets*), **TTL**, *pub/sub*, persistência **RDB/AOF**. Usado como cache, sessões e filas simples |
| **Balanceamento de carga** | *Round robin*, menos conexões, *IP hash*; **L4** (TCP) × **L7** (HTTP, roteia por URL e cabeçalho) |
| **Escalabilidade** | Vertical (máquina maior) × **horizontal** (mais instâncias) |
| **Circuit breaker** | Estados **fechado** (chamadas normais) → **aberto** (falha rápido, sem chamar) → **meio-aberto** (testa a recuperação) |
| **Rate limiting** | Algoritmos *token bucket*, *leaky bucket* e janela fixa ou deslizante; responde **429** |
| **Versionamento de APIs** | Na URI (`/v1/`), em cabeçalho ou em parâmetro; nunca quebrar contratos sem nova versão |
| Resiliência | *Retry* com *backoff* exponencial, *timeout*, *bulkhead*, *fallback*, **idempotência** |

## 5. Containers, Kubernetes e CI/CD (edital, bloco 5)

### 5.1 Docker
| Instrução do Dockerfile | Função |
|---|---|
| `FROM` | Imagem base (**multi-stage**: vários `FROM` para gerar imagens finais menores) |
| `RUN` | Executa um comando **no build**, criando uma camada |
| `CMD` × `ENTRYPOINT` | `CMD` = comando e argumentos **padrão** (substituíveis no `docker run`); `ENTRYPOINT` = executável fixo |
| `COPY` × `ADD` | `ADD` também aceita **URL** e **extrai tar**; prefira `COPY` |
| `ENV` × `ARG` | `ENV` vale no **build e na execução**; `ARG` só no **build** |
| `EXPOSE` | **Documenta** a porta (não publica; quem publica é o `-p`) |
| `WORKDIR`, `USER`, `VOLUME`, `HEALTHCHECK` | Diretório, usuário (**não rode como root**), ponto de volume e verificação de saúde |

- `docker run -d -p 8080:80 -v dados:/var/lib/app --name app imagem`; `docker ps`, `logs`, `exec -it`, `build -t`, `push` e `pull`.
- **Redes**: `bridge` (padrão), `host`, `none` e `overlay` (Swarm). **Armazenamento**: **volumes** (gerenciados pelo Docker), ***bind mounts*** (pasta do host) e `tmpfs`.
- **Docker Compose**: `compose.yaml` com `services`, `networks` e `volumes`; `docker compose up -d` e `down`.
- **Registries**: Docker Hub, **GitLab Container Registry**, Harbor e Artifact Registry (GCP).

### 5.2 Kubernetes
| Componente | Função |
|---|---|
| **kube-apiserver** | Porta de entrada do *control plane* (toda operação passa por ele) |
| **etcd** | Banco **chave-valor** com o **estado do cluster** |
| **kube-scheduler** | Escolhe **em qual node** o pod vai rodar |
| **kube-controller-manager** | Laços de controle que levam o estado atual ao **estado desejado** |
| **kubelet** (em cada node) | Garante que os contêineres dos pods estão rodando |
| **kube-proxy** (em cada node) | Regras de rede para os Services |
| Container runtime | containerd ou CRI-O |

| Objeto | Função |
|---|---|
| **Pod** | **Menor unidade** implantável: um ou mais contêineres que compartilham rede e volumes |
| **Deployment** | Gerencia *ReplicaSets*; faz ***rolling update*** (`maxSurge`, `maxUnavailable`) e **rollback** (`kubectl rollout undo`) |
| StatefulSet / **DaemonSet** / Job e CronJob | Pods com identidade estável / **um pod por node** / tarefas pontuais e agendadas |
| **Service** | IP e DNS estáveis para um conjunto de pods: **ClusterIP** (padrão, interno), **NodePort** (portas **30000–32767**), **LoadBalancer** e ExternalName |
| **Ingress** | Roteamento **HTTP/HTTPS (L7)** por host e caminho; precisa de um **Ingress Controller** (ex.: NGINX) |
| **Namespace** | Isolamento lógico (cotas, RBAC) |
| **ConfigMap** × **Secret** | Configuração não sensível × dado sensível. O Secret é **codificado em base64, não criptografado por padrão**: habilite a criptografia em repouso e restrinja o acesso via RBAC |
| **PV / PVC / StorageClass** | Volume persistente / **pedido** de volume / provisionamento dinâmico |
| **HPA** | ***Horizontal Pod Autoscaler***: ajusta o número de réplicas por métrica (CPU, memória, métricas customizadas); depende do *metrics-server* |
| *Probes* | ***Liveness*** (reinicia o contêiner travado), ***readiness*** (tira o pod do balanceamento até ficar pronto) e ***startup*** |
| RBAC / NetworkPolicy | Quem pode fazer o quê / quem fala com quem na rede |

`kubectl apply -f arquivo.yaml` · `get pods -n ns` · `describe` · `logs -f` · `exec -it` · `scale deployment x --replicas=3` · `rollout status` e `rollout undo`.

### 5.3 CI/CD, IaC e DevSecOps
- **Integração contínua** (merge frequente com build e testes automáticos) → **Entrega contínua** (sempre pronto para produção; o **deploy é manual**, com aprovação) → **Implantação contínua** (deploy **automático** em produção).
- **GitLab CI/CD**: arquivo **`.gitlab-ci.yml`** na raiz, com `stages`, `jobs`, `script`, `rules`, `artifacts`, `cache`, `variables` e `environments`. Os jobs rodam em ***runners***.
- **Jenkins**: **`Jenkinsfile`** com *pipeline declarativo* (`pipeline { agent any; stages { stage('Build') { steps { … } } } }`), *agents* (nodes) e *plugins*.
- **IaC**: **Terraform** (declarativo, guarda *state*, `plan` / `apply`); **Ansible** (**sem agente**, via SSH, *playbooks* YAML **idempotentes**); Puppet e Chef (com agente).
- **Gerenciamento de artefatos**: Nexus, Artifactory, Package Registry do GitLab. **Configuração**: variáveis de ambiente e *secrets* (Vault), nunca no código.
- **Segurança de containers**: imagem mínima (*distroless*, *slim*), **usuário não root**, varredura de imagem (**Trivy**), assinatura (cosign), **SBOM**, `readOnlyRootFilesystem`, sem `--privileged`.
- **DevSecOps no pipeline**: *pre-commit* (busca de segredos) → **SAST** → **SCA** (dependências) → build e varredura da imagem → **DAST** em homologação → IaC *scanning* → monitoramento.

## 6. Testes e segurança de software (edital, bloco 6)
| Conceito | Definição |
|---|---|
| **Pirâmide de testes** | Muitos **unitários** na base → **integração** → poucos **E2E / UI** no topo |
| Unitário / integração / sistema / aceitação | Unidade isolada / interação entre módulos / sistema completo / validação pelo **usuário** (UAT) |
| **Regressão** | Garante que a mudança **não quebrou** o que já funcionava |
| *Smoke* | Verificação rápida do essencial depois do deploy |
| **TDD** | **Red → Green → Refactor** (o teste é escrito antes do código) |
| **BDD** | Cenários em linguagem natural **Gherkin**: ***Given – When – Then*** (Cucumber, behave) |
| **Dublês de teste** | **Dummy** (só preenche parâmetro); **stub** (respostas prontas); **mock** (verifica **interações e chamadas**); **spy**; **fake** (implementação simplificada, ex.: banco em memória) |
| **Cobertura** | De linhas, **de ramos (*branches*)** e de condições. Cobertura alta **não garante** ausência de defeitos |
| Ferramentas | **pytest** e unittest; Jest; **Selenium**, **Cypress** e **Playwright** (web/E2E); **Postman/Newman** (APIs); JMeter, k6 e Locust (carga) |
| **SAST** | Análise **estática** do código, sem executar (**caixa branca**): SonarQube, Semgrep, **Bandit** (Python) |
| **DAST** | Análise **dinâmica** da aplicação **em execução** (**caixa preta**): **OWASP ZAP**, Burp |
| **SCA** | Análise de **dependências** com CVE: Dependabot, OWASP Dependency-Check, `pip-audit` |
| **SSDLC** | Segurança em todas as fases: requisitos de segurança → **modelagem de ameaças (STRIDE)** → código seguro → testes → deploy → resposta. Referências: **NIST SSDF (SP 800-218)**, **OWASP SAMM** e **Microsoft SDL** |

**OWASP API Security Top 10 (2023)**: **API1 BOLA** (autorização por objeto quebrada: trocar o ID na URL), API2 autenticação quebrada, API3 autorização por **propriedade** de objeto, API4 consumo irrestrito de recursos, API5 autorização por **função** (BFLA), API6 acesso irrestrito a fluxos de negócio sensíveis, API7 SSRF, API8 má configuração de segurança, API9 gestão inadequada do inventário de APIs, API10 consumo inseguro de APIs de terceiros.
**OWASP Top 10**: ver o Módulo 14 (versões 2021 e 2025). **A01 – Broken Access Control** é o 1º lugar nas duas.

## 7. Linux, Windows Server e virtualização (edital, bloco 7)

### 7.1 Linux (família RHEL: Red Hat, CentOS, Oracle Linux)
| Tarefa | RHEL / CentOS / Oracle | Debian / Ubuntu |
|---|---|---|
| Pacotes | **`dnf`** (sucessor do `yum`), `rpm` | `apt`, `dpkg` |
| Firewall | **`firewalld`** (`firewall-cmd --permanent --add-service=https; firewall-cmd --reload`), com backend nftables | `ufw` / nftables |
| Logs de autenticação | **`/var/log/secure`** | `/var/log/auth.log` |
| Log geral | **`/var/log/messages`** | `/var/log/syslog` |
| Sistema de arquivos padrão | **XFS** | ext4 |
| Usuário do Apache | `apache` | `www-data` |

| Assunto | Comandos e conceitos |
|---|---|
| **systemd** | `systemctl start / stop / restart / reload / status / enable / disable / is-enabled nome`; `journalctl -u nome -f` (logs do serviço), `journalctl -b` (boot atual); *targets*: `multi-user.target` (modo texto) e `graphical.target`; unidades `.service`, `.timer` e `.socket` |
| **Usuários e grupos** | `useradd -m -s /bin/bash u`, `usermod -aG grupo u` (o **-a** evita remover os outros grupos), `userdel -r`, `passwd`; arquivos `/etc/passwd`, **`/etc/shadow`** (*hashes*), `/etc/group`; **bloquear conta**: `usermod -L` ou `passwd -l` (e `chage -E 0` para expirar); `sudo` e `visudo` |
| **Permissões** | `rwx` = 4+2+1; `chmod 750 arq` (dono rwx, grupo r-x, outros nada); `chmod u+x`; `chown user:grupo`; **umask 022** → arquivos 644, diretórios 755. **Bits especiais**: SUID = 4 (executa como o dono, ex.: `passwd`), SGID = 2 (herda o grupo), ***sticky* = 1** (em `/tmp`, só o dono apaga o próprio arquivo); ACLs com `setfacl` e `getfacl` |
| **Discos** | `lsblk`, `df -h` (espaço livre), **`du -sh pasta`** (tamanho legível), `mount`, `/etc/fstab`; **LVM**: `pvcreate` → `vgcreate` → `lvcreate`, `lvextend -r` (e `xfs_growfs`) |
| **Processos** | `ps aux`, `top` / `htop`, `kill -15` (SIGTERM, padrão) × **`kill -9`** (SIGKILL, forçado), `nice` e `renice` (de **-20**, mais prioridade, a 19), `jobs`, `bg`, `fg`, `nohup` |
| **Rede** | `ip addr`, `ip route`, **`ss -tulpn`** (portas abertas; substitui o `netstat`), **`nmcli`** (NetworkManager), `hostnamectl`, `/etc/resolv.conf`, `ping`, `traceroute`, `dig`, `curl` |
| **SSH** (porta 22) | `ssh-keygen -t ed25519`, `ssh-copy-id`, `~/.ssh/authorized_keys`; em `/etc/ssh/sshd_config`: **`PermitRootLogin no`** e **`PasswordAuthentication no`**; `scp`, `sftp`, túnel com `ssh -L` |
| **Bash** | `#!/bin/bash`; `$1`, `$#` (nº de argumentos), `$@`, **`$?`** (código de saída do último comando; 0 = sucesso), `$$` (PID); `if [ -f arq ]; then … fi`; `for i in …; do … done`; redirecionamento `>`, `>>`, `2>`, `2>&1`, `|`; `grep`, `sed`, `awk`, `find`, `xargs` |
| **cron** | `crontab -e`; campos **minuto, hora, dia do mês, mês, dia da semana**. Ex.: `0 2 * * 1-5 /backup.sh` (às 02:00, de segunda a sexta); `*/15 * * * *` (a cada 15 min). O `/etc/crontab` tem também o campo **usuário**. Alternativa: *systemd timers* |
| **iptables** | Tabelas **filter** (cadeias INPUT, OUTPUT, FORWARD), **nat** (PREROUTING, POSTROUTING) e mangle. Alvos **ACCEPT**, **DROP** (descarta em silêncio) e **REJECT** (descarta e avisa a origem), LOG, MASQUERADE, DNAT e SNAT. Opções `-A` (anexa), `-I` (insere no topo), `-D`, `-L -n -v`, `-F`, `-P INPUT DROP` (política padrão). Ex.: `iptables -A INPUT -p tcp --dport 22 -s 10.0.0.0/24 -j ACCEPT`. **A ordem das regras importa** (vale a primeira que casar) |
| **SELinux** | **MAC** (controle de acesso **obrigatório**, além do DAC tradicional). Modos ***enforcing***, ***permissive*** (só registra) e *disabled*. `getenforce`; `setenforce 0/1` (**temporário**); para persistir, use **`/etc/selinux/config`**. Contextos `user:role:type:level` (`ls -Z`); `chcon` (temporário) × `restorecon` e `semanage fcontext` (persistente); **booleans** com `getsebool` e `setsebool -P`; `audit2allow` |
| **Hardening** | Desativar serviços desnecessários, manter atualizações, SSH só com chave, menor privilégio, **CIS Benchmarks**, `fail2ban`, `auditd`, partições com `noexec`/`nosuid`, logs centralizados |

### 7.2 Windows Server e Active Directory
| Tema | Ponto de prova |
|---|---|
| **AD DS** | Domínio, árvore, **floresta** (limite de segurança), **OU** (para delegar e aplicar GPO), **controlador de domínio (DC)** e **catálogo global** |
| **Funções FSMO** (5) | Na floresta: **Schema Master** e **Domain Naming Master**. No domínio: **RID Master**, **PDC Emulator** (horário, senhas, bloqueios) e **Infrastructure Master** |
| Autenticação | **Kerberos** (porta 88, padrão) × NTLM (legado); **LDAP** 389 e LDAPS 636 |
| Grupos | Tipos **segurança × distribuição**; escopos **domínio local, global e universal**; estratégia **AGDLP** (contas → global → domínio local → permissão) |
| **GPO** | Ordem de processamento **LSDOU**: **L**ocal → **S**ite → **D**omínio → **O**U; **a última aplicada prevalece**. ***Enforced*** (impõe) × ***Block Inheritance*** (bloqueia herança); configuração de **Computador** × **Usuário**; `gpupdate /force` e `gpresult /r` |
| **DNS** | Zonas **integradas ao AD**; registros A, AAAA, CNAME, MX, **SRV** (localizar os DCs), PTR |
| **DHCP** | Processo **DORA** (Discover, Offer, Request, Ack), portas **UDP 67/68**; escopo, **exclusões**, **reservas** (IP fixo por MAC), opções (gateway, DNS) |
| **PowerShell** | Cmdlets **Verbo-Substantivo** (`Get-Service`, `Get-Process`, `Get-ADUser`, `New-ADUser`, `Restart-Computer`); o *pipeline* passa **objetos**; `Get-Help`, `Get-Command`; `Set-ExecutionPolicy` |
| **WSUS** | Servidor **interno** de atualizações da Microsoft: sincroniza com o Microsoft Update, o administrador **aprova** as atualizações por grupo de computadores e os clientes são apontados por **GPO** |
| Permissões | **NTFS × compartilhamento**: vale a **mais restritiva** das duas; **Negar** prevalece sobre Permitir |

### 7.3 Virtualização, infraestrutura hiperconvergente e continuidade
| Conceito | Definição |
|---|---|
| **Hypervisor tipo 1** (*bare metal*) | Roda direto no hardware: **VMware ESXi**, **Hyper-V**, KVM, Xen, **Nutanix AHV** |
| **Hypervisor tipo 2** (hospedado) | Roda sobre um sistema operacional: VirtualBox, VMware Workstation |
| **VMware vSphere** | **vCenter** (gerência central); **vMotion** (migra a VM **ligada** entre hosts); **Storage vMotion** (migra os discos); **HA** (reinicia as VMs em outro host após falha, **com breve indisponibilidade**); **FT** (*Fault Tolerance*: VM sombra, **sem indisponibilidade**); **DRS** (balanceia a carga) |
| **Hyper-V** | Live Migration, *Failover Cluster*, **Hyper-V Replica** (replicação assíncrona), *checkpoints* |
| **Nutanix** | **HCI**: computação, armazenamento e virtualização nos mesmos nós x86. **AOS** com *Distributed Storage Fabric*, uma **CVM (Controller VM) por nó**, **Prism** (gerência) e o hypervisor **AHV**. Escala adicionando nós; usa **localidade de dados** |
| **Snapshot** | Estado da VM em um ponto no tempo. **Não é backup**: depende do disco original e degrada o desempenho se for mantido por muito tempo |
| Armazenamento | **SAN** (bloco: iSCSI, Fibre Channel) × **NAS** (arquivo: NFS, SMB) × **vSAN/HCI** |
| Redes virtuais | vSwitch, *distributed switch*, *port groups*, VLAN *tagging* |
| **Backup** | **Completo**; **incremental** (o que mudou desde o **último backup de qualquer tipo**: backup rápido, restauração lenta); **diferencial** (o que mudou desde o **último completo**: restauração com completo + último diferencial) |
| **Regra 3-2-1** | **3 cópias**, em **2 mídias** diferentes, **1 fora do local**. Variante 3-2-1-1-0: mais 1 cópia **imutável ou offline** e **0** erros na verificação |
| **RPO × RTO** | **RPO** = quanta **perda de dados** se tolera (define a frequência do backup) × **RTO** = em quanto **tempo** o serviço deve voltar |
| Replicação | **Síncrona** (RPO ≈ 0, exige baixa latência) × **assíncrona** (aceita perda pequena; serve para longas distâncias) |
| Sites de DR | **Quente** (pronto, RTO de minutos), **morno** e **frio** (só a infraestrutura) |
| Continuidade | **BIA** (análise de impacto no negócio), **PCN/PCO**, **DRP**, **ISO 22301** |

## 8. Redes e serviços de infraestrutura — complementos (edital, bloco 8)
| Tema | Ponto de prova |
|---|---|
| **VLAN (802.1Q)** | *Tag* de 4 bytes com VID de 12 bits (**4094 VLANs** utilizáveis). Porta **access** (uma VLAN) × **trunk** (várias VLANs marcadas); a VLAN nativa trafega **sem tag** |
| **STP (802.1D)** | Evita **loops** de camada 2; elege a ***root bridge*** (**menor Bridge ID**); estados bloqueio, escuta, aprendizado, encaminhamento e desabilitado. **RSTP (802.1w)** converge mais rápido; MSTP (802.1s) |
| **LACP (802.3ad / 802.1AX)** | **Agregação de links** (EtherChannel/LAG): mais banda e redundância |
| **Wi-Fi** | 802.11n (Wi-Fi 4), ac (Wi-Fi 5), **ax (Wi-Fi 6/6E)**, be (Wi-Fi 7); **WPA3** (SAE); **controladora (WLC)** gerencia APs leves (CAPWAP); **captive portal** = página de login antes de liberar a rede |
| **RADIUS** | **AAA** (autenticação, autorização e contabilização), **UDP 1812/1813**, usado no **802.1X** (EAP) e no Wi-Fi corporativo. **TACACS+**: TCP 49, separa as três funções e criptografa o pacote inteiro |
| **NAT / PAT** | Traduz IPs privados para públicos; o PAT usa **portas** para muitos hosts num só IP |
| **ACL** | Lista ordenada com **negação implícita** no final. Padrão (só origem) **perto do destino**; estendida (origem, destino, protocolo e porta) **perto da origem** |
| **OSPF** | **Estado de enlace** (Dijkstra/SPF), IGP; **áreas** com a **área 0 (backbone)**; métrica = **custo** (baseado na banda); distância administrativa 110 |
| **BGP** | **Vetor de caminho**, EGP entre **Sistemas Autônomos (ASN)**, **TCP 179**; eBGP (entre AS) × iBGP (dentro do AS). É o protocolo que faz a Internet funcionar |
| RIP | Vetor de distância, métrica = saltos (**máximo 15**) |
| **Sistema Autônomo** | Conjunto de redes sob uma mesma política de roteamento, com ASN atribuído pelo RIR (**LACNIC**; no Brasil, NIC.br/Registro.br); troca de tráfego em **IX.br (PTT)** |
| **VPN** | **IPsec** (AH = integridade; **ESP = confidencialidade**; modos túnel e transporte; IKE) × **SSL/TLS VPN**; *site-to-site* × acesso remoto |
| **QoS** | DiffServ (marcação **DSCP**) × IntServ (RSVP); filas; *policing* (descarta o excesso) × *shaping* (enfileira o excesso) |
| **SD-WAN** | WAN definida por software: *overlay* sobre vários links (MPLS, internet, 4G/5G), **controle centralizado** e roteamento **por aplicação** |
| **UTM × NGFW** | UTM = várias funções num só equipamento (firewall, antivírus, filtro web, VPN). **NGFW** = firewall com **reconhecimento de aplicação**, inspeção profunda de pacotes, **IPS integrado** e identidade do usuário |
| **Proxy** | ***Forward*** (protege e controla os clientes) × **reverso** (fica na frente dos servidores: balanceamento, TLS, cache, WAF) |
| **IDS × IPS** | IDS **detecta e alerta** (passivo, fora do fluxo); IPS fica **em linha** e **bloqueia** |
| **WAF** | Firewall de **aplicação web (L7)**: SQLi, XSS, regras OWASP CRS |
| **Anti-DDoS** | Mitigação volumétrica (centros de limpeza, *scrubbing*), *rate limiting*, CDN |
| **NOC × SOC** | NOC = **disponibilidade e desempenho** da rede × SOC = **segurança**: monitoramento, detecção e resposta a incidentes |
| **Cabeamento** | Cat5e (1 Gbps, 100 m), Cat6 (1 Gbps a 100 m; 10 Gbps até ~55 m), **Cat6A (10 Gbps, 100 m)**; fibra **multimodo** (curta distância) × **monomodo** (longa); canal de **100 m** = 90 m de enlace permanente + 10 m de cordões (NBR 14565) |

## 9. Monitoramento, observabilidade e GCP (edital, bloco 9)
| Ferramenta | O que é |
|---|---|
| **Zabbix** | Monitoramento corporativo: **server**, **agent** (passivo: o servidor consulta, porta **10050**; ativo: o agente envia, porta **10051** do servidor), **proxy** (sites remotos), **templates**, *items*, ***triggers***, *actions*; coleta via agente, **SNMP**, **ICMP**, IPMI e JMX |
| **Prometheus** | Banco de **séries temporais** com coleta ***pull*** (faz *scraping* do endpoint `/metrics`); **PromQL**; ***exporters*** (ex.: `node_exporter`); **Alertmanager**; *Pushgateway* para jobs curtos; porta 9090 |
| **Grafana** | **Visualização e dashboards** com várias fontes de dados (Prometheus, Zabbix, Elasticsearch, Loki, SQL) e alertas |
| **Elasticsearch** | Motor de **busca e análise** distribuído (Lucene), com índices e *shards* |
| **Kibana** | Visualização dos dados do Elasticsearch |
| **Fluentd** | Coletor de logs unificado (projeto CNCF), com *plugins* de entrada e saída (pilha **EFK** = Elasticsearch + Fluentd + Kibana; na **ELK**, o Logstash faz esse papel) |
| **Syslog** | Protocolo de logs (**UDP 514**, RFC 5424), com **8 severidades**: 0 Emergência, 1 Alerta, 2 Crítico, 3 Erro, 4 Aviso, 5 Notificação, 6 Informação, 7 Depuração |
| **SNMP** | Gerente e agente, **MIB** e **OID**; consultas na **UDP 161** e *traps* na **UDP 162**. v1/v2c usam *community* em texto claro; **v3** tem **autenticação e criptografia** |
| **ICMP** | `ping` (*echo request* tipo 8 / *reply* tipo 0), `traceroute` (TTL excedido) |

- **Observabilidade** = entender o estado interno a partir das saídas. Os **3 pilares** são **métricas, logs e traces** (padrão aberto **OpenTelemetry**).
- **Sinais de ouro** (SRE): **latência, tráfego, erros e saturação**. Métodos RED (*Rate, Errors, Duration*) e USE (*Utilization, Saturation, Errors*).
- **SLI** (o que se mede) → **SLO** (a meta interna) → **SLA** (o contrato com penalidade).
- **Disponibilidade**: 99,9% ≈ **8 h 46 min** de parada por ano; 99,99% ≈ **52,6 min** por ano.

### Computação em nuvem e Google Cloud Platform (GCP)
- **NIST SP 800-145**: 5 características (**autosserviço sob demanda**, **amplo acesso à rede**, **pool de recursos**, **elasticidade rápida**, **serviço medido**), 3 modelos de serviço (**IaaS, PaaS, SaaS**) e 4 de implantação (**privada, comunitária, pública e híbrida**).
- **Responsabilidade compartilhada**: quanto mais gerenciado o serviço (IaaS → PaaS → SaaS), mais responsabilidade é do provedor. **Dados, identidades e acessos** são sempre do cliente.
- **Escalabilidade × elasticidade**: escalabilidade é a capacidade de crescer; **elasticidade** é crescer **e encolher automaticamente** conforme a demanda.

| Serviço GCP | Categoria |
|---|---|
| **Compute Engine** | IaaS (VMs); VMs **Spot/preemptíveis** são baratas e podem ser interrompidas |
| **GKE** (Google Kubernetes Engine) | Kubernetes gerenciado (modos Standard e Autopilot) |
| **Cloud Run** | **Contêineres *serverless*** (escala a zero); inclui as antigas Cloud Functions (FaaS) |
| **App Engine** | PaaS |
| **Cloud Storage** | **Armazenamento de objetos** em *buckets*; classes **Standard**, **Nearline** (mínimo de 30 dias), **Coldline** (90 dias) e **Archive** (365 dias) |
| Persistent Disk / Filestore | Bloco / arquivo (NFS) |
| **Cloud SQL** | **Banco relacional gerenciado** (PostgreSQL, MySQL, SQL Server); também AlloyDB e Spanner (distribuído globalmente) |
| Firestore / Bigtable / **BigQuery** | NoSQL de documentos / NoSQL de colunas largas / ***data warehouse* serverless** |
| **Pub/Sub** | Mensageria assíncrona *publish/subscribe* |
| **VPC** | Rede virtual **global**, com sub-redes **regionais**; regras de firewall |
| **Cloud Load Balancing**, Cloud CDN, Cloud Armor (WAF e anti-DDoS) | Rede e segurança |
| **Cloud IAM** | **Quem** (principal: usuário, grupo ou *service account*) tem **qual papel** (básicos, predefinidos e **personalizados**) em **qual recurso**. Princípio do **menor privilégio**: evite os papéis básicos (Owner, Editor) |
| Hierarquia de recursos | **Organização → Pastas → Projetos → Recursos**; as políticas são **herdadas** de cima para baixo |
| Cloud Monitoring / Logging | Observabilidade (antigo Stackdriver) |
| **Vertex AI** | Plataforma de ML e IA generativa (modelos Gemini) |
| **Custos** | Orçamentos (*budgets*) e alertas, **descontos por uso contínuo** (automáticos) e **por compromisso** (1 ou 3 anos), VMs Spot, *rightsizing* e escala a zero (**FinOps**) |

## 10. Banco de dados — complementos (edital, bloco 10)

### 10.1 PostgreSQL (porta padrão 5432)
| Tema | Ponto de prova |
|---|---|
| **MVCC** | Leituras não bloqueiam escritas: cada transação vê um *snapshot* |
| **VACUUM** | Remove as tuplas mortas deixadas pelo MVCC; **autovacuum**; **ANALYZE** atualiza as estatísticas do otimizador; **VACUUM FULL** reescreve a tabela e **a bloqueia** |
| **EXPLAIN / EXPLAIN ANALYZE** | Mostra o plano de execução / executa e mostra os tempos reais (*Seq Scan* × *Index Scan*) |
| **Índices** | **B-tree** (padrão: =, <, >, ORDER BY), Hash, **GIN** (*jsonb*, *arrays*, busca textual), GiST (geoespacial), **BRIN** (tabelas enormes com ordem natural, como datas) |
| **Isolamento** | **Read Committed (padrão)**, Repeatable Read e Serializable (o Read Uncommitted se comporta como Read Committed) |
| **Backup lógico** | **`pg_dump`** (**um** banco; formatos texto, **custom `-Fc`**, diretório e tar) → `pg_restore`; **`pg_dumpall`** (todos os bancos **mais roles e tablespaces**) |
| **Backup físico** | **`pg_basebackup`** + arquivamento do **WAL** → **PITR** (recuperação para um **ponto no tempo**) |
| **Replicação** | ***Streaming* (física)**, com réplica ***hot standby* só de leitura**, síncrona ou assíncrona × **lógica** (*publication/subscription*, por tabela, permite versões diferentes) |
| Alta disponibilidade | **Patroni** (*failover* automático, com etcd), repmgr, Pgpool-II; ***pooling* de conexões** com **PgBouncer** |
| **Segurança** | **`pg_hba.conf`** (quem conecta, de onde e com qual método: **scram-sha-256**, md5, peer, trust) e `postgresql.conf`; ***roles*** com `GRANT` e `REVOKE`; ***Row-Level Security*** (`ALTER TABLE t ENABLE ROW LEVEL SECURITY; CREATE POLICY …`); SSL |
| Monitoramento | `pg_stat_activity`, `pg_stat_statements`, `pg_locks` |
| *Tuning* | `shared_buffers` (~25% da RAM), `work_mem`, `effective_cache_size`, `maintenance_work_mem`; índices adequados; evitar `SELECT *` e consultas N+1 |

```sql
-- PL/pgSQL: função de trigger para auditoria
CREATE OR REPLACE FUNCTION fn_audita() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO auditoria(tabela, operacao, usuario, quando)
  VALUES (TG_TABLE_NAME, TG_OP, current_user, now());
  RETURN NEW;            -- em um BEFORE, retornar NULL cancela a operação na linha
END; $$;

CREATE TRIGGER tg_audita AFTER INSERT OR UPDATE ON exame
FOR EACH ROW EXECUTE FUNCTION fn_audita();
```

- **Function × procedure**: a função **retorna valor** e é usada em `SELECT`; a ***procedure*** (desde o PostgreSQL 11) é chamada com **`CALL`** e **pode fazer `COMMIT` e `ROLLBACK`** dentro dela.
- **Categorias de SQL**: **DDL** (`CREATE`, `ALTER`, `DROP`, `TRUNCATE`), **DML** (`INSERT`, `UPDATE`, `DELETE`, `MERGE`; o `SELECT` às vezes é classificado à parte como DQL), **DCL** (`GRANT`, `REVOKE`) e **TCL** (`COMMIT`, `ROLLBACK`, `SAVEPOINT`).

### 10.2 MongoDB
| Tema | Ponto de prova |
|---|---|
| Modelo | **Documentos BSON** em **coleções**; esquema **flexível**; `_id` (ObjectId) obrigatório |
| Modelagem | **Embutir** (dados lidos juntos; relação 1:poucos) × **referenciar** (relação 1:muitos grande, dados compartilhados); documento de no máximo **16 MB** |
| **Índices** | Simples, **compostos**, *multikey* (*arrays*), texto, geoespacial, **TTL** (expira documentos), únicos |
| Consultas | `find({idade: {$gt: 18}})`; **agregação** com `$match`, `$group`, `$project`, `$sort`, `$lookup` (equivalente a um JOIN) |
| **Replica set** | Um **primário** e vários **secundários**, com **failover automático por eleição**; árbitro opcional; *read preference* e *write concern* |
| **Sharding** | Distribuição horizontal pela ***shard key***; roteador **`mongos`**; *config servers* |
| Backup | `mongodump` e `mongorestore`, *snapshots*, backup contínuo (Atlas e Ops Manager) |
| Segurança | **Habilitar a autenticação** (SCRAM), **RBAC**, `bindIp` restrito (não expor à internet), TLS e criptografia em repouso |

## 11. Identidade e segurança — complementos (edital, bloco 11)
| Tema | Ponto de prova |
|---|---|
| **SIEM** | **Coleta, correlação e alerta** de logs de várias fontes (Splunk, **Wazuh**, QRadar, Elastic Security) |
| **PAM** | Gestão de **acessos privilegiados**: cofre de senhas, **gravação de sessão**, acesso *just-in-time*, rotação de credenciais |
| **ZTNA** | ***Zero Trust*** ("nunca confie, sempre verifique", NIST SP 800-207): acesso **por aplicação**, com verificação contínua de identidade e dispositivo. Substitui a VPN que dá acesso à rede inteira |
| **NGAV / EDR / XDR** | Antivírus de nova geração (comportamento e ML, não só assinaturas) / detecção e resposta no *endpoint* / detecção e resposta estendida (*endpoint*, rede, nuvem, e-mail) |
| **MFA** | Dois ou mais fatores de categorias **diferentes**: algo que se **sabe**, que se **tem** e que se **é**. Senha + PIN **não** é MFA |
| **LDAP** | Diretório hierárquico (DN, `cn`, `ou`, `dc`); operação *bind*; portas 389 e **636 (LDAPS)** |
| **SSO** | Um único login para vários sistemas (Keycloak, AD FS, gov.br) |
| **OAuth 2.0** | Framework de **autorização delegada** (não é autenticação). Papéis: dono do recurso, cliente, servidor de autorização e servidor de recursos. Fluxos atuais: **Authorization Code + PKCE**, **Client Credentials** (máquina a máquina) e *Device Code*. **Implicit** e **Password** estão **desaconselhados** (RFC 9700 e OAuth 2.1) |
| **OpenID Connect** | Camada de **identidade (autenticação)** sobre o OAuth 2.0: **ID Token em JWT**, escopo `openid`, endpoint `/userinfo` |
| **JWT** | `header.payload.signature` em **Base64URL**. É **assinado (JWS), não criptografado** por padrão: **não ponha segredos no payload**. *Claims* `iss`, `sub`, `aud`, `exp` e `iat`. **HS256** (chave simétrica) × **RS256/ES256** (assimétrica). Ataques: `alg: none` e confusão de algoritmo; **valide a assinatura e o `exp`** |
| **SAML 2.0** | SSO corporativo baseado em **XML**: o **IdP** emite **asserções** assinadas e o **SP** as consome; fluxo pelo navegador |
| **ICP-Brasil** | AC-Raiz (**ITI**) → ACs → **ARs** (identificam o titular). Certificado **A1** (em software, validade de 1 ano) × **A3** (em **token ou cartão**); padrão X.509; revogação por **LCR/CRL** ou **OCSP** |
| **Wireshark** | Filtro de **captura** (sintaxe BPF: `host 10.0.0.5 and port 443`) × filtro de **exibição** (`ip.addr == 10.0.0.5 && tcp.port == 443`, `http.request.method == "POST"`, `dns`); *Follow TCP Stream*; modo promíscuo |
| **Análise de vulnerabilidades × pentest** | Varredura automatizada que lista falhas (Nessus, OpenVAS; **CVE**, **CVSS** de 0 a 10) × **exploração** controlada e autorizada para provar o impacto. Pentest **caixa preta, cinza e branca**; fases de planejamento, reconhecimento, varredura, exploração, pós-exploração e relatório |
| **Honeypot** | Isca para atrair e estudar atacantes, de **baixa** ou **alta interação**; honeynet = rede de honeypots |
| **Resposta a incidentes** | **NIST SP 800-61 r2**: preparação → detecção e análise → contenção, erradicação e recuperação → pós-incidente (lições aprendidas). A **r3 (2025)** alinha o processo às funções do **CSF 2.0**: Governar, Identificar, Proteger, Detectar, Responder e Recuperar |

## 12. IA generativa e agentes — complementos (edital, bloco 12)
| Tema | Ponto de prova |
|---|---|
| **Parâmetros de inferência** | **Temperatura** (aleatoriedade: baixa = mais determinística), ***top-p*** (amostragem por núcleo), *top-k*, **máximo de tokens**, sequências de parada, penalidades de frequência e presença |
| **Janela de contexto** | Máximo de **tokens** (entrada + saída) que o modelo processa de uma vez |
| **Embeddings / bancos vetoriais** | Vetores que representam o **significado**; similaridade de **cosseno**; índices **ANN** (**HNSW**, IVF); pgvector, Chroma, Milvus, Qdrant, Weaviate, Pinecone |
| **Pipeline RAG** | Ingestão → limpeza → ***chunking*** (tamanho fixo com sobreposição, semântico) → embeddings → **indexação** com **metadados** → **recuperação** (semântica ou **híbrida** BM25 + vetorial, com **filtros**) → ***reranking*** (*cross-encoder*) → geração **ancorada (*grounding*)** com citações → **avaliação** (fidelidade, relevância da resposta, precisão e revocação do contexto, por exemplo com **RAGAS**) |
| ***Function calling / tool use*** | O modelo **não executa** nada: ele devolve uma **chamada estruturada (JSON)** para uma ferramenta descrita por **JSON Schema**; a **aplicação executa** e devolve o resultado ao modelo |
| **Agente** | LLM + **ferramentas** + **memória** + ciclo de **planejamento e execução** (padrão ReAct: raciocinar, agir, observar) |
| **MCP** (*Model Context Protocol*) | Protocolo **aberto** criado pela **Anthropic** (nov/2024) para conectar aplicações de IA a **ferramentas e dados**. Arquitetura **host → cliente → servidor**, mensagens **JSON-RPC 2.0**; primitivas do servidor: **tools**, **resources** e **prompts**; transportes **stdio** (local) e **Streamable HTTP** (remoto) |
| **A2A** (*Agent2Agent*) | Protocolo aberto lançado pelo **Google** (abr/2025, hoje na Linux Foundation) para **agentes conversarem com agentes**. Cada agente publica um ***Agent Card*** (JSON com suas capacidades) e trabalha com **tarefas**. **MCP = agente ↔ ferramentas; A2A = agente ↔ agente** (são complementares) |
| **Multiagentes** | Orquestrador e especialistas, ou agentes em cadeia; cuidado com custo, laços e propagação de erros |
| ***Human-in-the-loop*** | Aprovação humana antes de **ações irreversíveis ou sensíveis** (pagamento, exclusão de dados, envio externo) |
| **N8N** | Plataforma de **automação de fluxos (*workflows*)** *low-code*, baseada em **nós**, **auto-hospedável** (licença *fair-code*); gatilhos (*webhook*, agendamento) e nós de **AI Agent** |
| **Fine-tuning** | Ajusta os **pesos** com dados próprios. ***Instruction tuning*** = fine-tuning com pares de instrução e resposta; ***transfer learning*** = reaproveitar um modelo pré-treinado |
| **PEFT / LoRA** | **PEFT** = ajuste **eficiente em parâmetros**. **LoRA** **congela os pesos originais** e treina **matrizes pequenas de baixo posto** (adaptadores); **QLoRA** = LoRA sobre modelo **quantizado em 4 bits** |
| **Quantização** | Reduz a precisão dos pesos (FP16 → INT8/INT4) para **gastar menos memória (VRAM)** e acelerar, com pequena perda de qualidade (formatos GGUF, AWQ, GPTQ) |
| **Inferência local** | Modelos **open-weight** (Llama, Mistral, Qwen, Gemma) com **Ollama**, llama.cpp e **vLLM**; a **GPU** e a VRAM definem o tamanho de modelo viável; vantagem: **dados não saem da instituição** |
| **OWASP Top 10 para aplicações com LLM (2025)** | LLM01 **Prompt Injection** · LLM02 Divulgação de informação sensível · LLM03 Cadeia de suprimentos · LLM04 Envenenamento de dados e de modelo · LLM05 Tratamento inadequado da saída · LLM06 **Agência excessiva** · LLM07 Vazamento do *system prompt* · LLM08 Fraquezas em vetores e embeddings · LLM09 Desinformação · LLM10 Consumo ilimitado |
| ***Prompt injection*** | **Direta** (o usuário manipula o prompt) × **indireta** (instruções maliciosas **escondidas em conteúdo recuperado**, como páginas web, e-mails, documentos do RAG ou saídas de ferramentas) |
| **Defesas** | **Guardrails** (validar e sanitizar entradas e saídas), **menor privilégio** para as ferramentas, **isolamento (*sandbox*)**, aprovação humana, separar dados de instruções, monitorar, *red teaming* |
| **Ferramentas citadas no edital** | **ChatGPT** (OpenAI), **Claude** (Anthropic), **Gemini** (Google), **OpenCode** (agente de programação de código aberto para o terminal) e **Harness** (plataforma de entrega de software, CI/CD, com recursos de IA) |

## 13. Gestão e governança — complementos (edital, bloco 13)

### 13.1 BPMN 2.0
| Elemento | Símbolo e uso |
|---|---|
| **Eventos** | Círculos: **início** (borda fina), **intermediário** (borda dupla) e **fim** (borda grossa); podem ser de mensagem, tempo, erro ou sinal |
| **Atividades** | Retângulos arredondados: **tarefa** (de usuário, de serviço, manual, de script) e **subprocesso** (com sinal "+") |
| **Gateways** | Losangos: **exclusivo (XOR, "X")** = um caminho só; **paralelo (AND, "+")** = todos os caminhos; **inclusivo (OR, "O")** = um ou mais; **baseado em eventos** |
| **Fluxo de sequência** | Linha **contínua**: ordem das atividades **dentro** de um *pool* |
| **Fluxo de mensagem** | Linha **tracejada**: comunicação **entre *pools*** (participantes diferentes) |
| ***Pool* e *lane*** | *Pool* = participante (organização); ***lane*** = papel ou setor **dentro** do *pool* |
| Artefatos | Objeto de dados, grupo, anotação de texto (ligados por **associação**, linha pontilhada) |

### 13.2 ITIL 4 e COBIT 2019 (resumo; detalhes no Módulo 5)
- **ITIL 4**: **Sistema de Valor de Serviço** = princípios orientadores, governança, **cadeia de valor de serviço**, **34 práticas** e melhoria contínua. Mais as **4 dimensões** (organizações e pessoas; informação e tecnologia; parceiros e fornecedores; fluxos de valor e processos).
- **7 princípios orientadores**: foco no valor; começar de onde você está; progredir iterativamente com feedback; colaborar e promover visibilidade; pensar e trabalhar de forma holística; manter simples e prático; otimizar e automatizar.
- **Incidente** (interrupção: restaurar rápido) × **problema** (causa raiz de um ou mais incidentes; **erro conhecido** + **solução de contorno**) × **mudança** (padrão = pré-aprovada; normal = avaliada; emergencial) × **requisição de serviço**. **ICs e CMDB** fazem parte do **gerenciamento de configuração**.
- **COBIT 2019**: **governança** (domínio **EDM**: avaliar, dirigir e monitorar, responsabilidade do conselho e da alta direção) × **gestão** (domínios **APO, BAI, DSS e MEA**); **40 objetivos**; níveis de capacidade de 0 a 5; fatores de desenho.

### 13.3 PDTIC — Guia de PDTIC do SISP (versão 2.x)
| Fase | Processos (o que mais cai) |
|---|---|
| **Preparação** | Definir a abrangência e o período; definir a **equipe de elaboração**; **identificar e reunir documentos de referência**; **identificar princípios e diretrizes**; elaborar o **plano de trabalho**; aprovar o plano de trabalho |
| **Diagnóstico** | Analisar os resultados do PDTIC anterior; analisar o referencial estratégico da TIC; analisar a organização da TIC; **realizar a análise SWOT** da TIC; **estimar a capacidade de execução** da TIC; planejar o levantamento de necessidades; identificar necessidades de informação, serviços, infraestrutura, contratação e pessoal; **consolidar o inventário de necessidades**; alinhar as necessidades à estratégia da organização; **aprovar o inventário de necessidades** |
| **Planejamento** | Atualizar os critérios de priorização; **priorizar as necessidades**; definir **metas e ações**; planejar as ações de pessoal; planejar o **orçamento**; planejar o **gerenciamento de riscos**; identificar os fatores críticos de sucesso; consolidar a minuta; **aprovar e publicar o PDTIC** |

> ⚠️ "Identificar princípios e diretrizes" é da **Preparação**, **não** do Diagnóstico. A UNIFAP (2026) cobrou exatamente essa distinção.

### 13.4 IN SGD/ME nº 94/2022 — pontos de prova (detalhes no Módulo 16)
- **Fases**: **planejamento da contratação** → **seleção do fornecedor** → **gestão do contrato**.
- **Planejamento**: **DFD** (Documento de Formalização da Demanda, da área requisitante) → **ETP** (Estudo Técnico Preliminar: necessidade, alternativas e levantamento de mercado, escolha justificada da solução, estimativa de custos) → **Análise de riscos** (mapa de riscos) → **TR** (Termo de Referência).
- **Equipe de planejamento**: integrantes **requisitante, técnico e administrativo**.
- **Gestão do contrato**: **gestor do contrato**, **fiscais técnico, requisitante e administrativo**, e o **preposto** (do lado do fornecedor); recebimento **provisório** e **definitivo**; pagamento por **resultado e nível de serviço** (evitar o pagamento por hora trabalhada).
- **Lei 14.133/2021**: aplicam-se as regras gerais (Módulo 3 e Módulo 16), como o ETP obrigatório e o **Sistema de Registro de Preços**. Nuvem, software e IA seguem a IN 94 e os modelos da SGD.

## ⚠️ Pegadinhas deste módulo
1. **401 = não autenticado**; **403 = autenticado, mas sem permissão**.
2. **POST não é idempotente**; PUT e DELETE são.
3. **CORS não protege a API** contra clientes que não são navegadores (como curl); quem protege é a **autenticação e a autorização no servidor**.
4. **Secret do Kubernetes é base64**, não criptografia.
5. **Entrega contínua** = deploy **manual** em produção; **implantação contínua** = deploy **automático**.
6. **`EXPOSE` não publica a porta**; quem publica é o `-p`.
7. **`setenforce 0` é temporário**; para persistir, edite `/etc/selinux/config`.
8. **Snapshot não é backup**; **HA (VMware) tem breve parada**; **FT não tem parada**.
9. **GPO: LSDOU**, e a última aplicada **prevalece** (salvo *Enforced*).
10. **JWT é assinado, não criptografado**; **OAuth autoriza**, **OIDC autentica**.
11. **MCP conecta agente a ferramentas**; **A2A conecta agente a agente**.
12. **LoRA congela o modelo base** e treina adaptadores pequenos.
13. Na APF, **SE tem cálculo ou dado derivado**; **CE não tem**.
14. No BPMN, **fluxo de mensagem (tracejado) só entre *pools***.
