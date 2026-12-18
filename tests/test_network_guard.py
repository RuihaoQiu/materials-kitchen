"""The regression suite must never reach the network."""

import socket

import pytest
from pytest_socket import SocketBlockedError


@pytest.mark.filterwarnings("ignore:A test tried to use socket")
def test_suite_blocks_outbound_connections() -> None:
    with pytest.raises(SocketBlockedError):
        socket.create_connection(("fixture.invalid", 443))
