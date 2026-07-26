import logging
import time

from config import (
    MAX_SETPOINT_STEP_C,
    TOPIC_ACTIONS_COMMITTED,
    TOPIC_ACTIONS_PROPOSED,
    TOPIC_ERRORS,
    ZONE_TEMP_MAX_C,
    ZONE_TEMP_MIN_C,
)
from event_bus import EventBus
from logger_store import last_committed_action, log_event

log = logging.getLogger("safety_validator")


class SafetyValidator:
    def __init__(self, bus: EventBus, run_label: str):
        self.bus = bus
        self.run_label = run_label
        self.last_llm_action_at: dict[str, float] = {}
        self.bus.subscribe(TOPIC_ACTIONS_PROPOSED, self._on_proposed)

    def _reject(self, proposal: dict, reason: str):
        event = {**proposal, "status": "rejected", "reason": reason}
        log.warning("Rejected proposal for %s: %s", proposal.get("actuator"), reason)
        self.bus.publish(TOPIC_ERRORS, event)
        log_event(self.run_label, TOPIC_ERRORS, event)

    def _on_proposed(self, proposal: dict):
        actuator = proposal.get("actuator")
        value = proposal.get("value")

        if actuator is None or value is None:
            self._reject(proposal, "missing actuator or value")
            return
        try:
            value = float(value)
        except (TypeError, ValueError):
            self._reject(proposal, "value not numeric")
            return

        # Hard comfort/safety bounds — enforced regardless of what the LLM asked for.
        if not (ZONE_TEMP_MIN_C <= value <= ZONE_TEMP_MAX_C):
            self._reject(proposal, f"value {value} outside safe range "
                                    f"[{ZONE_TEMP_MIN_C}, {ZONE_TEMP_MAX_C}]")
            return

        # Rate limiting — prevent oscillation / instability from a single overcorrection.
        prior = last_committed_action(actuator)
        if prior is not None:
            step = abs(value - prior["value"])
            if step > MAX_SETPOINT_STEP_C:
                self._reject(proposal, f"step {step:.2f}C exceeds max allowed "
                                        f"{MAX_SETPOINT_STEP_C}C")
                return

        committed = {
            "actuator": actuator,
            "value": value,
            "rationale": proposal.get("rationale", ""),
            "committed_at": time.time(),
        }
        self.bus.publish(TOPIC_ACTIONS_COMMITTED, committed)
        log_event(self.run_label, TOPIC_ACTIONS_COMMITTED, committed)
        self.last_llm_action_at[actuator] = time.time()

    def fallback_check(self, actuator: str, fallback_value: float, max_silence_s: float = 120.0):
        """Call periodically (see main.py). If the LLM hasn't produced any committed
        action for `actuator` within max_silence_s (timeout, crash, or repeated
        rejection), inject a safe static setpoint so the simulation is never left
        without valid control input."""
        last = self.last_llm_action_at.get(actuator, 0)
        if time.time() - last > max_silence_s:
            committed = {
                "actuator": actuator, "value": fallback_value,
                "rationale": "rule-based fallback: no valid AI action recently",
                "committed_at": time.time(),
            }
            log.info("Applying rule-based fallback for %s", actuator)
            self.bus.publish(TOPIC_ACTIONS_COMMITTED, committed)
            log_event(self.run_label, TOPIC_ACTIONS_COMMITTED, committed)
            self.last_llm_action_at[actuator] = time.time()
