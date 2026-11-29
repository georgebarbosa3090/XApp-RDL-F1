# Relatório Técnico — Incidente de segurança com dados pessoais sensíveis em aplicação móvel de Secretaria de Estado

| Campo | Informação |
|---|---|
| **Tipo de documento** | Relatório técnico de incidente de segurança da informação e de proteção de dados pessoais |
| **Órgão (controlador)** | Secretaria de Estado, órgão da Administração Pública direta estadual |
| **Sistema afetado** | Aplicação móvel e a API (endpoint) que a atende |
| **Dados expostos** | Nome, CPF e **resultados de exames médicos** |
| **Titulares afetados** | Aproximadamente **12.000** |
| **Vulnerabilidade** | Troca do identificador na URL dá acesso ao registro de outra pessoa (**IDOR/BOLA**, controle de acesso quebrado) |
| **Tempo até o bloqueio** | Cerca de **2 horas** depois do conhecimento do incidente |
| **Comunicação à ANPD e aos titulares** | **Não feita**: o órgão entendeu que a LGPD não se aplicaria a ele |
| **Base normativa** | CF/88; Lei 13.709/2018 (LGPD); Lei 12.965/2014 (Marco Civil da Internet) e Decreto 8.771/2016; Lei 12.527/2011 (LAI); Resolução CD/ANPD nº 15/2024 |

## 1. Sumário executivo

Uma falha de **controle de acesso em nível de objeto** na API da aplicação móvel permitia que qualquer pessoa, **trocando o número identificador na URL**, consultasse dados de outro cidadão: **nome, CPF e resultado de exames médicos**. Cerca de **12.000 titulares** ficaram expostos. O endpoint só foi bloqueado **duas horas** depois de o órgão tomar conhecimento do problema. O incidente **não foi comunicado** à Autoridade Nacional de Proteção de Dados (ANPD) nem aos titulares, porque a Secretaria entendeu que a LGPD **não se aplicaria a um órgão público**. A equipe justificou a falha pelo **prazo curto de entrega**, que não teria permitido implementar e testar a verificação de credenciais de acesso.

**Conclusões principais**:

1. **A LGPD se aplica integralmente à Secretaria.** O art. 1º inclui expressamente as pessoas jurídicas de **direito público**, e o Capítulo IV (arts. 23 a 32) trata especificamente do tratamento de dados pelo Poder Público. O entendimento que levou à não comunicação está **errado** e agrava a situação do órgão.
2. **Os dados são sensíveis** (dados de saúde, art. 5º, II), e o volume é grande. Pelos critérios da Resolução CD/ANPD nº 15/2024, o incidente é de **risco ou dano relevante**. Por isso a comunicação à ANPD e aos titulares é **obrigatória** (art. 48) e deveria ter sido feita em até **3 dias úteis**.
3. A causa raiz é uma **falha de projeto** (falta de autorização por objeto no servidor), e não um ataque sofisticado. O **prazo curto não exclui a responsabilidade**: a LGPD exige segurança **desde a concepção** do sistema (art. 46, § 2º).
4. Com identificadores sequenciais e sem limite de requisições, **duas horas bastam para extrair a base inteira** por script. O incidente deve ser tratado como **exfiltração total presumida**.
5. Recomenda-se **comunicar imediatamente** a ANPD e os titulares (justificando o atraso), preservar as evidências, corrigir a autorização no servidor e adotar um ciclo de desenvolvimento seguro com critérios de segurança obrigatórios para liberar versões.

## 2. Descrição do incidente

### 2.1 Fatos
- A aplicação móvel consome uma API que devolve o registro do cidadão a partir de um **identificador na URL**, por exemplo `GET /api/v1/exames/10457`.
- A API **não verifica se o registro pedido pertence ao usuário autenticado**. Em alguns casos, não verifica nem se há usuário autenticado. Basta trocar `10457` por `10458` para obter os dados de outra pessoa.
- Os identificadores são **sequenciais e previsíveis**, o que permite percorrer a base inteira com um laço simples.
- Ficaram expostos **cerca de 12.000 registros**, com nome, CPF e resultados de exames médicos.
- O endpoint foi bloqueado **duas horas** depois de o órgão tomar conhecimento do incidente.
- **Não houve comunicação** à ANPD nem aos titulares.

