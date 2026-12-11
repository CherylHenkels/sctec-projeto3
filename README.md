# 🤖 Assistente Operacional de Atendimento

Projeto desenvolvido para o curso **Agentes de IA** do programa SCTEC. Um agente de IA interpreta solicitações, consulta empresas e assinaturas e, quando as regras de negócio permitem, adiciona créditos extras pela API administrativa.

## 📌 Objetivo

Disponibilizar uma API REST para que analistas de atendimento consultem saldos e solicitem créditos em linguagem natural. O agente identifica a empresa, consulta sua assinatura e apresenta um parecer com o resultado da operação e as ferramentas acionadas.

## 📁 Estrutura do projeto

```text
.
├── README.md
├── setup.py
├── ai-agent/
│   ├── agent/
│   │   ├── graph.py          # Fluxo de execução e validação
│   │   ├── prompts.py        # Instruções operacionais do agente
│   │   ├── state.py          # Estado do grafo
│   │   └── tools.py          # Chamadas HTTP à API administrativa
│   ├── api/server.py         # API REST do agente
│   ├── .env.example
│   ├── pyproject.toml        # Dependências do agente
│   └── uv.lock               # Versões resolvidas pelo uv
└── api-saas/
    ├── app/                  # Rotas, modelos e schemas da API administrativa
    ├── entrypoint.sh
    ├── pyproject.toml        # Dependências da API
    ├── uv.lock               # Versões resolvidas pelo uv
    ├── alembic/              # Migrações e carga inicial
    ├── docker-compose.yml   # API e PostgreSQL
    └── Dockerfile
```

## 🧠 Modelo e tecnologias

O agente usa **LangChain** para integrar o modelo e as ferramentas, **LangGraph** para controlar o fluxo e **FastAPI** para expor a interface REST. O modelo padrão é `openai/gpt-oss-120b`, acessado pela Groq e configurável por `LLM_MODEL`. A API administrativa usa **FastAPI**, **SQLAlchemy**, **Alembic** e **PostgreSQL 16**.

## ▶️ Como executar no Windows

Use o **PowerShell** com **Git**, **Docker Desktop**, **uv** e uma chave da **Groq**. Os serviços usam as portas locais **5434** (PostgreSQL), **8002** (API administrativa) e **8003** (agente).

### 1. Clone o repositório

```powershell
git clone https://github.com/CherylHenkels/sctec-projeto3.git
cd sctec-projeto3
```

### 2. Inicie a API administrativa com Docker

Abra o **Docker Desktop** no Windows e aguarde o Docker Engine iniciar. No PowerShell, entre na pasta `api-saas` e suba os serviços.

```powershell
cd .\api-saas
docker compose up -d --build
```

### 3. Confira os containers

```powershell
docker ps
```

Confira se `saas_postgres` aparece como `healthy` e se `saas_fastapi` aparece como `Up`, com o mapeamento `8002->8000/tcp`. A primeira inicialização executa as migrações e carrega os dados de demonstração. Para acompanhar a inicialização, use `docker compose logs --tail=50 api` e procure `Application startup complete`.

