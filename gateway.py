"""Gateway — LangGraph-based LLM orchestration with state graph, checkpointing, and human-in-the-loop."""

import json
import operator
from typing import Annotated, AsyncIterator, Callable, Awaitable

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from llm_client import LLMClient
from memory.manager import MemoryManager
from skills.registry import SkillRegistry
from utils.prompt_builder import PromptBuilder

ConfirmCallback = Callable[[str, list[str]], Awaitable[bool]]


class AgentState(dict):
    """LangGraph state — messages accumulated via operator.add reducer."""
    messages: Annotated[list, operator.add]


class Gateway:
    def __init__(
        self,
        config_path: str = "config.json",
        workspace_dir: str = "workspace",
        skills_dir: str = "skills",
        memory_manager: MemoryManager | None = None,
        confirm_callback: ConfirmCallback | None = None,
    ):
        with open(config_path, "r", encoding="utf-8") as f:
            self.config = json.load(f)

        self.provider_type: str = self.config["active_provider"]
        provider_config = self.config["providers"][self.provider_type]

        self.llm_client = LLMClient(provider_config, self.provider_type)
        self.prompt_builder = PromptBuilder(workspace_dir)
        self.skill_registry = SkillRegistry(skills_dir)
        self.skill_registry.scan_skills()
        self.memory_manager = memory_manager
        self.confirm_callback = confirm_callback

        self.checkpointer = MemorySaver()
        self.graph = self._build_graph()
        self.compiled = self.graph.compile(checkpointer=self.checkpointer)

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentState)

        graph.add_node("call_model", self._call_model)
        graph.add_node("execute_tools", self._execute_tools)

        graph.set_entry_point("call_model")
        graph.add_conditional_edges(
            "call_model",
            self._route_after_model,
            {"tools": "execute_tools", "__end__": END},
        )
        graph.add_edge("execute_tools", "call_model")

        return graph

    async def _call_model(self, state: AgentState) -> dict:
        """Node: build system prompt, call LLM, return assistant message."""
        user_query = ""
        for m in reversed(state["messages"]):
            if m.get("role") == "user":
                user_query = m.get("content", "")
                break

        memories = ""
        if self.memory_manager and user_query:
            memories = self.memory_manager.retrieve(user_query)

        tools_desc = self.skill_registry.get_tools_prompt()
        system_prompt = self.prompt_builder.build_system_prompt(
            tools_description=tools_desc,
            memories=memories,
        )
        tools = self.skill_registry.get_openai_tools()

        full_messages = [{"role": "system", "content": system_prompt}] + state["messages"]

        response = await self.llm_client.chat_with_tools(full_messages, tools)

        if response.tool_calls:
            tool_calls_data = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in response.tool_calls
            ]
            msg = {
                "role": "assistant",
                "content": response.content or "",
                "tool_calls": tool_calls_data,
            }
            if hasattr(response, "reasoning_content") and response.reasoning_content:
                msg["reasoning_content"] = response.reasoning_content
            return {"messages": [msg]}

        return {"messages": [{"role": "assistant", "content": response.content or ""}]}

    async def _execute_tools(self, state: AgentState) -> dict:
        """Node: execute pending tool calls, confirm high-risk operations."""
        last_msg = state["messages"][-1]
        tool_calls = last_msg.get("tool_calls", [])

        results = []
        for tc in tool_calls:
            skill_name = tc["function"]["name"]
            skill = self.skill_registry.get(skill_name)

            if skill is None:
                results.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": f"Error: 未知工具 '{skill_name}'",
                })
                continue

            if skill.manifest.needs_confirmation and self.confirm_callback:
                approved = await self.confirm_callback(
                    skill.manifest.name, skill.manifest.permissions
                )
                if not approved:
                    results.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": "用户拒绝了此操作。请告知用户操作已被取消。",
                    })
                    continue

            try:
                args = json.loads(tc["function"]["arguments"])
                result_text = await skill.execute(**args)
            except Exception as e:
                result_text = f"工具执行错误: {e}"

            results.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": result_text,
            })

        return {"messages": results}

    def _route_after_model(self, state: AgentState) -> str:
        """Conditional edge: route to tools or end."""
        last_msg = state["messages"][-1]
        if last_msg.get("tool_calls"):
            return "tools"
        return "__end__"

    async def chat(
        self, messages: list[dict], session_id: str = ""
    ) -> AsyncIterator[str]:
        """Stream a conversation turn through the graph.

        Pass only the new user message; history is managed by the checkpointer
        keyed on session_id.  Yields assistant text and tool-call indicators
        as they emerge from graph node updates.
        """
        config = {
            "configurable": {"thread_id": session_id},
            "recursion_limit": 25,
        }

        async for chunk in self.compiled.astream(
            {"messages": messages},
            config,
            stream_mode="updates",
        ):
            for _node_name, node_output in chunk.items():
                msgs = node_output.get("messages", [])
                for msg in msgs:
                    role = msg.get("role", "")
                    content = msg.get("content", "")
                    if role == "assistant":
                        if msg.get("tool_calls"):
                            names = [tc["function"]["name"] for tc in msg["tool_calls"]]
                            yield f"\n🔧 正在调用: {', '.join(names)}...\n"
                        elif content:
                            yield content

    def log_conversation(
        self, session_id: str, user_msg: str, assistant_msg: str
    ) -> None:
        """Record a conversation turn to the memory system."""
        if self.memory_manager:
            self.memory_manager.log_conversation(
                session_id, user_msg, assistant_msg
            )

    @property
    def loaded_skills(self) -> list[str]:
        return list(self.skill_registry.skills.keys())