### 2.2 Linha do tempo (modelo para preencher)

| Marco | Data e hora | Observação |
|---|---|---|
| Publicação da versão vulnerável | | Desde quando os dados estavam expostos? (define a janela total de exposição) |
| **T0**: conhecimento do incidente | | Quem detectou e como (usuário, imprensa, monitoramento, pesquisador) |
| Primeira contenção | **T0 + 2 h** | Bloqueio do endpoint |
| Preservação de logs e evidências | | Logs da API, do gateway, do WAF e do balanceador |
| Prazo para comunicar a ANPD e os titulares | **T0 + 3 dias úteis** | Res. CD/ANPD nº 15/2024 |
| Correção definitiva publicada | | Com teste de regressão de autorização |

> ⚠️ **A janela real de exposição não é de 2 horas.** Ela vai da **publicação da versão vulnerável** até o bloqueio. As duas horas são apenas o tempo de reação depois que o órgão soube do problema.

## 3. Análise técnica

### 3.1 Causa raiz: IDOR / BOLA (controle de acesso quebrado)

A vulnerabilidade é uma **IDOR** (*Insecure Direct Object Reference*), chamada em APIs de **BOLA** (*Broken Object Level Authorization*). Ela é o **1º item do OWASP API Security Top 10 (API1:2023)** e pertence à categoria **A01 – Broken Access Control** do OWASP Top 10, a mais frequente em aplicações web.

| Falha | Descrição | Consequência |
|---|---|---|
| **1. Falta de autorização por objeto** (principal) | O servidor devolve o registro pedido sem verificar se ele pertence a quem pede | Qualquer um lê o dado de qualquer um |
| **2. Autenticação ausente ou fraca no endpoint** | Endpoint acessível sem token, ou com token sem validação no servidor | Acesso anônimo |
| **3. Confiança no aplicativo** | Supôs-se que "só o app chama a API" e que o app só pede o próprio ID | O app pode ser contornado com qualquer cliente HTTP (curl, navegador, proxy) |
| **4. Identificadores previsíveis** | IDs sequenciais | Facilita a enumeração em massa |
| **5. Falta de limite de requisições** | Sem *rate limiting* nem detecção de anomalia | Permite baixar milhares de registros em minutos |
| **6. Monitoramento insuficiente** | Sem alerta para muitos IDs diferentes vindos do mesmo cliente | Detecção tardia |
| **7. Excesso de dados na resposta** | A API devolve CPF completo e resultado do exame onde talvez bastasse um resumo | Aumenta o dano (contraria o princípio da **necessidade**, art. 6º, III) |

**Exemplo ilustrativo** (pseudocódigo):

```python
# VULNERÁVEL — devolve qualquer exame pelo ID
@app.get("/api/v1/exames/{exame_id}")
def obter_exame(exame_id: int):
    return db.exames.get(exame_id)

# CORRIGIDO — autentica e verifica a propriedade do objeto NO SERVIDOR
@app.get("/api/v1/exames/{exame_id}")
def obter_exame(exame_id: UUID, usuario = Depends(usuario_autenticado)):
    exame = db.exames.get(exame_id)
    if exame is None or exame.titular_id != usuario.id:
        raise HTTPException(status_code=404)   # não revela se o registro existe
    registrar_acesso(usuario.id, exame_id)     # trilha de auditoria
    return ExameResumoDTO.from_orm(exame)      # devolve só o necessário
```

> Trocar IDs sequenciais por **UUID** é **defesa em profundidade**, **não** é a correção. Sem a verificação de propriedade no servidor, um UUID vazado continua dando acesso ao registro.

### 3.2 Tempo de contenção (2 horas)