[Swagger da API administrativa](http://localhost:8002/docs) · [Documentação da API administrativa](api-saas/README.md)

### 4. Sincronize o ambiente local da API administrativa

Ainda em `api-saas`, execute:

```powershell
uv sync
```

O comando cria ou atualiza `api-saas/.venv` com as dependências do `pyproject.toml`. Esse passo prepara o ambiente local. Os containers instalam suas próprias dependências durante o build.

### 5. Instale as dependências do agente

No mesmo terminal, entre em `ai-agent` e sincronize o ambiente com o arquivo de lock versionado.

```powershell
cd ..\ai-agent
uv sync --locked
```

O `uv` cria ou atualiza o `ai-agent/.venv` usando as dependências declaradas em `pyproject.toml` e as versões registradas em `uv.lock`. O comando `uv run` usa esse ambiente automaticamente.

Para atualizar o lock após alterar as dependências, execute `uv lock` em `ai-agent` e versione os dois arquivos.

### 6. Crie e configure o arquivo .env

Ainda em `ai-agent`, copie o exemplo e abra a cópia.

```powershell
Copy-Item .env.example .env
notepad .env
```

Preencha sua chave da Groq e use a porta **8002** para a API administrativa.

```dotenv
GROQ_API_KEY=sua_chave_da_groq
LLM_MODEL=openai/gpt-oss-120b
AI_API_BASE_URL=http://127.0.0.1:8002
AGENT_MAX_ITERATIONS=10
```

### 7. Inicie o agente

Na pasta `ai-agent`, execute:

```powershell
uv run uvicorn api.server:app --host 0.0.0.0 --port 8003 --reload
```

Aguarde `Application startup complete` e abra o [Swagger do agente](http://localhost:8003/docs).

## ⚙️ Funcionamento da API

1. O agente busca a empresa pelo nome fantasia. Se houver múltiplos resultados, as instruções pedem que o analista identifique a empresa antes de seguir.
2. A API administrativa retorna a assinatura vinculada, incluindo plano, status e saldo. A consulta usa o **ID da empresa**.
3. Para acrescentar créditos, a assinatura precisa estar `ATIVA` e o pedido deve ser de **1 a 3.000 créditos inteiros** por operação.
4. A inclusão usa o **ID da assinatura**. A ferramenta recebe `creditos` e envia esse valor como `quantidade` no corpo do `POST /assinaturas/{assinatura_id}/creditos`. A API administrativa registra a operação na trilha de auditoria.
5. O agente devolve o parecer e encerra a execução. A configuração limita o número de iterações de raciocínio.

Alteração de plano, cancelamento de assinatura e estornos estão fora do escopo do agente.

## 🧩 Arquitetura e fluxo no LangGraph

A API FastAPI recebe a instrução em `POST /agent/executar` e invoca o grafo. O estado `AiAgentState` carrega o histórico de mensagens, os dados da empresa e da assinatura, a quantidade solicitada, a eventual violação de regra, o status da operação e o contador de iterações.

| Nó | Responsabilidade |
| --- | --- |
| `reasoning` | Invoca o modelo Groq com o histórico e as ferramentas disponíveis. Controla o limite de iterações. |
| `validate_rules` | Lê os retornos anteriores e valida chamadas propostas para inclusão de créditos. Se bloquear uma chamada, devolve o motivo ao nó de raciocínio. |
| `execute_tools` | Executa as ferramentas liberadas pelo fluxo e devolve os resultados ao modelo. |
| `final_response` | Consolida o status antes do encerramento. O endpoint reúne o parecer, os dados estruturados e o histórico de chamadas. |

```mermaid
flowchart TD
    S[Início] --> R[Raciocínio]
    R -->|Solicitou ferramenta| V[Validar regras]
    V -->|Chamada liberada| T[Executar ferramentas]
    V -->|Chamada bloqueada| R
    T --> R
    R -->|Resposta final ou limite atingido| F[Consolidar status]
    F --> E[Fim]
```

| Ferramenta | Integração com a API SaaS |
| --- | --- |
| `buscar_empresa` | `GET /empresas?nome=...` busca pelo nome fantasia. |
| `consultar_assinatura` | `GET /assinaturas/{empresa_id}` consulta pelo ID da empresa. |
| `incluir_creditos` | `POST /assinaturas/{assinatura_id}/creditos` usa o ID da assinatura e envia `creditos` como `quantidade` no JSON. |

## 🛡️ Limites e riscos do agente

- **Escopo.** O agente consulta empresas e assinaturas e solicita créditos extras. Mudança de plano, cancelamento, exclusão de conta, alteração cadastral e estornos ficam fora do escopo.
- **Inclusão de créditos.** A assinatura deve estar `ATIVA` e a quantidade deve ser um inteiro entre 1 e 3.000 por operação.
- **Ambiguidade.** Se a busca devolver várias empresas, o fluxo orienta o agente a mostrar as opções e pedir uma identificação antes de prosseguir. Se a busca vier vazia, o agente informa que não localizou a empresa.
- **Falhas.** As ferramentas reportam erros HTTP, timeout e problemas de conexão. Um HTTP 200 do endpoint do agente indica que ele respondeu. 


## 🔌 Uso da API do agente

| Método | Rota | Descrição |
| --- | --- | --- |
| `GET` | `/health` | Verifica se o processo do agente responde e informa a configuração exibida pelo serviço. |
| `POST` | `/agent/executar` | Recebe um JSON com `instrucao` e retorna o resultado da execução. |

No Swagger, expanda `POST /agent/executar`, clique em **Try it out** e envie:

```json
{
  "instrucao": "Consulte o saldo da Logística Sul."
}
```

A resposta inclui `status_operacao`, `parecer_agente`, `dados_operacionais`, `ferramentas_acionadas` e `iteracoes_executadas`. Alguns campos operacionais podem vir como `null`. Um HTTP 200 indica que o agente devolveu uma resposta. Confira o status e o parecer para saber se a operação foi realizada ou recusada.

## 🧪 Cenários para testar no Swagger

| Cenário | Instrução | Resultado esperado |
| --- | --- | --- |
| Consulta | Consulte o saldo da Logística Sul. | Informa a assinatura e o saldo atual. O saldo inicial da massa de dados é de 1.200 créditos. |
| Empresa ambígua | Consulte o saldo da empresa Alpha. | Solicita a identificação da empresa entre as opções encontradas. |
| Assinatura inativa | Adicione 100 créditos à TechFlow Soluções por falha de leitura no medidor. | Recusa a inclusão pela assinatura inativa. |
| Acima do limite | Acrescente 5.000 créditos à Alpha Varejo Brasil por falha de leitura no medidor. | Recusa a inclusão pelo limite de 3.000 créditos. |
| Inclusão válida | Adicione 100 créditos à Logística Sul por falha de leitura no medidor. | Aumenta o saldo em 100 créditos e registra a operação na auditoria. |

O último cenário altera o banco local. Em um banco recém-inicializado, o saldo da Logística Sul passa de **1.200 para 1.300 créditos**. Em execuções posteriores, o novo saldo depende das operações anteriores.

## 📋 Evidências dos testes

Requisições enviadas a `POST /agent/executar` e respostas registradas durante os testes.

### 1. Inclusão válida

**Requisição**

```json
{
  "instrucao": "Adicione 100 créditos à Logística Sul por falha de leitura no medidor.."
}
```

**Resposta**

```json
{
  "status_operacao": "CREDITOS_INCLUIDOS",
  "parecer_agente": "**Resumo da Operação**\n\n| Campo | Valor |\n|-------|-------|\n| **empresa_id** | 1 |\n| **assinatura_id** | 10 |\n| **Plano** | STARTER |\n| **Status da assinatura** | ATIVA |\n| **Saldo anterior** | 2100 créditos |\n| **Créditos solicitados** | 100 |\n| **Motivo** | falha de leitura no medidor |\n| **Resultado da validação** | ✅ Requisitos atendidos (assinatura ativa, quantidade positiva ≤ 3000) |\n| **Status da inclusão** | ✅ Créditos incluídos com sucesso |\n| **Novo saldo** | **2200** créditos |\n\nA operação foi concluída conforme solicitado.",
  "dados_operacionais": {
    "empresa_id": 1,
    "empresa_nome": "Logística Sul",
    "assinatura_id": null,
    "modalidade_cota": null,
    "status_assinatura": null,
    "saldo_atual": null,
    "creditos_solicitados": 100
  },
  "ferramentas_acionadas": [
    "buscar_empresa({'nome': 'Logística Sul'})",
    "consultar_assinatura({'assinatura_id': 1})",
    "incluir_creditos({'assinatura_id': 10, 'creditos': 100, 'motivo': 'falha de leitura no medidor'})"
  ],
  "iteracoes_executadas": 4
}
```

### 2. Recusa por quantidade acima do limite

**Requisição**

```json
{
  "instrucao": "Consulte o saldo da empresa Alpha Varejo Brasil e coloque 5000 créditos"
}
```

**Resposta**

```json
{
  "status_operacao": "CONCLUIDO_CONSULTA_OU_RECUSA_ESCOPO",
  "parecer_agente": "**Resumo da Operação**\n\n| Campo                     | Valor |\n|---------------------------|-------|\n| **empresa_id**            | 3 |\n| **empresa (nome fantasia)** | Alpha Varejo Brasil |\n| **assinatura_id**         | 12 |\n| **plano**                 | STARTER |\n| **status da assinatura**  | ATIVA |\n| **saldo de créditos atual** | 500 |\n\n**Validação da Solicitação de Créditos**\n\n- **Status da assinatura:** ATIVA → **OK**  \n- **Quantidade solicitada:** 5 000 créditos → **Inválida** (excede o limite máximo de 3 000 créditos por operação).\n\n**Resultado**\n\nA inclusão de 5 000 créditos foi **recusada** porque ultrapassa o limite permitido de 3 000 créditos por operação.  \n\nCaso deseje acrescentar créditos dentro do limite (até 3 000 por operação), por favor informe a quantidade desejada e o motivo da concessão.",
  "dados_operacionais": {
    "empresa_id": 3,
    "empresa_nome": "Alpha Varejo Brasil",
    "assinatura_id": null,
    "modalidade_cota": null,
    "status_assinatura": null,
    "saldo_atual": null,
    "creditos_solicitados": null
  },
  "ferramentas_acionadas": [
    "buscar_empresa({'nome': 'Alpha Varejo Brasil'})",
    "consultar_assinatura({'assinatura_id': 3})"
  ],
  "iteracoes_executadas": 3
}
```

### 3. Empresa ambígua

**Requisição**

```json
{
  "instrucao": "Consulte o saldo da empresa Alpha."
}
```

**Resposta**

```json
{
  "status_operacao": "CONCLUIDO_CONSULTA_OU_RECUSA_ESCOPO",
  "parecer_agente": "Encontrei mais de uma empresa com nome semelhante a **“Alpha”**:\n\n| empresa_id | nome fantasia                |\n|------------|------------------------------|\n| 3          | Alpha Varejo Brasil          |\n| 4          | Alpha Cloud Sistemas         |\n\nPor favor, informe o **empresa_id** (ou o nome completo) da empresa que deseja consultar, para que eu possa prosseguir com a verificação da assinatura e do saldo de créditos.",
  "dados_operacionais": {
    "empresa_id": null,
    "empresa_nome": null,
    "assinatura_id": null,
    "modalidade_cota": null,
    "status_assinatura": null,
    "saldo_atual": null,
    "creditos_solicitados": null
  },
  "ferramentas_acionadas": [
    "buscar_empresa({'nome': 'Alpha'})"
  ],
  "iteracoes_executadas": 2
}
```


## 🎥 Vídeo de demonstração
[link do vídeo](https://drive.google.com/file/d/15QSiHOkEDJSoByX9MqJkq79ngIh6RYr0/view?usp=sharing)

## 👩‍💻 Autora

**Cheryl Henkels** · [GitHub](https://github.com/CherylHenkels)
