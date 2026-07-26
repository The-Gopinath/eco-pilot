import json
import logging
import threading
import time
from typing import Callable

import paho.mqtt.client as mqtt

from config import MQTT_HOST, MQTT_PORT

log = logging.getLogger("event_bus")


class EventBus:
    def __init__(self, client_id: str):
        self.client = mqtt.Client(client_id=client_id, callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self._subscriptions: dict[str, Callable] = {}
        self.client.on_message = self._on_message
        self._connected = threading.Event()

    def connect(self, retries: int = 10, backoff_s: float = 2.0):
        for attempt in range(retries):
            try:
                self.client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
                self.client.loop_start()
                if self._connected.wait(timeout=5):
                    return
            except (ConnectionRefusedError, OSError) as e:
                log.warning("MQTT connect attempt %d/%d failed: %s", attempt + 1, retries, e)
                time.sleep(backoff_s)
        raise ConnectionError(f"Could not connect to MQTT broker at {MQTT_HOST}:{MQTT_PORT}")

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        log.info("Connected to MQTT broker (reason=%s)", reason_code)
        self._connected.set()
        for topic in self._subscriptions:
            client.subscribe(topic, qos=1)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None):
        log.warning("Disconnected from MQTT broker (reason=%s), paho will auto-reconnect", reason_code)
        self._connected.clear()

    def _on_message(self, client, userdata, msg):
        callback = self._subscriptions.get(msg.topic)
        if callback is None:
            return
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            log.error("Malformed payload on %s: %s", msg.topic, e)
            return
        try:
            callback(payload)
        except Exception:
            # A single bad message must never kill the subscriber's callback loop.
            log.exception("Subscriber callback raised for topic %s", msg.topic)

    def publish(self, topic: str, payload: dict, qos: int = 1):
        try:
            self.client.publish(topic, json.dumps(payload), qos=qos)
        except Exception:
            log.exception("Publish failed for topic %s", topic)

    def subscribe(self, topic: str, callback: Callable[[dict], None]):
        self._subscriptions[topic] = callback
        if self._connected.is_set():
            self.client.subscribe(topic, qos=1)

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()
