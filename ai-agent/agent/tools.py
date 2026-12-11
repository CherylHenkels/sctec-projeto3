import os
import httpx
from langchain_core.tools import tool
from pydantic import BaseModel, Field


AI_API_URL = os.getenv("AI_API_BASE_URL", "http://localhost:8002")
LIMITE_MAXIMO_CREDITOS = 3000

class BuscarEmpresaInput(BaseModel):
    nome: str = Field(..., min_length=2, description="Nome fantasia ou termo de busca da empresa.")

def _format_http_error(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        detail = exc.response.text
        if status == 404:
            return f"Erro HTTP 404 (Não Encontrado): Recurso inexistente na API. Detalhe: {detail}"
        if status == 422:
            return f"Erro HTTP 422 (Dados Inválidos): Parâmetros rejeitados pelo contrato da API. Detalhe: {detail}"
        return f"Erro HTTP {status} na API: {detail}"
    if isinstance(exc, httpx.TimeoutException):
        return "Erro de Timeout: A API excedeu o tempo limite de resposta (10s)."
    return f"Erro de conexão com a API: {str(exc)}"

@tool(args_schema=BuscarEmpresaInput)
def buscar_empresa(nome: str) -> str:
    """Busca empresas cadastradas pelo nome fantasia (GET /empresas?nome=...) para obter empresa_id e Unidade Consumidora."""
    try:
        with httpx.Client(base_url=AI_API_URL, timeout=10.0) as client:
            response = client.get("/empresas", params={"nome": nome.strip()})
            response.raise_for_status()
            empresas = response.json()
            if not empresas:
                return f"RESULTADO_VAZIO: Nenhuma empresa encontrada para '{nome}'."
            return f"EMPRESAS_ENCONTRADAS: {empresas}"
    except Exception as exc:
        return _format_http_error(exc)



class ConsultarAssinaturaInput(BaseModel):
    assinatura_id: int = Field(..., gt=0, description="ID numérico positivo da empresa.")


@tool(args_schema=ConsultarAssinaturaInput)
def consultar_assinatura(assinatura_id: int) -> str:
    """Consulta a assinatura vigente da empresa (GET /assinaturas/{assinatura_id}), retornando empresa_id, o plano, o status , o saldo_creditos_api e o limite_usuarios"""
    try:
        with httpx.Client(base_url=AI_API_URL, timeout=10.0) as client:
            response = client.get(f"/assinaturas/{assinatura_id}")
            response.raise_for_status()
            return f"ASSINATURAS_ENCONTRADAS: {response.json()}"
    except Exception as exc:
        return _format_http_error(exc)


class IncluirCreditosInput(BaseModel):
    assinatura_id: int = Field(..., gt=0, description="ID numérico positivo da assinatura.")
    creditos: int = Field(
        ...,
        gt=0,
        le=LIMITE_MAXIMO_CREDITOS,
        description="Quantidade positiva de créditos (máximo permitido: 3000 por operação).",
    )
    motivo: str = Field(..., min_length=5, description="Motivo operacional da concessão de créditos.")


@tool(args_schema=IncluirCreditosInput)
def incluir_creditos(assinatura_id: int, creditos: int, motivo: str) -> str:
    """Inclui créditos extras em uma assinatura ativa (PATCH /assinaturas/{assinatura_id}/creditos). Limite máximo: 3000."""
    if creditos <= 0:
        return "VALIDACAO_RECUSADA: A quantidade de créditos deve ser estritamente maior que zero."
    if creditos > LIMITE_MAXIMO_CREDITOS:
        return (
            f"VALIDACAO_RECUSADA: A quantidade solicitada ({creditos}) excede o teto operacional "
            f"de {LIMITE_MAXIMO_CREDITOS} por operação."
        )

    try:
        with httpx.Client(base_url=AI_API_URL, timeout=10.0) as client:
            
            response = client.post(
                f"/assinaturas/{assinatura_id}/creditos",
                json={"quantidade": creditos, "motivo": motivo.strip()},
            )
            response.raise_for_status()
            return f"CREDITOS_INCLUIDOS_SUCESSO: {response.json()}"
    except Exception as exc:
        return _format_http_error(exc)


AI_TOOLS = [
    buscar_empresa,
    consultar_assinatura,
    incluir_creditos,
]


