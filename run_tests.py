"""Run the current kitchen regression suite without network access."""
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent


def main():
    def offline(*args, **kwargs):
        raise AssertionError("Network access is forbidden in regression tests; use a fixture or mock")

    with patch.object(socket.socket, "connect", offline), patch.object(socket.socket, "connect_ex", offline), patch.object(socket, "create_connection", offline):
        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
