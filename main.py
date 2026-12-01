import json
import logging
import os
from pathlib import Path
from typing import Any

from azure.ai.projects import AIProjectClient
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from pydantic import BaseModel

from db_inventario import consultar_inventario_ferreyros

load_dotenv()
logger = logging.getLogger("uvicorn.error")
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
FOUNDRY_PROJECT_ENDPOINT = os.environ["FOUNDRY_PROJECT_ENDPOINT"].rstrip("/")
FOUNDRY_FEATURES_HEADER = (
    "A2AAgents=V1Preview,WorkflowAgents=V1Preview,DraftAgents=V1Preview,"
    "VoiceAgents=V1Preview,DigitalWorker=V1Preview,GitHubCopilot=V1Preview,"
    "Skills=V1Preview,MicrosoftCopilot=V1Preview,ModelRouterControls=V1Preview"
)

app = FastAPI(title="Asistente Empresarial Ferreyros")

_project_client: AIProjectClient | None = None


def _get_project_client() -> AIProjectClient:
    global _project_client
    if _project_client is None:
        _project_client = AIProjectClient(
            endpoint=FOUNDRY_PROJECT_ENDPOINT,
            credential=DefaultAzureCredential(),
        )
    return _project_client


def _get_openai_client(agent_name: str) -> OpenAI:
    api_key = os.environ.get("AZURE_AI_API_KEY", "").strip()
    if api_key:
        # Autenticación directa por API Key para entornos Serverless (Vercel) sin az login
        return OpenAI(
            api_key=api_key,
            base_url=f"{FOUNDRY_PROJECT_ENDPOINT}/agents/{agent_name}/endpoint/protocols/openai",
            default_query={"api-version": "v1"},
            default_headers={
                "api-key": api_key,
                "Foundry-Features": FOUNDRY_FEATURES_HEADER,
            },
        )

    # Respaldo local mediante Entra ID (DefaultAzureCredential)
    return _get_project_client().get_openai_client(agent_name=agent_name)


AGENTS = {
    "agente1": os.environ["AGENT_1_NAME"],
    "agente2": os.environ["AGENT_2_NAME"],
}

MAX_TOOL_ITERATIONS = 5

# Registra qué agente originó cada response_id para evitar cruce de historiales entre agentes
response_agent_owners: dict[str, str] = {}


class ChatRequest(BaseModel):
    agent: str
    message: str
    previous_response_id: str | None = None
    reset: bool = False


class ResetRequest(BaseModel):
    agent: str
    previous_response_id: str | None = None


def _execute_catalog_tool_call(name: str, raw_arguments: str | None) -> str:
    if name != "consultar_inventario_ferreyros":
        return json.dumps(
            {"status": "error", "mensaje": f"Herramienta no soportada: {name}"},
            ensure_ascii=False,
        )

    try:
        args: dict[str, Any] = json.loads(raw_arguments or "{}")
    except json.JSONDecodeError:
        args = {}

    result = consultar_inventario_ferreyros(
        modelo=args.get("modelo"),
        ciudad=args.get("ciudad"),
        sector=args.get("sector"),
        modalidad=args.get("modalidad"),
    )
    return json.dumps(result, ensure_ascii=False)


@app.get("/")
def inicio():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/inventario")
def api_inventario(
    modelo: str | None = Query(default=None),
    ciudad: str | None = Query(default=None),
    sector: str | None = Query(default=None),
    modalidad: str | None = Query(default=None),
):
    return consultar_inventario_ferreyros(
        modelo=modelo,
        ciudad=ciudad,
        sector=sector,
        modalidad=modalidad,
    )


@app.post("/api/chat")
def chat(req: ChatRequest):
    if req.agent not in AGENTS:
        raise HTTPException(status_code=400, detail="Agente no válido")
    clean_message = req.message.strip()
    if not clean_message:
        raise HTTPException(status_code=400, detail="Mensaje no válido")

    prev_id = None if req.reset else (req.previous_response_id.strip() if req.previous_response_id else None)
    if prev_id:
        owner = response_agent_owners.get(prev_id)
        if owner is not None and owner != req.agent:
            raise HTTPException(
                status_code=400,
                detail="El identificador de conversación pertenece a otro agente",
            )

    try:
        client = _get_openai_client(agent_name=AGENTS[req.agent])
        request_kwargs: dict[str, Any] = {"input": clean_message}
        if prev_id:
            request_kwargs["previous_response_id"] = prev_id

        response = client.responses.create(**request_kwargs)
        used_tools: list[str] = []

        # Solo Fer-Catalogo (agente1) ejecuta la herramienta de inventario en tiempo real
        if req.agent == "agente1":
            for _ in range(MAX_TOOL_ITERATIONS):
                output_items = getattr(response, "output", None) or []
                tool_calls = [
                    item
                    for item in output_items
                    if getattr(item, "type", None) == "function_call"
                ]
                if not tool_calls:
                    break

                tool_outputs = []
                for call in tool_calls:
                    tool_name = getattr(call, "name", "")
                    if tool_name and tool_name not in used_tools:
                        used_tools.append(tool_name)
                    tool_result = _execute_catalog_tool_call(
                        tool_name,
                        getattr(call, "arguments", None),
                    )
                    tool_outputs.append(
                        {
                            "type": "function_call_output",
                            "call_id": call.call_id,
                            "output": tool_result,
                        }
                    )

                response = client.responses.create(
                    input=tool_outputs,
                    previous_response_id=response.id,
                )

        if getattr(response, "id", None):
            response_agent_owners[response.id] = req.agent

        return {
            "reply": response.output_text or "Sin respuesta",
            "previous_response_id": getattr(response, "id", None),
            "agent": req.agent,
            "used_tools": used_tools,
        }
    except Exception:
        logger.exception("Error al consultar Foundry")
        raise HTTPException(status_code=502, detail="No se pudo consultar el agente")


@app.post("/api/chat/reset")
def reset_chat(req: ResetRequest):
    if req.agent not in AGENTS:
        raise HTTPException(status_code=400, detail="Agente no válido")

    prev_id = req.previous_response_id.strip() if req.previous_response_id else None
    if prev_id and response_agent_owners.get(prev_id) == req.agent:
        response_agent_owners.pop(prev_id, None)

    return {
        "status": "ok",
        "agent": req.agent,
        "previous_response_id": None,
    }


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")