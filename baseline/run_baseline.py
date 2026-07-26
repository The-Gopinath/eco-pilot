import argparse
import logging
import sys

sys.path.insert(0, "../src")  # allow running this script directly from baseline/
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
