import threading
import time
import unittest
from unittest.mock import Mock
from helper import Coordinator


class CoordinationTests(unittest.TestCase):
    def setUp(self):
        self.host = Mock()
        self.state = Coordinator(self.host)
        self.events = []
        self.host.change.side_effect = lambda acquire: self.events.append(("host", acquire))

    def pull(self, dest, answer="ok"):
        self.state.last_poll = time.monotonic()
        def ack():
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                with self.state.cv:
                    if self.state.job:
                        self.events.append(("peer", self.state.job["action"]))
                        self.state.result = answer
                        self.state.cv.notify_all()
                        return
                time.sleep(.005)
        thread = threading.Thread(target=ack)
        thread.start()
        try:
            self.state.pull(dest)
        finally:
            thread.join()

    def test_steal_from_playing_peer(self):
        self.pull("host")
        self.assertEqual(self.events, [("peer", "release"), ("host", True)])

    def test_pull_to_peer(self):
        self.pull("peer")
        self.assertEqual(self.events, [("host", False), ("peer", "acquire")])

    def test_failed_release_blocks_acquire(self):
        with self.assertRaisesRegex(RuntimeError, "Cannot release"):
            self.pull("host", "Cannot release")
        self.host.change.assert_not_called()

    def test_offline_peer_preserves_host(self):
        with self.assertRaisesRegex(RuntimeError, "offline"):
            self.state.pull("peer")
        self.host.change.assert_not_called()

    def test_simultaneous_pulls_rejected(self):
        self.state.gate.acquire()
        with self.assertRaisesRegex(RuntimeError, "Another pull"):
            self.state.pull("host")
