import asyncio
import json
import logging
import os
import threading

import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from config import (
    LLM_TIMEOUT_SECONDS,
    MAX_AGENT_TOOL_CALLS,
    OLLAMA_MODEL,
    TOPIC_ERRORS,
    TOPIC_STATE_SUMMARY,
)
from event_bus import EventBus
from logger_store import log_event

log = logging.getLogger("llm_agent")

SYSTEM_PROMPT = """You are an autonomous building energy optimization agent controlling \
a real-time EnergyPlus simulation. On each turn you receive a state summary event. Your \
job: keep occupants within comfort bounds (PMV between -0.5 and 0.5, zone temperature \
20-26C) while minimizing electricity consumption, weighted toward periods of high grid \
carbon intensity.

Always call get_zone_state first if you have not already seen the latest summary. Use \
get_energy_consumption to check recent trends before making a change. Use \
list_available_ecms to see which actuators and ranges you may control. If you want to \
change a setpoint, call propose_setpoint with a clear rationale — do not just describe \
what you would do, actually call the tool. If the current state is already within \
target and no change is warranted, say so briefly and make no tool call. Keep your \
reasoning concise; you are not writing a report."""


def _mcp_tool_to_ollama_schema(tool) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.inputSchema,
        },
    }


class LLMAgent:
    def __init__(self, bus: EventBus, run_label: str, loop: asyncio.AbstractEventLoop):
        self.bus = bus
        self.run_label = run_label
        self.loop = loop
        self.queue: asyncio.Queue = asyncio.Queue()
        self.bus.subscribe(TOPIC_STATE_SUMMARY, self._on_summary_threadsafe)

    def _on_summary_threadsafe(self, summary: dict):
        # Called on the MQTT thread; hand off into the asyncio world safely.
        self.loop.call_soon_threadsafe(self.queue.put_nowait, summary)

    async def run_forever(self):
        env = os.environ.copy()
        env["RUN_LABEL"] = self.run_label
        server_params = StdioServerParameters(
            command="python", args=["mcp_server.py"], env=env,
        )
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools_resp = await session.list_tools()
                ollama_tools = [_mcp_tool_to_ollama_schema(t) for t in tools_resp.tools]
                log.info("MCP session ready with %d tools", len(ollama_tools))

                while True:
                    summary = await self.queue.get()
                    try:
                        await asyncio.wait_for(
                            self._reasoning_cycle(session, ollama_tools, summary),
                            timeout=LLM_TIMEOUT_SECONDS,
                        )
                    except asyncio.TimeoutError:
                        err = {"stage": "llm_reasoning", "error": "timeout",
                               "sim_time": summary.get("sim_time")}
                        log.warning("Reasoning cycle timed out for %s", summary.get("sim_time"))
                        self.bus.publish(TOPIC_ERRORS, err)
                        log_event(self.run_label, TOPIC_ERRORS, err)
                    except Exception as e:
                        err = {"stage": "llm_reasoning", "error": str(e),
                               "sim_time": summary.get("sim_time")}
                        log.exception("Reasoning cycle failed")
                        self.bus.publish(TOPIC_ERRORS, err)
                        log_event(self.run_label, TOPIC_ERRORS, err)

    async def _reasoning_cycle(self, session: ClientSession, ollama_tools: list, summary: dict):
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"New state summary:\n{json.dumps(summary)}"},
        ]

        for _ in range(MAX_AGENT_TOOL_CALLS):
            response = await asyncio.to_thread(
                ollama.chat, model=OLLAMA_MODEL, messages=messages, tools=ollama_tools,
            )
            msg = response["message"]
            messages.append(msg)

            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                log.info("Agent concluded: %s", msg.get("content", "")[:200])
                return

            for call in tool_calls:
                fn_name = call["function"]["name"]
                fn_args = call["function"]["arguments"]
                if isinstance(fn_args, str):
                    fn_args = json.loads(fn_args)
                result = await session.call_tool(fn_name, fn_args)
                result_text = "".join(c.text for c in result.content if hasattr(c, "text"))
                messages.append({"role": "tool", "content": result_text, "name": fn_name})

        log.warning("Hit MAX_AGENT_TOOL_CALLS without the model concluding — ending cycle")


def start_agent_thread(run_label: str) -> EventBus:
    """Runs the asyncio agent loop on a dedicated background thread so the main
    process (see main.py) can stay synchronous."""
    bus = EventBus(client_id=f"llm_agent_{run_label}")
    bus.connect()

    def _runner():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        agent = LLMAgent(bus, run_label, loop)
        loop.run_until_complete(agent.run_forever())

    threading.Thread(target=_runner, daemon=True, name="llm-agent").start()
    return bus
