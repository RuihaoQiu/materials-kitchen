"""The canonical runner prevents accidental network use."""
import contextlib
import io
import socket
import unittest
from unittest.mock import patch

import run_tests


class RunnerTests(unittest.TestCase):
    def test_network_is_blocked_and_test_failure_is_propagated(self):
        class NetworkAttempt(unittest.TestCase):
            def runTest(self):
                socket.create_connection(("fixture.invalid", 443))
        suite = unittest.TestSuite([NetworkAttempt()])
        with patch.object(unittest.defaultTestLoader, "discover", return_value=suite), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run_tests.main(), 1)
