"""Tests du client SSE du dashboard (analyse du flux et marqueurs), sans reseau.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests
from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard import live_client  # noqa: E402

SAMPLE = [
    "retry: 2000", "",
    "event: hello", 'data: {"last_anomaly_id": 7, "last_run_id": 3}', "",
    ": ping", "",
    "event: anomaly", 'data: {"id": 8, "severity": "CRITICAL"}', "",
    "event: agent_run", 'data: {"id": 4, "agent_status": "RUNNING"}', "",
    "event: agent_run", 'data: {"id": 4, "agent_status": "OK"}', "",
]


class LiveClientTests(SimpleTestCase):
    def test_parser_returns_events_and_ignores_comments(self):
        events = list(live_client.parse_sse_lines(SAMPLE))
        self.assertEqual([name for name, _ in events], ["hello", "anomaly", "agent_run", "agent_run"])
        self.assertEqual(events[1][1]["severity"], "CRITICAL")

    def test_state_follows_events(self):
        state = live_client.new_state()
        for name, data in live_client.parse_sse_lines(SAMPLE[:13]):
            live_client.apply_event(state, name, data)
        self.assertEqual(state["since_anomaly"], 8)
        self.assertEqual(state["since_run"], 4)
        self.assertEqual(state["pending"], [4])          # execution encore RUNNING
        for name, data in live_client.parse_sse_lines(SAMPLE[13:]):
            live_client.apply_event(state, name, data)
        self.assertEqual(state["pending"], [])           # terminee

    def test_hello_does_not_overwrite_existing_markers(self):
        state = {"since_anomaly": 20, "since_run": 9, "pending": []}
        live_client.apply_event(state, "hello", {"last_anomaly_id": 30, "last_run_id": 12})
        self.assertEqual((state["since_anomaly"], state["since_run"]), (20, 9))

    def _response(self, status=200, lines=()):
        response = MagicMock()
        response.status_code = status
        response.iter_lines.return_value = iter(lines)
        response.__enter__.return_value = response
        return response

    def test_fetch_sends_markers_and_token(self):
        state = {"since_anomaly": 5, "since_run": 2, "pending": [2]}
        with patch("dashboard.live_client.requests.get", return_value=self._response(lines=SAMPLE)) as get:
            events = live_client.fetch_events("TOKEN", state, seconds=1.0, base_url="http://x")
        _, kwargs = get.call_args
        self.assertEqual(kwargs["params"]["since_anomaly"], 5)
        self.assertEqual(kwargs["params"]["pending"], "2")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer TOKEN")
        self.assertEqual(len(events), 4)
        self.assertEqual(state["since_anomaly"], 8)

    def test_401_raises_auth_error(self):
        with patch("dashboard.live_client.requests.get", return_value=self._response(status=401)):
            with self.assertRaises(live_client.LiveAuthError):
                live_client.fetch_events("OLD", live_client.new_state(), base_url="http://x")

    def test_network_failure_raises_live_error(self):
        with patch("dashboard.live_client.requests.get", side_effect=requests.ConnectionError("down")):
            with self.assertRaises(live_client.LiveError):
                live_client.fetch_events("T", live_client.new_state(), base_url="http://x")
