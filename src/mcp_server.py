import json
import logging
import sys

from mcp.server.fastmcp import FastMCP

from config import (
    ACTUATORS,
    TOPIC_ACTIONS_PROPOSED,
    TOPIC_ERRORS,
    TOPIC_STATE_SUMMARY,
)
from event_bus import EventBus
from logger_store import fetch_events

logging.basicConfig(level=logging.INFO, stream=sys.stderr)  # stdout is reserved for MCP protocol frames
log = logging.getLogger("mcp_server")

mcp = FastMCP("building-control")

_bus = EventBus(client_id="mcp_server")
_bus.connect()


def _run_label() -> str:
    import os
    return os.environ.get("RUN_LABEL", "ai_driven")


@mcp.tool()
def get_zone_state() -> str:
    """Return the most recent windowed state summary: zone temperature, PMV comfort
    index, electricity draw, and current grid carbon intensity. Call this first in
    every reasoning cycle before deciding on any setpoint change."""
    events = fetch_events(_run_label(), TOPIC_STATE_SUMMARY)
    if not events:
        return json.dumps({"error": "no state summary available yet"})
    return json.dumps(events[-1])


@mcp.tool()
def get_energy_consumption(last_n_intervals: int = 6) -> str:
    """Return electricity draw (W) for the last N control intervals, to spot trends
    before proposing a setpoint change."""
    events = fetch_events(_run_label(), TOPIC_STATE_SUMMARY)[-last_n_intervals:]
    series = [{"sim_time": e["sim_time"], "electricity_mean_w": e["electricity_mean_w"]} for e in events]
    return json.dumps(series)


@mcp.tool()
def get_recent_errors(last_n: int = 5) -> str:
    """Return the most recent pipeline errors (simulation exceptions, rejected
    proposals). Call this if a previous action of yours appears not to have taken
    effect, before proposing another change."""
    events = fetch_events(_run_label(), TOPIC_ERRORS)[-last_n:]
    return json.dumps(events)


@mcp.tool()
def list_available_ecms() -> str:
    """List the energy conservation measures (actuators) this agent is allowed to
    control, with their valid setpoint ranges in degrees C."""
    from config import ZONE_TEMP_MIN_C, ZONE_TEMP_MAX_C
    ecms = [
        {"actuator": name, "component": comp, "control": ctrl, "zone": key,
         "valid_range_c": [ZONE_TEMP_MIN_C, ZONE_TEMP_MAX_C]}
        for name, (comp, ctrl, key) in ACTUATORS.items()
    ]
    return json.dumps(ecms)


@mcp.tool()
def propose_setpoint(actuator: str, value_c: float, rationale: str) -> str:
    """Propose a new setpoint for a given actuator (see list_available_ecms for valid
    actuator names). This does NOT directly change the simulation — it publishes a
    proposal that the safety validator will bounds-check, rate-limit, and either
    commit or reject. Always include a short rationale referencing the current state."""
    if actuator not in ACTUATORS:
        return json.dumps({"status": "rejected", "reason": f"unknown actuator '{actuator}'"})

    proposal = {"actuator": actuator, "value": value_c, "rationale": rationale}
    _bus.publish(TOPIC_ACTIONS_PROPOSED, proposal)
    return json.dumps({"status": "submitted", "proposal": proposal})


if __name__ == "__main__":
    mcp.run(transport="stdio")
