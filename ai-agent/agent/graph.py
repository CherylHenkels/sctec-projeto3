import ast
import os
import re
from typing import Literal
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from agent.prompts import SYSTEM_PROMPT
from agent.state import AiAgentState
from agent.tools import LIMITE_MAXIMO_CREDITOS, AI_TOOLS

MAX_ITERATIONS = int(os.getenv("AGENT_MAX_ITERATIONS", "10"))


def _get_llm():
    model_name = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
    llm = ChatGroq(model=model_name, temperature=0)
    return llm.bind_tools(AI_TOOLS)


def reasoning_node(state: AiAgentState) -> dict:
    """Nó de raciocínio e planejamento ReAct com controle explícito de iterações."""
    iteracao_atual = state.get("iteracoes", 0) + 1
    if iteracao_atual > MAX_ITERATIONS:
        return {
            "iteracoes": iteracao_atual,
            "status_operacao": "LIMITE_ITERACOES_EXCEDIDO",
            "messages": [
                AIMessage(
                    content=(
                        f"Execução encerrada por segurança após atingir o limite máximo de {MAX_ITERATIONS} iterações. "
                        "Verifique a disponibilidade da API ou reformule a solicitação."
                    )
                )
            ],
        }

    llm = _get_llm()
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    response = llm.invoke(messages)
    return {"messages": [response], "iteracoes": iteracao_atual}

def rule_validation_node(state: AiAgentState) -> dict:
    """
    Nó intermediário de validação:
    1. Sincroniza os dados estruturados retornados pelas tools anteriores no State.
    2. Bloqueia qualquer tentativa de chamada a `incluir_creditos` se o assinatura não estiver ATIVO
       ou se os créditos ultrapassarem 3000 / forem inválidos.
    """
    updates: dict = {"violacao_regra": None}

    # 1. Extrai dados operacionais das observações (ToolMessages) já executadas
    for msg in state["messages"]:
        if not isinstance(msg, ToolMessage):
            continue
        text = str(msg.content)
        if text.startswith("EMPRESAS_ENCONTRADAS:"):
            try:
                lista = ast.literal_eval(text.split(":", 1)[1].strip())
                if len(lista) == 1:
                    updates["empresa_id"] = lista[0]["id"]
                    updates["empresa_nome"] = lista[0]["nome_fantasia"]
            except Exception:
                pass
        elif text.startswith("EMPRESAS_ENCONTRADAS:"):
            try:
                assinaturas = ast.literal_eval(text.split(":", 1)[1].strip())
                if assinaturas:
                    c = assinaturas[0]
                    updates["empresa_id"] = c["id"]
                    updates["modalidade_cota"] = c["modalidade_cota"]
                    updates["status_assinatura"] = c["status"]
                    updates["saldo_atual"] = c["saldo_creditos"]
            except Exception:
                pass
        elif text.startswith("CREDITOS_INCLUIDOS_SUCESSO:"):
            try:
                c = ast.literal_eval(text.split(":", 1)[1].strip())
                updates["saldo_atual"] = c["saldo_creditos"]
                updates["status_operacao"] = "CREDITOS_INCLUIDOS"
            except Exception:
                pass

    status_assinatura_atual = updates.get("status_assinatura", state.get("status_assinatura"))

    # 2. Valida argumentos da chamada de ferramenta solicitada pelo LLM
    last_message = state["messages"][-1]
    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        bloqueios: list[ToolMessage] = []
        motivo_bloqueio = None

        for tc in last_message.tool_calls:
            if tc["name"] == "incluir_creditos":
                args = tc["args"]
                qtd = int(args.get("creditos", 0))
                updates["creditos_solicitados"] = qtd

                if qtd <= 0 or qtd > LIMITE_MAXIMO_CREDITOS:
                    motivo_bloqueio = (
                        f"Quantidade solicitada ({qtd}) fora da faixa permitida (1 a {LIMITE_MAXIMO_CREDITOS})."
                    )
                elif status_assinatura_atual and status_assinatura_atual.upper() != "ATIVO":
                    motivo_bloqueio = (
                        f"O assinatura encontra-se com status '{status_assinatura_atual}'. Apenas assinaturas ATIVAS podem receber créditos."
                    )

                if motivo_bloqueio:
                    bloqueios.append(
                        ToolMessage(
                            tool_call_id=tc["id"],
                            name=tc["name"],
                            content=f"BLOQUEIO_REGRA_NEGOCIO: {motivo_bloqueio} Não prossiga com a inclusão.",
                        )
                    )

        if bloqueios:
            updates["violacao_regra"] = motivo_bloqueio
            updates["status_operacao"] = "RECUSADO_REGRA_NEGOCIO"
            updates["messages"] = bloqueios

    return updates