- Com IDs sequenciais e sem limite de requisições, um script percorre **12.000 registros em poucos minutos**. Duas horas são tempo de sobra para extrair a base inteira.
- Por isso, sem logs que provem o contrário, o incidente deve ser tratado como **exfiltração total presumida**.
- A demora indica que **não havia um plano de resposta a incidentes** com procedimento de contenção imediata (*kill switch*, *feature flag*, regra de WAF ou bloqueio no API gateway) nem responsáveis de plantão definidos. O NIST SP 800-61 Rev. 3 e a ISO/IEC 27035 tratam a contenção como etapa a executar **o mais rápido possível** depois da detecção.

### 3.3 Investigação forense a fazer

1. **Preservar** imediatamente os logs da API, do gateway e do WAF, com cópia íntegra e *hash*.
2. Levantar **quantos IDs distintos** foram consultados, **por quais IPs e clientes**, e se houve padrão de enumeração (IDs consecutivos em pouco tempo).
3. Separar os **titulares efetivamente acessados** dos apenas expostos. Isso define o público da comunicação; na dúvida, comunique todos.
4. Verificar se outros endpoints têm a mesma falha (é comum que a falha se repita em vários pontos do mesmo projeto).
5. Procurar sinais de **divulgação** dos dados (fóruns, grupos de mensagens, imprensa).

## 4. Enquadramento jurídico

### 4.1 A LGPD se aplica a órgão público (a justificativa da não comunicação não procede)

| Dispositivo | O que diz |
|---|---|
| **LGPD, art. 1º** | A lei regula o tratamento de dados pessoais por **pessoa natural ou por pessoa jurídica de direito público ou privado** |
| **LGPD, art. 3º** | Aplica-se a qualquer operação de tratamento realizada no território nacional, **independentemente do meio** |
| **LGPD, art. 4º** | As exceções (segurança pública, defesa nacional, segurança do Estado, investigação penal, fins jornalísticos, artísticos e acadêmicos) **não incluem** serviços de saúde ou administrativos |
| **LGPD, arts. 23 a 32** | **Capítulo IV — Do tratamento de dados pessoais pelo Poder Público**. O art. 23 alcança as pessoas jurídicas do parágrafo único do art. 1º da LAI, ou seja, órgãos da administração direta **dos Estados** |
| **LGPD, art. 23, III** | O órgão público deve **indicar um encarregado** pelo tratamento de dados |
| **LGPD, arts. 29, 31 e 32** | A ANPD pode **requisitar informações** a órgãos públicos, enviar **informe com medidas para cessar a violação** e solicitar o **Relatório de Impacto** (RIPD) |
| **LGPD, art. 52, § 3º** | As sanções de **advertência, publicização da infração, bloqueio, eliminação dos dados, suspensão do banco de dados e da atividade de tratamento e proibição do tratamento** **aplicam-se a órgãos públicos**. Só as multas ficam de fora |
| **CF, art. 5º, LXXIX** (EC 115/2022) | A proteção dos dados pessoais é **direito fundamental** e vincula todo o Estado |

**Conclusão**: a Secretaria é **controladora** dos dados (art. 5º, VI) e está **plenamente sujeita** à LGPD, inclusive ao dever de comunicar incidentes. A interpretação de que a lei "não se aplica a órgão público" não tem amparo legal e **caracteriza descumprimento do art. 48**.

### 4.2 Natureza dos dados: sensíveis

- **Nome e CPF**: dados pessoais (art. 5º, I).
- **Resultados de exames médicos**: **dados pessoais sensíveis**, por se referirem à **saúde** (art. 5º, II), com proteção reforçada (art. 11).
- O tratamento pela Secretaria pode ter base legal (art. 11, II, *b*, execução de políticas públicas; e *f*, tutela da saúde). **Ter base legal para tratar não dispensa o dever de proteger.**
- Os dados também são **informações pessoais protegidas pela LAI** (art. 31). O art. 32, IV, considera **conduta ilícita** do agente público "divulgar ou **permitir** a divulgação" ou "acessar ou **permitir acesso indevido**" à informação pessoal.

