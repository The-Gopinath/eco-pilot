import argparse
import logging
import queue
import sys

from pyenergyplus.api import EnergyPlusAPI

from config import (
    ACTUATORS,
    TOPIC_ERRORS,
    TOPIC_SENSORS_RAW,
    TOPIC_ACTIONS_COMMITTED,
    ZONE_VARIABLES,
)
from event_bus import EventBus
from logger_store import log_event

log = logging.getLogger("energyplus_runner")


class EnergyPlusRunner:
    def __init__(self, idf_path: str, epw_path: str, output_dir: str, run_label: str, bus: EventBus):
        self.idf_path = idf_path
        self.epw_path = epw_path
        self.output_dir = output_dir
        self.run_label = run_label
        self.bus = bus

        self.api = EnergyPlusAPI()
        self.exchange = self.api.exchange
        self.var_handles: dict[str, int] = {}
        self.actuator_handles: dict[str, int] = {}
        self.handles_initialized = False

        self.pending_actions: "queue.Queue[dict]" = queue.Queue()
        self.bus.subscribe(TOPIC_ACTIONS_COMMITTED, self._on_committed_action)

    def _on_committed_action(self, payload: dict):
        # Called on the MQTT thread — just enqueue, never touch EnergyPlus handles here.
        self.pending_actions.put(payload)

    def _init_handles(self, state):
        for short_name, (var_name, key) in ZONE_VARIABLES.items():
            handle = self.exchange.get_variable_handle(state, var_name, key)
            if handle == -1:
                log.error("Variable handle not found: %s / %s — check config.py ZONE_VARIABLES", var_name, key)
            self.var_handles[short_name] = handle

        for short_name, (comp_type, ctrl_type, key) in ACTUATORS.items():
            handle = self.exchange.get_actuator_handle(state, comp_type, ctrl_type, key)
            if handle == -1:
                log.error("Actuator handle not found: %s / %s / %s — check config.py ACTUATORS", comp_type, ctrl_type, key)
            self.actuator_handles[short_name] = handle
        self.handles_initialized = True

    def _on_end_of_zone_timestep(self, state):
        try:
            if not self.exchange.api_data_fully_ready(state):
                return
            if not self.handles_initialized:
                self._init_handles(state)

            # 1. Read sensors, publish raw event
            sim_time = f"{self.exchange.day_of_month(state)}/{self.exchange.month(state)} {self.exchange.hour(state)}:{int(self.exchange.minutes(state))}"
            reading = {"sim_time": sim_time, "hour_of_day": self.exchange.hour(state)}
            for short_name, handle in self.var_handles.items():
                reading[short_name] = self.exchange.get_variable_value(state, handle) if handle != -1 else None

            self.bus.publish(TOPIC_SENSORS_RAW, reading)
            log_event(self.run_label, TOPIC_SENSORS_RAW, reading)

            # TODO: idf snapshot — if your rubric requires literal modified-IDF files
            # (deliverable #2) rather than the live actuator log in run_log.sqlite,
            # periodically write out the current actuator/schedule state via eppy here.

            # 2. Drain any committed actuator writes queued since the last timestep
            while not self.pending_actions.empty():
                action = self.pending_actions.get_nowait()
                actuator_name = action.get("actuator")
                value = action.get("value")
                handle = self.actuator_handles.get(actuator_name)
                if handle is None or handle == -1:
                    log.warning("Unknown/invalid actuator in committed action: %s", actuator_name)
                    continue
                self.exchange.set_actuator_value(state, handle, value)
                log_event(self.run_label, TOPIC_ACTIONS_COMMITTED, action)

        except Exception as e:
            # Never let an exception escape into EnergyPlus's C callback boundary.
            err = {"stage": "end_of_zone_timestep", "error": str(e)}
            log.exception("Callback error")
            self.bus.publish(TOPIC_ERRORS, err)
            log_event(self.run_label, TOPIC_ERRORS, err)

    def run(self):
        state = self.api.state_manager.new_state()
        for var_name, key in ZONE_VARIABLES.values():
            self.api.exchange.request_variable(state, var_name, key)
        self.api.runtime.callback_end_zone_timestep_after_zone_reporting(state, self._on_end_of_zone_timestep)
        args = [
            "-w", self.epw_path,
            "-d", self.output_dir,
            "-r",
            self.idf_path,
        ]
        exit_code = self.api.runtime.run_energyplus(state, args)
        self.api.state_manager.delete_state(state)
        if exit_code != 0:
            log.error("EnergyPlus exited with code %s — check output_dir/eplusout.err", exit_code)
        return exit_code


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--idf", required=True)
    parser.add_argument("--epw", required=True)
    parser.add_argument("--out", default="eplus_out")
    parser.add_argument("--run-label", default="ai_driven")
    args = parser.parse_args()

    bus = EventBus(client_id=f"eplus_runner_{args.run_label}")
    bus.connect()
    runner = EnergyPlusRunner(args.idf, args.epw, args.out, args.run_label, bus)
    exit_code = runner.run()
    bus.stop()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
