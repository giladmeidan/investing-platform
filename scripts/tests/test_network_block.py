import socket
import urllib.request

import pytest


def test_an_outside_address_is_refused() -> None:
    with pytest.raises(Exception, match="must not use the network"):
        urllib.request.urlopen("http://example.com", timeout=2)
    with socket.socket() as client, pytest.raises(Exception, match="must not use the network"):
        client.connect(("93.184.215.14", 80))


def test_this_computer_stays_reachable() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server, socket.socket() as client:
        client.connect(server.getsockname())
