import argparse
import logging
import threading
import time

from aggregator import StateAggregator
from config import ACTUATORS, FALLBACK_HEATING_SETPOINT_C
from energyplus_runner import EnergyPlusRunner
from event_bus import EventBus
from llm_agent import start_agent_thread
from logger_store import init_db
from safety_validator import SafetyValidator

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("main")


def fallback_watchdog(validator: SafetyValidator, stop_event: threading.Event):
    """Runs on its own thread, periodically ensuring every actuator has received a
    committed action recently — see SafetyValidator.fallback_check for why this matters."""
    while not stop_event.is_set():
        for actuator in ACTUATORS:
            validator.fallback_check(actuator, FALLBACK_HEATING_SETPOINT_C)
        time.sleep(30)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--idf", required=True)
    parser.add_argument("--epw", required=True)
    parser.add_argument("--out", default="eplus_out_ai")
    parser.add_argument("--run-label", default="ai_driven")
    args = parser.parse_args()

    init_db()

    # Each component gets its own MQTT client connection (paho-mqtt clients are not
    # thread-safe to share); they all talk to the same broker/topics.
    main_bus = EventBus(client_id="main_orchestrator")
    main_bus.connect()

    aggregator = StateAggregator(main_bus, args.run_label)
    validator = SafetyValidator(main_bus, args.run_label)
    start_agent_thread(args.run_label)  # spins up its own bus + MCP subprocess internally

    stop_event = threading.Event()
    threading.Thread(target=fallback_watchdog, args=(validator, stop_event), daemon=True).start()

    eplus_bus = EventBus(client_id="eplus_runner")
    eplus_bus.connect()
    runner = EnergyPlusRunner(args.idf, args.epw, args.out, args.run_label, eplus_bus)

    log.info("Starting closed-loop simulation (run_label=%s)...", args.run_label)
    exit_code = runner.run()  # blocks until simulation completes

    stop_event.set()
    eplus_bus.stop()
    main_bus.stop()
    log.info("Simulation finished with exit code %s", exit_code)


if __name__ == "__main__":
    main()