### 4.3 Deveres da LGPD descumpridos

| Dever | Dispositivo | Como foi descumprido |
|---|---|---|
| Princípios da **segurança** e da **prevenção** | Art. 6º, VII e VIII | Não havia controle de acesso por objeto |
| Princípio da **necessidade** | Art. 6º, III | A API devolvia mais dados que o necessário |
| **Responsabilização e prestação de contas** | Art. 6º, X | Não há registro de que as medidas de segurança foram testadas |
| **Medidas de segurança técnicas e administrativas** | Art. 46, *caput* | Acesso não autorizado em massa |
| **Segurança desde a concepção** (*privacy by design*) | Art. 46, § 2º | A verificação de credenciais ficou de fora do projeto por causa do prazo |
| Dever de **todos os que intervêm** no tratamento | Art. 47 | Equipe de desenvolvimento, gestores e fornecedores |
| Sistemas que atendam a **padrões de segurança** | Art. 49 | Falha conhecida e documentada (OWASP) |
| **Relatório de Impacto** (RIPD), especialmente para dados sensíveis | Art. 38 | Não consta que tenha sido feito antes de publicar o aplicativo |
| **Comunicação do incidente** à ANPD e aos titulares | **Art. 48** e Res. CD/ANPD nº 15/2024 | **Não foi feita** |

### 4.4 Comunicação do incidente (art. 48 e Resolução CD/ANPD nº 15/2024)

- **Quando é obrigatória**: quando o incidente pode causar **risco ou dano relevante** aos titulares. A Resolução nº 15/2024 considera relevante o incidente que pode afetar significativamente os interesses e direitos dos titulares **e** envolve, entre outros, **dados sensíveis** ou dados **em larga escala**. **Este caso preenche os dois critérios.**
- **Prazo**: **3 dias úteis** a partir do conhecimento de que o incidente afetou dados pessoais, **para a ANPD e para os titulares**.
- **Conteúdo mínimo** (art. 48, § 1º):
  1. natureza dos dados afetados;
  2. informações sobre os titulares;
  3. medidas técnicas e de segurança utilizadas;
  4. riscos do incidente;
  5. **motivos da demora**, se a comunicação não for imediata. **Este item se aplica aqui.**
  6. medidas adotadas para reverter ou mitigar os efeitos.
- **Registro do incidente**: o controlador deve manter o registro **por pelo menos 5 anos**, mesmo que o incidente não seja comunicado.
- A ANPD pode determinar **ampla divulgação** do fato e medidas para reverter os efeitos (art. 48, § 2º).

### 4.5 Marco Civil da Internet (Lei 12.965/2014) e Decreto 8.771/2016

O aplicativo e a API são uma **aplicação de internet**, e o uso da internet no Brasil segue estes princípios e garantias:

| Dispositivo | O que estabelece | Relação com o caso |
|---|---|---|
| **Art. 3º, II e III** | Princípios de **proteção da privacidade** e **dos dados pessoais** | Violados pela exposição |
| **Art. 7º, I** | **Inviolabilidade da intimidade e da vida privada**, com **indenização por dano material ou moral** | Base para pedidos de reparação dos titulares |
| **Art. 7º, VII** | Não fornecimento de dados pessoais a terceiros sem consentimento ou hipótese legal | Os dados chegaram a terceiros não autorizados |
| **Art. 7º, VIII** | Informações claras sobre coleta, uso, armazenamento, tratamento e **proteção** dos dados | O titular deve ser informado do incidente e das medidas |
| **Art. 10, *caput* e § 4º** | A guarda de registros e dados pessoais deve preservar a intimidade, a vida privada, a honra e a imagem; as medidas de segurança e sigilo devem ser informadas de forma clara | Dever de segurança e transparência |
| **Art. 11** | O tratamento de dados no Brasil deve respeitar a legislação brasileira e os direitos à privacidade e à proteção de dados | Reforça a aplicação da LGPD |
| **Art. 22** | A parte interessada pode pedir ao juiz o fornecimento de **registros de acesso** para identificar o autor de um ilícito | Os logs preservados podem identificar quem extraiu os dados |
| **Decreto 8.771/2016, art. 13** | Padrões de segurança: **controle estrito de acesso aos dados**, **mecanismos de autenticação**, **inventário detalhado dos acessos** e gestão de registros com técnicas como criptografia | Requisitos que faltavam no sistema |

