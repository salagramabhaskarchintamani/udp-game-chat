"""Pytest suite for the connectionless UDP Game & Chat Relay."""

from __future__ import annotations

import json
import socket
import time
from typing import Any, Iterator

import pytest

from udp_server import UDPGameServer


def _send_raw(sock: socket.socket, addr: tuple[str, int], payload: bytes) -> None:
    sock.sendto(payload, addr)


def _send_json(sock: socket.socket, addr: tuple[str, int], obj: Any) -> None:
    sock.sendto(json.dumps(obj).encode("utf-8"), addr)


def _recv_json(sock: socket.socket, timeout: float = 1.5) -> dict[str, Any]:
    sock.settimeout(timeout)
    data, _ = sock.recvfrom(4096)
    return json.loads(data.decode("utf-8"))


@pytest.fixture
def udp_server() -> Iterator[UDPGameServer]:
    server = UDPGameServer(host="127.0.0.1", port=0, client_timeout=60.0, prune_interval=0.2, logger=None)
    server.start_background()
    try:
        yield server
    finally:
        server.stop()


def _make_socket(pool: list[socket.socket]) -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(1.5)
    pool.append(s)
    return s


def test_join_and_chat_broadcast(udp_server: UDPGameServer) -> None:
    sockets: list[socket.socket] = []
    try:
        alice = _make_socket(sockets)
        bob = _make_socket(sockets)

        _send_json(alice, udp_server.address, {"type": "join", "name": "Alice"})
        join_a = _recv_json(alice)
        assert join_a["type"] == "system"
        assert "Alice" in join_a["text"]
        assert join_a["active"] == 1

        _send_json(bob, udp_server.address, {"type": "join", "name": "Bob"})
        join_b_for_alice = _recv_json(alice)
        join_b_for_bob = _recv_json(bob)
        assert join_b_for_alice["active"] == 2
        assert join_b_for_bob["active"] == 2

        _send_json(alice, udp_server.address, {"type": "chat", "text": "Hello UDP!"})
        msg_a = _recv_json(alice)
        msg_b = _recv_json(bob)
        assert msg_a == {"type": "chat", "name": "Alice", "text": "Hello UDP!"}
        assert msg_b == {"type": "chat", "name": "Alice", "text": "Hello UDP!"}
    finally:
        for s in sockets:
            s.close()


def test_move_coordinates_and_state_sync(udp_server: UDPGameServer) -> None:
    sockets: list[socket.socket] = []
    try:
        alice = _make_socket(sockets)
        bob = _make_socket(sockets)

        _send_json(alice, udp_server.address, {"type": "join", "name": "Alice"})
        _recv_json(alice)
        _send_json(bob, udp_server.address, {"type": "join", "name": "Bob"})
        _recv_json(alice)
        _recv_json(bob)

        _send_json(alice, udp_server.address, {"type": "move", "dx": 3, "dy": -2})
        state_a = _recv_json(alice)
        state_b = _recv_json(bob)

        assert state_a["type"] == "state"
        assert state_a["name"] == "Alice"
        assert (state_a["x"], state_a["y"]) == (3, -2)
        assert state_a["players"]["Alice"] == [3, -2]
        assert state_a["players"]["Bob"] == [0, 0]
        assert state_b == state_a
        assert udp_server.get_snapshot()["Alice"] == (3, -2)
    finally:
        for s in sockets:
            s.close()


def test_ping_pong_echo_and_timestamp(udp_server: UDPGameServer) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        _send_json(sock, udp_server.address, {"type": "join", "name": "Alice"})
        _recv_json(sock)

        sent_ts = time.perf_counter()
        _send_json(sock, udp_server.address, {"type": "ping", "seq": 42, "ts": sent_ts})
        pong = _recv_json(sock)
        assert pong["type"] == "pong"
        assert pong["seq"] == 42
        assert pong["ts"] == pytest.approx(sent_ts)
    finally:
        sock.close()


