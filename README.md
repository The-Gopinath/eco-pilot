This is not just AI built app. This was built with event driven architecture and we call llm only when the specific threshold is reached, thus saving the tokens, Making huge token optimization. LLm is also used to respond with output execution plan.


Event-driven Physical AI proof-of-concept. EnergyPlus streams sensor telemetry over
MQTT, a state aggregator windows it into control-interval summaries, a local LLM agent
reasons over those summaries and calls MCP tools to inspect state and propose setpoints,
a safety validator bounds-checks every proposal, and committed actions are injected back
into the running EnergyPlus simulation.

## Architecture

```
EnergyPlus  --sensors/raw-->  MQTT bus  --window-->  Aggregator  --state/summary-->
LLM agent (MCP client)  --tool calls-->  MCP server  --actions/proposed-->
Safety validator  --actions/committed-->  EnergyPlus actuators
                                        \--errors--> logged, triggers rule-based fallback
```

See `docs/architecture.md` for the full write-up (deliverable #4).

## Requirements

- Python 3.10+
- EnergyPlus 9.5+ installed locally, with its `pyenergyplus` package on your `PYTHONPATH`
  (EnergyPlus ships this in its install directory, e.g. `/usr/local/EnergyPlus-23-2-0`)
- A local MQTT broker (e.g. `mosquitto` — `brew install mosquitto` / `apt install mosquitto`)
- [Ollama](https://ollama.com) running locally with a tool-calling model pulled, e.g.
  `ollama pull qwen2.5:7b`
- An EnergyPlus building model (`.idf`) — drop your baseline file in `models/baseline.idf`.
  DOE reference small-office or medium-office models work well as a starting point.

```bash
pip install -r requirements.txt
```

## Running

Terminal 1 — start the MQTT broker (skip if already running as a service):
```bash
mosquitto -p 1883
```

Terminal 2 — start Ollama (skip if already running):
```bash
ollama serve
```

Terminal 3 — run the baseline (rule-based schedule, no AI) for comparison:
```bash
python baseline/run_baseline.py --idf models/baseline.idf --epw models/weather.epw
```

Terminal 4 — run the AI-driven closed loop:
```bash
python src/main.py --idf models/baseline.idf --epw models/weather.epw
```

Terminal 5 — view the savings dashboard:
```bash
streamlit run dashboard/dashboard.py
```

## Configuration

All tunables (MQTT host, control interval, comfort bounds, rate limits, model name) live
in `src/config.py`. **You must edit `ZONE_VARIABLES` and `ACTUATORS` in `config.py`** to
match the zone/actuator names in your specific IDF — EnergyPlus variable and actuator
names are model-specific and cannot be hardcoded generically.

## Project layout

```
src/
  config.py            tunables + IDF variable/actuator name mapping
  event_bus.py          MQTT pub/sub wrapper (JSON payloads)
  logger_store.py        SQLite event log, shared by every component + the dashboard
  energyplus_runner.py    EnergyPlus API wrapper: publishes sensors, applies committed actions
  aggregator.py           windows raw sensor events into state/summary events
  mcp_server.py            MCP server exposing read + actuation tools to the LLM
  llm_agent.py              MCP client + Ollama agent loop, subscribes to state/summary
  safety_validator.py       bounds-checks and rate-limits every proposed action
  main.py                   orchestrates all of the above as one process
baseline/
  run_baseline.py            same IDF, static schedules only, for comparison
dashboard/
  dashboard.py                 Streamlit savings + comfort dashboard
docs/
  architecture.md               system architecture document (deliverable #4)
models/
  baseline.idf, weather.epw        
```

Thanks for visiting