> Os prazos de guarda de registros dos arts. 13 e 15 do Marco Civil valem para provedores de conexão e para provedores de aplicação com fins econômicos. Mesmo sem essa obrigação formal, **manter logs de acesso é indispensável** para cumprir a LGPD (prestação de contas e conteúdo da comunicação do art. 48) e para a investigação.

### 4.6 Consequências possíveis

| Esfera | Consequência |
|---|---|
| **Administrativa (ANPD)** | Processo de fiscalização; advertência, **publicização da infração**, bloqueio ou eliminação dos dados, suspensão ou proibição do tratamento (art. 52, § 3º); informe com medidas obrigatórias (art. 31) |
| **Civil** | **Responsabilidade objetiva do Estado** (CF, art. 37, § 6º) e dever de reparar (LGPD, arts. 42 e 44). Pode haver ações individuais e **ação civil pública** (Ministério Público, Defensoria), com **danos morais**. O vazamento de dados de saúde costuma ser tratado como dano grave por envolver a intimidade |
| **Funcional** | Apuração da responsabilidade dos agentes no estatuto dos servidores estaduais (processo administrativo disciplinar) e na LAI (art. 32, IV) |
| **Improbidade** | Só se houver **dolo** (Lei 8.429/1992, após a Lei 14.230/2021); a negligência, sozinha, não basta |
| **Penal** | Quem explorou a falha pode responder por crime, conforme o caso (por exemplo, a Lei 12.737/2012) |
| **Reputacional** | Perda de confiança do cidadão no serviço digital do Estado |

## 5. Análise das justificativas apresentadas

| Justificativa | Análise técnica e jurídica | Procede? |
|---|---|:-:|
| **"A LGPD não se aplica à Secretaria, por ser órgão público"** | Errado. A lei inclui expressamente as pessoas de direito público (art. 1º), tem um capítulo próprio para o Poder Público (arts. 23 a 32) e prevê sanções para órgãos públicos (art. 52, § 3º). A não comunicação é um **segundo descumprimento**, separado do vazamento | ❌ |
| **"O sistema mobile expunha os dados pela troca do identificador na URL"** | Isso **descreve** a falha, não a justifica. A autorização tem de ser feita **no servidor**; o aplicativo nunca é uma barreira de segurança. É uma falha conhecida, que lidera as listas OWASP e é evitável com controles básicos | ❌ |
| **"O prazo de entrega era curto"** | O prazo não afasta o dever legal de segurança **desde a concepção** (art. 46, § 2º) nem a responsabilidade do controlador. Diante do risco, o certo era **adiar a publicação**, liberar uma versão sem dados sensíveis ou registrar formalmente o risco e a decisão do gestor. Um sistema de saúde não deveria ir ao ar sem autenticação e autorização | ❌ |
| **"Não foi possível verificar as credenciais de acesso no projeto"** | Mostra que a **gestão do projeto aceitou publicar sem o controle mínimo**. Segurança é requisito **não negociável** e deve constar dos **critérios de aceite** de cada entrega. A falta desse controle é a própria causa do incidente | ❌ |
| **"O endpoint foi bloqueado"** (2 h depois) | A contenção era necessária, mas foi **lenta** para o tipo de falha, e **não substitui** a comunicação, a investigação e a correção definitiva | Parcial |

## 6. Recomendações

### 6.1 Imediatas (próximas 72 horas)

