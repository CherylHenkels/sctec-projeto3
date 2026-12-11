# server.py

import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field

load_dotenv()

from agent.graph import MAX_ITERATIONS, build_graph  # noqa: E402


app = FastAPI(
    title="Agent API (LangChain + LangGraph)",
    description="API REST do Assistente Operacional de Atendimento para consulta de assinaturas e créditos numa empresa",
    version="1.0.0",
)

graph = build_graph()

class ExecucaoRequest(BaseModel):
    instrucao: str = Field(
        ...,
        min_length=3,
        examples=[
            "Consulte o saldo da Logística Sul e adicione 450 créditos extras por falha de leitura no medidor"
        ],
        description="Solicitação operacional em linguagem natural enviada pelo analista."
    )

class DadosOperacionaisOut(BaseModel):
    empresa_id: int | None = None
    empresa_nome: str | None = None
    assinatura_id: int | None = None
    modalidade_cota: str | None = None
    status_assinatura: str | None = None
    saldo_atual: int | None = None
    creditos_solicitados: int | None = None


class ExecucaoResponse(BaseModel):
    status_operacao: str
    parecer_agente: str
    dados_operacionais: DadosOperacionaisOut
    ferramentas_acionadas: list[str]
    iteracoes_executadas: int

@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "modelo_llm": os.getenv("LLM_MODEL", "openai/gpt-oss-120b"),
        "api_base": os.getenv(
            "API_BASE_URL",
            "http://localhost:8002"
        ),
    }

@app.post("/agent/executar", response_model=ExecucaoResponse)
def executar_agente(payload: ExecucaoRequest):

    initial_state = {
        "messages": [HumanMessage(content=payload.instrucao)],
        "empresa_id": None,
        "empresa_nome": None,
        "assinatura_id": None,
        "modalidade_cota": None,
        "status_assinatura": None,
        "saldo_atual": None,
        "creditos_solicitados": None,
        "violacao_regra": None,
        "status_operacao": "EM PROCESSAMENTO",
        "iteracoes": 0,
    }

    try:
        final_state = graph.invoke(
            initial_state,
            config={"recursion_limit": MAX_ITERATIONS * 3},
        )

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Falha interna durante a execução do grafo LangGraph: {str(exc)}",
        )

    ferramentas = []
    parecer = ""

    for msg in final_state.get("messages", []):
        if isinstance(msg, AIMessage) and msg.tool_calls:
            for tc in msg.tool_calls:
                ferramentas.append(
                    f"{tc['name']}({tc['args']})"
                )

    for msg in reversed(final_state.get("messages", [])):
        if isinstance(msg, AIMessage) and msg.content:
            parecer = str(msg.content)
            break

    return ExecucaoResponse(
        status_operacao=final_state.get(
            "status_operacao",
            "CONCLUIDO"
        ),
        parecer_agente=parecer,
        dados_operacionais=DadosOperacionaisOut(
            empresa_id=final_state.get("empresa_id"),
            empresa_nome=final_state.get("empresa_nome"),
            assinatura_id=final_state.get("assinatura_id"),
            modalidade_cota=final_state.get("modalidade_cota"),
            status_assinatura=final_state.get("status_assinatura"),
            saldo_atual=final_state.get("saldo_atual"),
            creditos_solicitados=final_state.get("creditos_solicitados"),
        ),
        ferramentas_acionadas=ferramentas,
        iteracoes_executadas=final_state.get("iteracoes", 0),
    )