def test_error_handling(udp_server: UDPGameServer) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # 1. Malformed JSON
        _send_raw(sock, udp_server.address, b"{bad json")
        err = _recv_json(sock)
        assert err["type"] == "error"
        assert err["code"] == "invalid_json"

        # 2. Non-dict JSON payload
        _send_json(sock, udp_server.address, ["not", "a", "dict"])
        err = _recv_json(sock)
        assert err["type"] == "error"
        assert err["code"] == "invalid_payload"

        # 3. Action before join
        _send_json(sock, udp_server.address, {"type": "move", "dx": 1, "dy": 0})
        err = _recv_json(sock)
        assert err["type"] == "error"
        assert err["code"] == "not_joined"

        _send_json(sock, udp_server.address, {"type": "chat", "text": "hi"})
        err = _recv_json(sock)
        assert err["type"] == "error"
        assert err["code"] == "not_joined"

        # 4. Unknown message type
        _send_json(sock, udp_server.address, {"type": "teleport"})
        err = _recv_json(sock)
        assert err["type"] == "error"
        assert err["code"] == "unknown_type"

        # 5. Non-integer dx/dy (including string, float, and bool)
        _send_json(sock, udp_server.address, {"type": "join", "name": "Alice"})
        _recv_json(sock)
        for bad_move in [
            {"type": "move", "dx": "1", "dy": 0},
            {"type": "move", "dx": 1.5, "dy": 0},
            {"type": "move", "dx": True, "dy": 0},
        ]:
            _send_json(sock, udp_server.address, bad_move)
            err = _recv_json(sock)
            assert err["type"] == "error"
            assert err["code"] == "invalid_move"
    finally:
        sock.close()


def test_leave_removal_and_broadcast(udp_server: UDPGameServer) -> None:
    sockets: list[socket.socket] = []
    try:
        alice = _make_socket(sockets)
        bob = _make_socket(sockets)

        _send_json(alice, udp_server.address, {"type": "join", "name": "Alice"})
        _recv_json(alice)
        _send_json(bob, udp_server.address, {"type": "join", "name": "Bob"})
        _recv_json(alice)
        _recv_json(bob)

        _send_json(alice, udp_server.address, {"type": "leave"})
        notice = _recv_json(bob)
        assert notice["type"] == "system"
        assert "Alice" in notice["text"]
        assert notice["active"] == 1
        assert udp_server.active_count == 1
        assert "Alice" not in udp_server.get_snapshot()
    finally:
        for s in sockets:
            s.close()


def test_stale_client_timeout_pruning() -> None:
    server = UDPGameServer(
        host="127.0.0.1",
        port=0,
        client_timeout=0.2,
        prune_interval=0.05,
        logger=None,
    )
    server.start_background()
    alice = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    bob = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        _send_json(alice, server.address, {"type": "join", "name": "Alice"})
        _recv_json(alice)
        _send_json(bob, server.address, {"type": "join", "name": "Bob"})
        _recv_json(alice)
        _recv_json(bob)

        # Keep Bob alive with pings while Alice goes silent past 0.2s timeout.
        deadline = time.monotonic() + 0.35
        timeout_notice: dict[str, Any] | None = None
        while time.monotonic() < deadline:
            _send_json(bob, server.address, {"type": "ping", "seq": 1, "ts": time.perf_counter()})
            time.sleep(0.06)
            bob.settimeout(0.1)
            while True:
                try:
                    msg = _recv_json(bob, timeout=0.05)
                    if msg.get("type") == "system" and "Alice" in msg.get("text", ""):
                        timeout_notice = msg
                        break
                except TimeoutError:
                    break
            if timeout_notice is not None:
                break

        assert timeout_notice is not None
        assert timeout_notice["active"] == 1
        assert server.active_count == 1
        assert "Alice" not in server.get_snapshot()
        assert "Bob" in server.get_snapshot()
    finally:
        alice.close()
        bob.close()
        server.stop()