1. **Manter o endpoint bloqueado** até a correção ser validada. Revisar **todos** os endpoints da API em busca da mesma falha.
2. **Preservar as evidências** (logs com *hash*, configurações, versão do código) e fazer a análise forense da seção 3.3.
3. **Comunicar a ANPD** pelo formulário de comunicação de incidente, com todo o conteúdo do art. 48, § 1º, **explicando o motivo do atraso**.
4. **Comunicar os titulares** de forma individual, quando possível, em linguagem simples: o que aconteceu, quais dados foram expostos, os riscos (golpes com CPF, discriminação por condição de saúde), as medidas adotadas, o que o cidadão pode fazer e o canal do encarregado.
5. **Acionar o encarregado** (DPO) e a assessoria jurídica e **registrar formalmente o incidente** (guarda mínima de 5 anos).
6. Disponibilizar um **canal de atendimento** e um aviso no site e no aplicativo.

### 6.2 Correção técnica (curto prazo)

| Controle | Implementação |
|---|---|
| **Autenticação forte** | OAuth 2.0 / OpenID Connect (por exemplo, login gov.br), tokens de curta duração **validados no servidor** em todas as rotas |
| **Autorização por objeto** | Verificar em **toda** requisição se o recurso pertence ao usuário ou se ele tem perfil para acessá-lo (*deny by default*) |
| **Identificadores não previsíveis** | UUID v4 ou identificadores opacos (defesa em profundidade) |
| **Minimização na resposta** | DTOs com só os campos necessários; mascarar o CPF (por exemplo, ***.456.789-**) |
| **Rate limiting e detecção de anomalia** | Limites por usuário e por IP no API gateway; alerta para enumeração |
| **Logs de auditoria** | Quem acessou qual registro e quando, com retenção e proteção contra alteração |
| **Testes de autorização automatizados** | Teste de regressão "usuário A não acessa recurso de B" no pipeline (CI/CD) |
| **Teste de intrusão** | Pentest da API e do app (OWASP MASVS/MASTG e API Top 10) antes de republicar |

### 6.3 Estruturais (médio prazo)

1. **Ciclo de desenvolvimento seguro**: requisitos de segurança e privacidade desde o início, modelagem de ameaças, revisão de código, SAST, DAST e análise de dependências (ISO/IEC 27001:2022, controles 8.25 a 8.29).
2. **Critérios de segurança obrigatórios para publicar** (*Definition of Done*): nenhuma versão com dados pessoais sensíveis vai ao ar sem autenticação, autorização por objeto, logs e testes de autorização aprovados. Prazo não dispensa esses critérios.
3. **RIPD** (art. 38) para todos os sistemas que tratam dados de saúde.
4. **Plano de resposta a incidentes** (NIST SP 800-61 Rev. 3 / ISO/IEC 27035): papéis, plantão, *kill switch* por endpoint, meta de contenção em **minutos** e modelos prontos de comunicação à ANPD e aos titulares.
5. **Governança em privacidade** (art. 50): encarregado nomeado e divulgado (art. 41), inventário de dados, política de segurança e capacitação das equipes de TI e dos gestores na LGPD.
6. **Contratos com fornecedores**: se o app foi desenvolvido por terceiros, incluir cláusulas de segurança, de testes e de responsabilidade do operador (art. 39).

## 7. Conclusão

O incidente resultou de uma **falha elementar de controle de acesso** (IDOR/BOLA) num sistema que trata **dados sensíveis de saúde** de cerca de 12.000 cidadãos, agravada por **contenção lenta** e pela **omissão da comunicação obrigatória**. As justificativas apresentadas — a LGPD não se aplicaria ao órgão público, o prazo era curto e não foi possível verificar credenciais — **não se sustentam**. A LGPD vincula expressamente o Poder Público (arts. 1º, 23 a 32 e 52, § 3º), o Marco Civil protege a privacidade e os dados pessoais dos usuários de aplicações de internet (arts. 3º, 7º e 10), e o dever de segurança desde a concepção (art. 46, § 2º) não cede a cronogramas.

