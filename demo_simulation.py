"""Single-command automated simulation of the UDP Game & Chat Relay.

Spins up UDPGameServer on an ephemeral port (port=0), connects two clients
(Alice and Bob), exercises join, move (w/d and /move), chat, ping/pong RTT
checks, and leave, and prints a clean transcript of datagrams and states.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from typing import Any

from udp_client import UDPGameClient, format_server_message, handle_user_line
from udp_server import UDPGameServer


def _drain_inbox(client: UDPGameClient, expected: int = 1, timeout: float = 1.5) -> list[dict[str, Any]]:
    """Wait briefly for expected datagrams and drain remaining buffered items."""
    items: list[dict[str, Any]] = []
    deadline = time.monotonic() + timeout
    while len(items) < expected and time.monotonic() < deadline:
        remaining = max(0.01, deadline - time.monotonic())
        try:
            items.append(client.inbox.get(timeout=remaining))
        except queue.Empty:
            break
    time.sleep(0.05)
    while not client.inbox.empty():
        items.append(client.inbox.get_nowait())
    return items


def _print_client_events(label: str, items: list[dict[str, Any]]) -> None:
    for item in items:
        formatted = format_server_message(item)
        raw_json = json.dumps({k: v for k, v in item.items() if k != "rtt_ms"}, separators=(",", ":"))
        print(f"  [{label} RECV] {formatted:<48} | datagram={raw_json}")


def run_demo() -> None:
    print("=" * 78)
    print("REAL-TIME GAMING & CHAT RELAY USING UDP SOCKETS - AUTOMATED DEMO")
    print("=" * 78)

    log_lock = threading.Lock()

    def server_log(line: str) -> None:
        with log_lock:
            print(f"  [SERVER] {line}")

    server = UDPGameServer(host="127.0.0.1", port=0, logger=server_log)
    server.start_background()
    print(f"[STEP 0] Started UDPGameServer on udp://{server.host}:{server.port}\n")

    alice = UDPGameClient(host=server.host, port=server.port, name="Alice")
    bob = UDPGameClient(host=server.host, port=server.port, name="Bob")

    try:
        # 1. Join
        print("[STEP 1] Clients send 'join' datagrams (binding ephemeral ports first)")
        print('  [Alice SEND] {"type":"join","name":"Alice"}')
        alice.join()
        _print_client_events("Alice", _drain_inbox(alice, expected=1))

        print('  [Bob SEND]   {"type":"join","name":"Bob"}')
        bob.join()
        _print_client_events("Alice", _drain_inbox(alice, expected=1))
        _print_client_events("Bob", _drain_inbox(bob, expected=1))
        print(f"  [SNAPSHOT]   {server.get_snapshot()}\n")

        # 2. Movement: w, d, /move
        print("[STEP 2] Movement commands ('w', 'd', '/move 2 -1') and state sync")
        print('  [Alice SEND] command="w" -> {"type":"move","dx":0,"dy":1}')
        handle_user_line(alice, "w")
        _print_client_events("Alice", _drain_inbox(alice, expected=1))
        _print_client_events("Bob", _drain_inbox(bob, expected=1))

        print('  [Alice SEND] command="d" -> {"type":"move","dx":1,"dy":0}')
        handle_user_line(alice, "d")
        _print_client_events("Alice", _drain_inbox(alice, expected=1))
        _print_client_events("Bob", _drain_inbox(bob, expected=1))

        print('  [Bob SEND]   command="/move 2 -1" -> {"type":"move","dx":2,"dy":-1}')
        handle_user_line(bob, "/move 2 -1")
        _print_client_events("Alice", _drain_inbox(alice, expected=1))
        _print_client_events("Bob", _drain_inbox(bob, expected=1))
        print(f"  [SNAPSHOT]   {server.get_snapshot()}\n")

        # 3. Chat broadcast
        print("[STEP 3] Real-time UDP chat relay")
        print('  [Alice SEND] {"type":"chat","text":"Hey Bob, heading to (1, 1)!"}')
        handle_user_line(alice, "Hey Bob, heading to (1, 1)!")
        _print_client_events("Alice", _drain_inbox(alice, expected=1))
        _print_client_events("Bob", _drain_inbox(bob, expected=1))

        print('  [Bob SEND]   {"type":"chat","text":"Copy that, see you on the grid!"}')
        handle_user_line(bob, "Copy that, see you on the grid!")
        _print_client_events("Alice", _drain_inbox(alice, expected=1))
        _print_client_events("Bob", _drain_inbox(bob, expected=1))
        print()

        # 4. Ping / Pong RTT
        print("[STEP 4] Ping / Pong live RTT measurement")
        seq_a = alice.ping()
        print(f'  [Alice SEND] {{"type":"ping","seq":{seq_a},"ts":...}}')
        _print_client_events("Alice", _drain_inbox(alice, expected=1))

        seq_b = bob.ping()
        print(f'  [Bob SEND]   {{"type":"ping","seq":{seq_b},"ts":...}}')
        _print_client_events("Bob", _drain_inbox(bob, expected=1))
        print()

        # 5. Leave & graceful teardown
        print("[STEP 5] Graceful leave and teardown")
        print('  [Alice SEND] command="/quit" -> {"type":"leave"}')
        alice.close(send_leave=True)
        _print_client_events("Bob", _drain_inbox(bob, expected=1))
        print(f"  [SNAPSHOT]   {server.get_snapshot()}")

        print('  [Bob SEND]   command="/quit" -> {"type":"leave"}')
        bob.close(send_leave=True)
        time.sleep(0.1)
        print(f"  [SNAPSHOT]   {server.get_snapshot()}")

    finally:
        alice.close(send_leave=False)
        bob.close(send_leave=False)
        server.stop()
        print("\n[STEP 6] Server stopped and sockets closed cleanly.")
        print("=" * 78)


if __name__ == "__main__":
    run_demo()
