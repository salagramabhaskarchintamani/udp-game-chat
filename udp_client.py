"""Connectionless UDP Game & Chat Relay Client.

Sends a `join` datagram first so Windows binds an ephemeral UDP port before
receiving, then runs a daemon listener thread for server broadcasts and pongs.
"""

from __future__ import annotations

import argparse
import json
import queue
import socket
import sys
import threading
import time
from typing import Any, Callable

MAX_DATAGRAM_BYTES: int = 4096

WASD_STEPS: dict[str, tuple[int, int]] = {
    "w": (0, 1),
    "s": (0, -1),
    "a": (-1, 0),
    "d": (1, 0),
}


class UDPGameClient:
    """Thread-safe UDP client for the game and chat relay."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 9999,
        name: str = "Player",
        on_message: Callable[[dict[str, Any], float | None], None] | None = None,
    ) -> None:
        self.server_addr = (host, port)
        self.name = name
        self._on_message = on_message

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(0.5)

        self._running = threading.Event()
        self._thread: threading.Thread | None = None
        self._seq = 0
        self._seq_lock = threading.Lock()
        self._pending_pings: dict[int, float] = {}
        self.inbox: queue.Queue[dict[str, Any]] = queue.Queue()

    @property
    def local_address(self) -> tuple[str, int]:
        """Return the client's bound local (ip, port) after first sendto()."""
        return self.sock.getsockname()

    def send_payload(self, payload: dict[str, Any]) -> None:
        """Encode and send a JSON datagram to the server."""
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.sock.sendto(raw, self.server_addr)

    def join(self) -> None:
        """Send join datagram first (binds ephemeral port on Windows) and start receiver."""
        self.send_payload({"type": "join", "name": self.name})
        self.start_receiver()

    def move(self, dx: int, dy: int) -> None:
        """Send a relative movement delta."""
        self.send_payload({"type": "move", "dx": dx, "dy": dy})

    def chat(self, text: str) -> None:
        """Send a chat message."""
        self.send_payload({"type": "chat", "text": text})

    def ping(self) -> int:
        """Send a ping with sequence number and high-res perf_counter timestamp."""
        with self._seq_lock:
            self._seq += 1
            seq = self._seq
            ts = time.perf_counter()
            self._pending_pings[seq] = ts
        self.send_payload({"type": "ping", "seq": seq, "ts": ts})
        return seq

    def leave(self) -> None:
        """Send a leave datagram."""
        try:
            self.send_payload({"type": "leave"})
        except OSError:
            pass

    def start_receiver(self) -> None:
        """Start the background daemon receiver thread if not already running."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._running.set()
        self._thread = threading.Thread(
            target=self._receive_loop,
            name=f"UDPClientRecv-{self.name}",
            daemon=True,
        )
        self._thread.start()

    def _compute_rtt_ms(self, msg: dict[str, Any]) -> float | None:
        seq = msg.get("seq")
        with self._seq_lock:
            sent_ts = self._pending_pings.pop(seq, None) if isinstance(seq, int) else None
        if sent_ts is None:
            raw_ts = msg.get("ts")
            if isinstance(raw_ts, (int, float)):
                sent_ts = float(raw_ts)
        if sent_ts is None:
            return None
        return max(0.0, (time.perf_counter() - sent_ts) * 1000.0)

    def _receive_loop(self) -> None:
        while self._running.is_set():
            try:
                raw, _ = self.sock.recvfrom(MAX_DATAGRAM_BYTES)
            except TimeoutError:
                continue
            except ConnectionResetError:
                # Ignore Windows ICMP port-unreachable reset if server is down/restarting.
                continue
            except OSError:
                if not self._running.is_set():
                    break
                continue

            try:
                msg = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(msg, dict):
                continue

            rtt_ms = self._compute_rtt_ms(msg) if msg.get("type") == "pong" else None
            if rtt_ms is not None:
                msg = {**msg, "rtt_ms": rtt_ms}
            self.inbox.put(msg)

            if self._on_message is not None:
                self._on_message(msg, rtt_ms)

    def close(self, send_leave: bool = True) -> None:
        """Optionally send leave, stop receiver thread, and close socket."""
        if send_leave:
            self.leave()
        self._running.clear()
        try:
            self.sock.close()
        except OSError:
            pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)


def format_server_message(msg: dict[str, Any], rtt_ms: float | None = None) -> str:
    """Format an incoming server datagram for terminal display."""
    mtype = msg.get("type")
    if mtype == "system":
        return f"[SYSTEM] {msg.get('text', '')}"
    if mtype == "state":
        return f"[POS] {msg.get('name')} -> ({msg.get('x')}, {msg.get('y')})"
    if mtype == "chat":
        return f"[CHAT] {msg.get('name')}: {msg.get('text', '')}"
    if mtype == "pong":
        rtt_val = rtt_ms if rtt_ms is not None else msg.get("rtt_ms")
        rtt_str = f"{rtt_val:.2f}" if isinstance(rtt_val, (int, float)) else "N/A"
        return f"[PONG] seq={msg.get('seq')} (rtt={rtt_str} ms)"
    if mtype == "error":
        return f"[ERROR] ({msg.get('code', 'error')}) {msg.get('message', '')}"
    return f"[RAW] {msg}"


def handle_user_line(client: UDPGameClient, line: str) -> bool:
    """Process one interactive command line. Return False when exiting (/quit)."""
    stripped = line.strip()
    if not stripped:
        return True

    lower = stripped.lower()
    if lower == "/quit":
        return False

    if lower in WASD_STEPS:
        dx, dy = WASD_STEPS[lower]
        client.move(dx, dy)
        return True

    if lower == "/ping":
        client.ping()
        return True

    if lower.startswith("/move"):
        parts = stripped.split()
        if len(parts) != 3:
            print("[CLIENT] Usage: /move <dx> <dy>")
            return True
        try:
            dx = int(parts[1])
            dy = int(parts[2])
        except ValueError:
            print("[CLIENT] dx and dy must be integers. Example: /move 2 -1")
            return True
        client.move(dx, dy)
        return True

    client.chat(stripped)
    return True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Connectionless UDP Game & Chat Client")
    parser.add_argument("--host", default="127.0.0.1", help="Server IP/host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=9999, help="Server UDP port (default: 9999)")
    parser.add_argument("--name", default=None, help="Player display name")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    name = args.name
    if not name:
        name = input("Enter player name: ").strip() or "Player"

    print_lock = threading.Lock()

    def _printer(msg: dict[str, Any], rtt_ms: float | None) -> None:
        with print_lock:
            print(format_server_message(msg, rtt_ms), flush=True)

    client = UDPGameClient(host=args.host, port=args.port, name=name, on_message=_printer)
    print(f"[CLIENT] Connecting as '{name}' to udp://{args.host}:{args.port}")
    print("[CLIENT] Commands: w/a/s/d, /move dx dy, /ping, /quit, or type text to chat.")

    client.join()
    try:
        for line in sys.stdin:
            if not handle_user_line(client, line):
                break
    except KeyboardInterrupt:
        pass
    finally:
        client.close(send_leave=True)
        print("[CLIENT] Disconnected cleanly.")


if __name__ == "__main__":
    main()