Recomenda-se **comunicar de imediato** a ANPD e os titulares, explicando o atraso; **corrigir a autorização no servidor** e revisar toda a API; **apurar responsabilidades**; e **instituir um desenvolvimento seguro com critérios de segurança obrigatórios para publicar**, para que a segurança deixe de ser opcional diante do prazo.

---

## Anexo A — Modelo resumido de comunicação aos titulares

> **Assunto: Comunicado sobre incidente de segurança envolvendo seus dados**
>
> Prezado(a) cidadão(ã),
>
> Em [data], a [Secretaria] identificou uma falha no aplicativo [nome] que pode ter permitido o acesso indevido a dados de cerca de 12.000 pessoas, entre elas você. Os dados envolvidos são **nome, CPF e resultado de exames médicos**.
>
> O acesso foi bloqueado em [data/hora], a falha está sendo corrigida e o caso foi comunicado à Autoridade Nacional de Proteção de Dados (ANPD).
>
> **Riscos**: tentativas de golpe usando seu nome e CPF. **Recomendações**: desconfie de contatos que peçam pagamentos ou senhas em nome da Secretaria; não clique em links suspeitos; acompanhe seu CPF no Registrato (Banco Central).
>
> Dúvidas e pedidos: encarregado de dados, [e-mail/telefone/formulário].
>
> Pedimos desculpas pelo ocorrido. [Assinatura]

## Anexo B — Versão resumida para prova discursiva (cerca de 30 linhas)

> O caso é um incidente de segurança com dados pessoais **sensíveis**. Nome e CPF são dados pessoais e os resultados de exames são dados de saúde (LGPD, art. 5º, I e II). Eles ficaram expostos por uma falha de controle de acesso do tipo IDOR/BOLA: bastava alterar o identificador na URL da API usada pelo aplicativo para consultar os registros de outros cidadãos, cerca de 12 mil. Essa vulnerabilidade lidera o OWASP API Security Top 10 e decorre da falta de verificação, **no servidor**, de que o recurso pedido pertence ao usuário autenticado.
>
> A justificativa de que a LGPD não se aplica à Secretaria não procede. O art. 1º abrange as pessoas jurídicas de direito público, os arts. 23 a 32 disciplinam o tratamento pelo Poder Público e o art. 52, § 3º, prevê sanções a órgãos públicos, como advertência, publicização da infração e bloqueio ou eliminação dos dados. Por envolver dados sensíveis em larga escala, o incidente é de risco relevante, e o art. 48, regulamentado pela Resolução CD/ANPD nº 15/2024, obrigava a comunicação à ANPD e aos titulares em até três dias úteis, informando inclusive os motivos de eventual demora. A omissão é uma nova infração.
>
> O Marco Civil da Internet também foi violado: ele tem como princípios a proteção da privacidade e dos dados pessoais (art. 3º, II e III), assegura a inviolabilidade da intimidade com direito a indenização (art. 7º, I) e exige que a guarda de dados preserve a intimidade e a vida privada (art. 10). O Decreto 8.771/2016 exige controle estrito de acesso e mecanismos de autenticação.
>
> O prazo curto de entrega não afasta a responsabilidade, pois a LGPD exige segurança desde a concepção do sistema (art. 46, § 2º) e responsabiliza o controlador que não adota as medidas de segurança (arts. 44 e 46). Além disso, o Estado responde objetivamente pelos danos (CF, art. 37, § 6º). O bloqueio do endpoint duas horas depois foi tardio: com IDs sequenciais, a base inteira pode ser extraída em minutos, e a exfiltração deve ser presumida.
>
> Recomenda-se: comunicar imediatamente a ANPD e os titulares; preservar os logs e fazer a análise forense; implementar autenticação forte e autorização por objeto no servidor, identificadores não previsíveis, limite de requisições e trilha de auditoria; elaborar o RIPD; adotar desenvolvimento seguro, com testes de autorização e pentest como critérios obrigatórios para publicar; e instituir um plano de resposta a incidentes.
