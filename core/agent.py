from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, Collection, cast

import langchain.agents as _langchain_agents
from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import HumanMessage
from langchain_core.retrievers import BaseRetriever

from prompts import join_prompt_sections
from prompts import system as system_prompts
from core import chat_endpoint
from core.config import get_language, get_protocol_name
from core.language import language_instructions
from core.agent_types import AgentGraph
from core.tools import get_tools, make_rfc_search
from core.tool_result import DotNetBuildData, ToolResult

from core.model_compat import install_reasoning_compat

install_reasoning_compat()


@dataclass
class AgentConfig:
    model: str = field(default_factory=lambda: chat_endpoint.model_defaults().model)
    temperature: float = field(default_factory=lambda: chat_endpoint.model_defaults().temperature)
    reasoning_format: str | None = field(default_factory=lambda: chat_endpoint.model_defaults().reasoning_format)
    thinking_type: str | None = field(default_factory=lambda: chat_endpoint.model_defaults().thinking_type)
    reasoning_effort: str | None = field(default_factory=lambda: chat_endpoint.model_defaults().reasoning_effort)
    system_prompt: str = system_prompts.default()
    language: str = "en"


class _LanguageMiddleware(AgentMiddleware):
    """Reinforce language in the task sent to each model call, without changing state."""

    def __init__(self, language: str) -> None:
        self.instruction = language_instructions(language)

    def _localized_request(self, request: ModelRequest) -> ModelRequest:
        messages = list(request.messages)
        for index in range(len(messages) - 1, -1, -1):
            message = messages[index]
            if not isinstance(message, HumanMessage):
                continue
            # LangChain leaves the dictionary type in multimodal messages unspecified.
            content = cast(str | list[str | dict[str, object]], getattr(message, "content"))
            localized: str | list[str | dict[str, object]]
            if isinstance(content, str):
                localized = content + "\n\n" + self.instruction
            else:
                localized = [*content, {"type": "text", "text": self.instruction}]
            messages[index] = message.model_copy(update={"content": localized})
            break
        return request.override(messages=messages)

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> ModelResponse:
        return handler(self._localized_request(request))

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[ModelResponse]],
    ) -> ModelResponse:
        return await handler(self._localized_request(request))


def build_agent_graph(
    *,
    retriever: BaseRetriever,
    config: AgentConfig | None = None,
    tool_names: Collection[str] | None = None,
    read_files: Collection[Path | str] | None = None,
    write_files: Collection[Path | str] | None = None,
    write_roots: Collection[Path | str] | None = None,
    mutator_build: Callable[[], ToolResult[DotNetBuildData]] | None = None,
) -> AgentGraph:
    if config is None:
        config = AgentConfig(language=get_language())

    endpoint = chat_endpoint.worker_chat_endpoint
    # The local OpenAI-compatible endpoint expects this as a top-level
    # chat-completions body field, which ChatOpenAI exposes via extra_body.
    extra_body: dict[str, object] = {}
    if config.reasoning_format is not None:
        extra_body["reasoning_format"] = config.reasoning_format
    if config.thinking_type is not None:
        if config.thinking_type not in {"enabled", "disabled"}:
            raise ValueError("LLM_THINKING_TYPE must be enabled or disabled")
        extra_body["thinking"] = {"type": config.thinking_type}
    if config.reasoning_effort is not None:
        extra_body["reasoning_effort"] = config.reasoning_effort
    llm = ChatOpenAI(temperature=config.temperature, model=endpoint.model if endpoint else config.model,
                    extra_body=extra_body or None, **chat_endpoint.client_options())
    rfc_search = make_rfc_search(retriever)
    selected_read_files = None if read_files is None else tuple(read_files)
    selected_write_files = None if write_files is None else tuple(write_files)
    selected_write_roots = None if write_roots is None else tuple(write_roots)
    available_tools = [rfc_search] + get_tools(
        get_protocol_name(),
        read_files=selected_read_files,
        write_files=selected_write_files,
        write_roots=selected_write_roots,
        mutator_build=mutator_build,
    )
    if tool_names is None:
        selected_tools = available_tools
    else:
        selected_tools = [tool for tool in available_tools if tool.name in tool_names]
        missing = set(tool_names).difference(tool.name for tool in selected_tools)
        if missing:
            raise ValueError(f"Unknown agent tools: {', '.join(sorted(missing))}")

    memory = MemorySaver()

    create_agent = cast(Callable[..., object], getattr(_langchain_agents, "create_agent"))
    return cast(AgentGraph, create_agent(
        model=llm,
        tools=selected_tools,
        checkpointer=memory,
        middleware=[_LanguageMiddleware(config.language)],
        system_prompt=join_prompt_sections(config.system_prompt, language_instructions(config.language))
    ))
