import logging
import statistics

from config import (
    BUILDING_ID,
    TOPIC_SENSORS_RAW,
    TOPIC_STATE_SUMMARY,
    WINDOW_SIZE,
    get_grid_carbon_intensity,
)
from event_bus import EventBus
from logger_store import log_event

log = logging.getLogger("aggregator")


class StateAggregator:
    def __init__(self, bus: EventBus, run_label: str):
        self.bus = bus
        self.run_label = run_label
        self.window: list[dict] = []
        self.bus.subscribe(TOPIC_SENSORS_RAW, self._on_reading)

    def _on_reading(self, reading: dict):
        self.window.append(reading)
        if len(self.window) < WINDOW_SIZE:
            return
        summary = self._summarize(self.window)
        self.bus.publish(TOPIC_STATE_SUMMARY, summary)
        log_event(self.run_label, TOPIC_STATE_SUMMARY, summary)
        self.window = []

    def _summarize(self, window: list[dict]) -> dict:
        def series(key):
            vals = [w[key] for w in window if w.get(key) is not None]
            return vals or [0.0]

        temps = series("core_zone_temp")
        pmvs = series("core_zone_pmv")
        elec = series("facility_electricity")
        hour = window[-1].get("hour_of_day", 12)

        return {
            "building_id": BUILDING_ID,
            "sim_time": window[-1].get("sim_time"),
            "hour_of_day": hour,
            "zone_temp_mean_c": round(statistics.mean(temps), 2),
            "zone_temp_min_c": round(min(temps), 2),
            "zone_temp_max_c": round(max(temps), 2),
            "pmv_mean": round(statistics.mean(pmvs), 3),
            "pmv_max_abs": round(max(abs(p) for p in pmvs), 3),
            "electricity_mean_w": round(statistics.mean(elec), 1),
            "electricity_total_wh": round(sum(elec) / len(elec) * len(window), 1),
            "grid_carbon_intensity_gco2_kwh": get_grid_carbon_intensity(int(hour)),
            "window_size": len(window),
        }
