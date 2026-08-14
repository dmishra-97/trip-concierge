from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import uuid4

from a2a.helpers.proto_helpers import new_task_from_user_message, new_text_message, new_text_part
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from google.protobuf.json_format import MessageToDict
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

logger = logging.getLogger(__name__)

InvokeFn = Callable[[str], Awaitable[str] | str]


def card_dict(card: AgentCard) -> dict[str, Any]:
    return MessageToDict(card)


def make_agent_card(
    *,
    name: str,
    description: str,
    url: str,
    skill_id: str,
    skill_name: str,
    examples: list[str],
) -> AgentCard:
    skill = AgentSkill(
        id=skill_id,
        name=skill_name,
        description=description,
        tags=["trip-concierge", skill_id],
        examples=examples,
        input_modes=["text/plain", "application/json"],
        output_modes=["application/json", "text/plain"],
    )
    return AgentCard(
        name=name,
        description=description,
        version="0.1.0",
        default_input_modes=["text/plain", "application/json"],
        default_output_modes=["application/json", "text/plain"],
        capabilities=AgentCapabilities(streaming=True, extended_agent_card=False),
        supported_interfaces=[
            AgentInterface(protocol_binding="JSONRPC", url=url, protocol_version="1.0")
        ],
        skills=[skill],
    )


class JsonAgentExecutor(AgentExecutor):
    def __init__(self, invoke: InvokeFn) -> None:
        self._invoke = invoke

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        if context.current_task:
            task = context.current_task
        else:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue=event_queue, task_id=task.id, context_id=task.context_id)
        await updater.start_work(new_text_message("Processing request..."))
        query = context.get_user_input() if context.message else ""
        result = self._invoke(query)
        if hasattr(result, "__await__"):
            result = await result  # type: ignore[misc]
        text = result if isinstance(result, str) else json.dumps(result)
        await updater.add_artifact(parts=[new_text_part(text, media_type="application/json")])
        await updater.complete(new_text_message("Request is completed!"))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        return None


def build_a2a_app(
    card: AgentCard,
    invoke: InvokeFn,
    *,
    extra_routes: list[Route] | None = None,
) -> Starlette:
    handler = DefaultRequestHandler(
        agent_executor=JsonAgentExecutor(invoke),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    routes: list[Any] = []
    routes.extend(create_agent_card_routes(card))
    routes.extend(create_jsonrpc_routes(handler, "/", enable_v0_3_compat=True))
    if extra_routes:
        routes.extend(extra_routes)
    return Starlette(routes=routes)


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


def health_route() -> Route:
    return Route("/health", health, methods=["GET"])


def extract_a2a_text(payload: dict[str, Any]) -> str:
    result = payload.get("result") or payload
    if isinstance(result, str):
        return result
    artifacts = result.get("artifacts") or []
    chunks: list[str] = []
    for art in artifacts:
        for part in art.get("parts") or []:
            if part.get("text"):
                chunks.append(part["text"])
    if chunks:
        return "\n".join(chunks)
    status = result.get("status") or {}
    message = status.get("message") or {}
    for part in message.get("parts") or []:
        if part.get("text"):
            chunks.append(part["text"])
    return "\n".join(chunks)


def jsonrpc_send_message_body(text: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": str(uuid4()),
        "method": "SendMessage",
        "params": {
            "message": {
                "role": "ROLE_USER",
                "messageId": str(uuid4()),
                "parts": [{"text": text}],
            }
        },
    }
