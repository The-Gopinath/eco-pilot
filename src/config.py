"""
Central configuration for the closed-loop pipeline.

IMPORTANT: ZONE_VARIABLES and ACTUATORS must match the exact key/variable/actuator
names used inside your specific IDF. Names are case-sensitive and model-specific.
Run `models/list_available_variables.py` (see bottom of this file for the snippet)
against your IDF once to confirm the exact strings before editing these.
"""

import os
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent  # src/ -> project root

# --- MQTT event bus -------------------------------------------------------
MQTT_HOST = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", 1883))
BUILDING_ID = os.environ.get("BUILDING_ID", "bldg01")

TOPIC_SENSORS_RAW = f"building/{BUILDING_ID}/sensors/raw"
TOPIC_STATE_SUMMARY = f"building/{BUILDING_ID}/state/summary"
TOPIC_ACTIONS_PROPOSED = f"building/{BUILDING_ID}/actions/proposed"
TOPIC_ACTIONS_COMMITTED = f"building/{BUILDING_ID}/actions/committed"
TOPIC_ERRORS = f"building/{BUILDING_ID}/errors"

# --- Shared SQLite event log ------------------------------------------------
DB_PATH = os.environ.get("DB_PATH", str(_PROJECT_ROOT / "run_log.sqlite"))

# --- Aggregation / control cadence -----------------------------------------
# Number of raw EnergyPlus timesteps to buffer before publishing one state/summary
# event and triggering an LLM reasoning cycle. With a 6-timestep-per-hour IDF and
# WINDOW_SIZE=6, the LLM is consulted roughly once per simulated hour, not every tick.
WINDOW_SIZE = 6

# --- Ollama / LLM -----------------------------------------------------------
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
MAX_AGENT_TOOL_CALLS = 6          # hard cap per reasoning cycle, avoids runaway loops
LLM_TIMEOUT_SECONDS = 20          # if exceeded, safety_validator falls back to rule-based

# --- Comfort & safety bounds (hard limits, enforced regardless of LLM output) ----
PMV_MIN, PMV_MAX = -0.5, 0.5
ZONE_TEMP_MIN_C, ZONE_TEMP_MAX_C = 20.0, 26.0
MAX_SETPOINT_STEP_C = 1.5          # max change allowed per control interval, prevents oscillation

# --- Rule-based fallback setpoints (used if LLM times out / repeatedly rejected) ----
FALLBACK_HEATING_SETPOINT_C = 21.0
FALLBACK_COOLING_SETPOINT_C = 24.0

# --- IDF-specific variable / actuator mapping -------------------------------
# EDIT THESE to match your model. Keys are your own short names used throughout
# the pipeline; values are the exact EnergyPlus variable/actuator identifiers.
ZONE_VARIABLES = {
    # short_name: (E+ output variable name, E+ variable key / zone name)
    "core_zone_temp": ("Zone Mean Air Temperature", "CORE_ZN"),
    "core_zone_pmv": ("Zone Thermal Comfort Fanger Model PMV", "CORE_ZN PEOPLE"),
    "facility_electricity": ("Facility Total Electricity Demand Rate", "Whole Building"),
}

ACTUATORS = {
    # short_name: (component type, control type, actuator key / zone name)
    "core_heating_setpoint": ("Zone Temperature Control", "Heating Setpoint", "CORE_ZN"),
    "core_cooling_setpoint": ("Zone Temperature Control", "Cooling Setpoint", "CORE_ZN"),
}

# --- External signal stub ---------------------------------------------------
# In a real deployment this would call a grid-carbon-intensity API (e.g. WattTime,
# ElectricityMaps). For the hackathon PoC it returns a simple day/night approximation
# so the LLM has a non-trivial "carbon intensity" input to reason about.
def get_grid_carbon_intensity(hour_of_day: int) -> float:
    """Returns approximate gCO2/kWh. Lower at night (more renewables/less peaker use)."""
    if 0 <= hour_of_day < 6:
        return 180.0
    if 6 <= hour_of_day < 9 or 17 <= hour_of_day < 21:
        return 420.0   # morning/evening peak
    return 300.0