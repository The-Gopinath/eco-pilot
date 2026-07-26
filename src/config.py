
import os

MQTT_HOST = os.environ.get("MQTT_HOST", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", 1883))
BUILDING_ID = os.environ.get("BUILDING_ID", "bldg01")

TOPIC_SENSORS_RAW = f"building/{BUILDING_ID}/sensors/raw"
TOPIC_STATE_SUMMARY = f"building/{BUILDING_ID}/state/summary"
TOPIC_ACTIONS_PROPOSED = f"building/{BUILDING_ID}/actions/proposed"
TOPIC_ACTIONS_COMMITTED = f"building/{BUILDING_ID}/actions/committed"
TOPIC_ERRORS = f"building/{BUILDING_ID}/errors"

DB_PATH = os.environ.get("DB_PATH", "run_log.sqlite")

WINDOW_SIZE = 6

OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
MAX_AGENT_TOOL_CALLS = 6          
LLM_TIMEOUT_SECONDS = 20          

PMV_MIN, PMV_MAX = -0.5, 0.5
ZONE_TEMP_MIN_C, ZONE_TEMP_MAX_C = 20.0, 26.0
MAX_SETPOINT_STEP_C = 1.5         

FALLBACK_HEATING_SETPOINT_C = 21.0
FALLBACK_COOLING_SETPOINT_C = 24.0

ZONE_VARIABLES = {
    "core_zone_temp": ("Zone Mean Air Temperature", "CORE_ZN"),
    "core_zone_pmv": ("Zone Thermal Comfort Fanger Model PMV", "CORE_ZN PEOPLE"),
    "facility_electricity": ("Facility Total Electricity Demand Rate", "Whole Building"),
}

ACTUATORS = {
    "core_heating_setpoint": ("Zone Temperature Control", "Heating Setpoint", "CORE_ZN"),
    "core_cooling_setpoint": ("Zone Temperature Control", "Cooling Setpoint", "CORE_ZN"),
}

def get_grid_carbon_intensity(hour_of_day: int) -> float:
    """Returns approximate gCO2/kWh. Lower at night (more renewables/less peaker use)."""
    if 0 <= hour_of_day < 6:
        return 180.0
    if 6 <= hour_of_day < 9 or 17 <= hour_of_day < 21:
        return 420.0 
    return 300.0
