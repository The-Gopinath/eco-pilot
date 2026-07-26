"""
Runs the identical IDF with EnergyPlus's own built-in schedules/thermostats only —
no MQTT-driven actuator overrides, no LLM in the loop. Logs sensor readings under
run_label="baseline" into the same SQLite log used by the AI-driven run, so the
dashboard can plot both series side by side.

This intentionally reuses EnergyPlusRunner's sensor-publishing path but never
receives any actions/committed events (nothing publishes to that topic in this
script), so the pending_actions queue stays empty and EnergyPlus's native schedules
drive the building exactly as they would with no AI attached.
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from energyplus_runner import EnergyPlusRunner  # noqa: E402
from event_bus import EventBus  # noqa: E402
from logger_store import init_db  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("run_baseline")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--idf", required=True)
    parser.add_argument("--epw", required=True)
    parser.add_argument("--out", default="eplus_out_baseline")
    args = parser.parse_args()

    init_db()
    bus = EventBus(client_id="baseline_runner")
    bus.connect()

    runner = EnergyPlusRunner(args.idf, args.epw, args.out, run_label="baseline", bus=bus)
    log.info("Starting baseline (no-AI) simulation...")
    exit_code = runner.run()
    bus.stop()
    log.info("Baseline finished with exit code %s", exit_code)


if __name__ == "__main__":
    main()