tool_execution_node = ToolNode(AI_TOOLS)


def final_response_node(state: AiAgentState) -> dict:
    """Consolida o status antes de encerrar a execução."""

    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, ToolMessage) and msg.name == "incluir_creditos":
            if str(msg.content).startswith("CREDITOS_INCLUIDOS_SUCESSO:"):
                return {"status_operacao": "CREDITOS_INCLUIDOS"}
            break

    status = state.get("status_operacao") or "EM PROCESSAMENTO"

    if status == "EM PROCESSAMENTO":
        instrucao = next(
            (
                str(msg.content)
                for msg in reversed(state.get("messages", []))
                if isinstance(msg, HumanMessage)
            ),
            "",
        )
        pedido = re.search(
            r"\b(?:adicione|adicionar|inclua|incluir|acrescente|acrescentar)"
            r"\s+([+-]?(?:\d{1,3}(?:[.\u00a0\u202f ]\d{3})+|\d+))\s+créditos?\b",
            instrucao,
            re.IGNORECASE,
        )
        if pedido:
            quantidade = int(re.sub(r"[.\s]", "", pedido.group(1)))
            if not 1 <= quantidade <= LIMITE_MAXIMO_CREDITOS:
                return {"status_operacao": "RECUSADO_REGRA_NEGOCIO"}

    if status != "EM PROCESSAMENTO":
        return {"status_operacao": status}

    if state.get("violacao_regra"):
        return {"status_operacao": "RECUSADO_REGRA_NEGOCIO"}

    ultima = state["messages"][-1]
    if isinstance(ultima, AIMessage) and not ultima.tool_calls:
        parecer = str(ultima.content).casefold()
        if (
            "**recusada**" in parecer
            and "assinatura" in parecer
            and "inativa" in parecer
            and "créditos" in parecer
        ):
            return {"status_operacao": "RECUSADO_REGRA_NEGOCIO"}
        
    return {"status_operacao": "CONCLUIDO_CONSULTA_OU_RECUSA_ESCOPO"}


def route_after_reasoning(state: AiAgentState) -> Literal["validate_rules", "final_response"]:
    if state.get("iteracoes", 0) > MAX_ITERATIONS:
        return "final_response"
    last_message = state["messages"][-1]
    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        return "validate_rules"
    return "final_response"


def route_after_validation(state: AiAgentState) -> Literal["reasoning", "execute_tools"]:
    if state.get("violacao_regra"):
        return "reasoning"
    return "execute_tools"

def build_graph():
    workflow = StateGraph(AiAgentState)

    workflow.add_node("reasoning", reasoning_node)
    workflow.add_node("validate_rules", rule_validation_node)
    workflow.add_node("execute_tools", tool_execution_node)
    workflow.add_node("final_response", final_response_node)

    workflow.add_edge(START, "reasoning")
    workflow.add_conditional_edges(
        "reasoning",
        route_after_reasoning,
        {
            "validate_rules": "validate_rules",
            "final_response": "final_response",
        },
    )
    workflow.add_conditional_edges(
        "validate_rules",
        route_after_validation,
        {
            "reasoning": "reasoning",
            "execute_tools": "execute_tools",
        },
    )
    workflow.add_edge("execute_tools", "reasoning")
    workflow.add_edge("final_response", END)

    return workflow.compile()