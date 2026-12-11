# 🤖 Assistente Operacional de Atendimento 

 Projeto desenvolvido para o curso **Agentes de IA** do programa SCTEC. O agente interpreta solicitações em linguagem natural, consulta empresas e assinaturas e, quando as regras de negócio permitem, adiciona créditos extras pela API administrativa.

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
│   ├── .env.example          # Exemplo de .env
│   ├── pyproject.toml        # Dependências do agente
│   └── uv.lock               # Versões resolvidas pelo uv
└── api-saas/
    ├── app/                  # Rotas, modelos e schemas da API administrativa
    ├── alembic/              # Migrações e carga inicial
    ├── entrypoint.sh   
    ├── pyproject.toml        # Dependências da API
    ├── uv.lock               # Versões resolvidas pelo uv
    ├── docker-compose.yml    # API e PostgreSQL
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

Confira se `saas_postgres` aparece como `healthy` e se `saas_fastapi` aparece como `Up`, com o mapeamento `8002->8000/tcp`. Dois containers devem aparecer.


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

O `uv` cria ou atualiza o `ai-agent/.venv` usando as dependências declaradas em `pyproject.toml` e as versões registradas em `uv.lock`.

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
3. Para acrescentar créditos, a assinatura precisa estar `ATIVA` e o pedido deve ser de **1 a 3.000 créditos** por operação.

Alteração de plano, cancelamento de assinatura e estornos estão fora do escopo do agente.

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

## 🎥 Video de demonstração

## 👩‍💻 Autora

**Cheryl Henkels** · [GitHub](https://github.com/CherylHenkels)
