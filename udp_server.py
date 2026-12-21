"""Connectionless UDP Game & Chat Relay Server.

Uses Python standard library sockets (AF_INET, SOCK_DGRAM) with UTF-8 JSON
datagrams, thread-safe client state tracking, Windows WinError 10054 handling,
and periodic inactive-client pruning.
"""

from __future__ import annotations

import argparse
import json
import socket
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

CLIENT_TIMEOUT: float = 60.0
MAX_DATAGRAM_BYTES: int = 4096
Address = tuple[str, int]


@dataclass
class ClientState:
    """Tracked state for a connected UDP player."""

    name: str
    x: int = 0
    y: int = 0
    last_seen: float = 0.0


def _is_strict_int(value: Any) -> bool:
    """Return True if value is an int and not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


class UDPGameServer:
    """Connectionless UDP multiplayer position and chat relay server."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 9999,
        client_timeout: float = CLIENT_TIMEOUT,
        prune_interval: float = 1.0,
        logger: Callable[[str], None] | None = print,
    ) -> None:
        self.host = host
        self.port = port
        self.client_timeout = client_timeout
        self.prune_interval = prune_interval
        self._logger = logger

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((self.host, self.port))
        self.sock.settimeout(min(0.5, max(0.05, self.prune_interval)))

        bound_host, bound_port = self.sock.getsockname()
        self.host = bound_host
        self.port = bound_port

        self._clients: dict[Address, ClientState] = {}
        self._lock = threading.Lock()
        self._running = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def address(self) -> Address:
        """Return the bound (host, port) tuple."""
        return (self.host, self.port)

    @property
    def active_count(self) -> int:
        """Return the number of currently active registered clients."""
        with self._lock:
            return len(self._clients)

    def get_snapshot(self) -> dict[str, tuple[int, int]]:
        """Return a thread-safe snapshot of player names to (x, y) positions."""
        with self._lock:
            return {c.name: (c.x, c.y) for c in self._clients.values()}

    def _log(self, tag: str, message: str) -> None:
        if self._logger is None:
            return
        ts = datetime.now().strftime("%H:%M:%S")
        self._logger(f"[{ts}] [{tag}] {message}")

    def _send_json(self, addr: Address, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        try:
            self.sock.sendto(data, addr)
        except OSError:
            pass

    def _send_error(self, addr: Address, code: str, message: str) -> None:
        self._send_json(addr, {"type": "error", "code": code, "message": message})

    def _broadcast(self, payload: dict[str, Any], recipients: list[Address]) -> None:
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        for addr in recipients:
            try:
                self.sock.sendto(data, addr)
            except OSError:
                pass

    def _handle_datagram(self, raw: bytes, addr: Address) -> None:
        try:
            text = raw.decode("utf-8")
            payload = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_error(addr, "invalid_json", "Malformed UTF-8 JSON datagram.")
            return

        if not isinstance(payload, dict):
            self._send_error(addr, "invalid_payload", "JSON payload must be an object.")
            return

        msg_type = payload.get("type")
        if not isinstance(msg_type, str):
            self._send_error(addr, "unknown_type", "Missing or invalid message 'type'.")
            return

        now = time.monotonic()

        if msg_type == "join":
            raw_name = payload.get("name")
            if not isinstance(raw_name, str) or not raw_name.strip():
                self._send_error(addr, "invalid_name", "Field 'name' must be a non-empty string.")
                return
            name = raw_name.strip()
            with self._lock:
                self._clients[addr] = ClientState(name=name, x=0, y=0, last_seen=now)
                recipients = list(self._clients.keys())
                count = len(self._clients)

            self._log("JOIN", f"{name} ({addr[0]}:{addr[1]}) -> pos=(0, 0) | active={count}")
            self._broadcast(
                {
                    "type": "system",
                    "text": f"{name} joined the game. (active={count})",
                    "active": count,
                },
                recipients,
            )
            return

        if msg_type == "ping":
            with self._lock:
                client = self._clients.get(addr)
                if client is not None:
                    client.last_seen = now
            self._send_json(
                addr,
                {
                    "type": "pong",
                    "seq": payload.get("seq"),
                    "ts": payload.get("ts"),
                },
            )
            return

        if msg_type == "move":
            dx = payload.get("dx")
            dy = payload.get("dy")
            if not (_is_strict_int(dx) and _is_strict_int(dy)):
                self._send_error(addr, "invalid_move", "Fields 'dx' and 'dy' must be integers.")
                return

            with self._lock:
                client = self._clients.get(addr)
                if client is None:
                    self._send_error(addr, "not_joined", "Must send 'join' before 'move'.")
                    return
                client.x += dx
                client.y += dy
                client.last_seen = now
                state_msg = {
                    "type": "state",
                    "name": client.name,
                    "x": client.x,
                    "y": client.y,
                    "players": {c.name: [c.x, c.y] for c in self._clients.values()},
                }
                recipients = list(self._clients.keys())

            self._log("MOVE", f"{state_msg['name']} ({dx:+d}, {dy:+d}) -> ({state_msg['x']}, {state_msg['y']})")
            self._broadcast(state_msg, recipients)
            return

        if msg_type == "chat":
            raw_text = payload.get("text")
            if not isinstance(raw_text, str) or not raw_text.strip():
                self._send_error(addr, "invalid_chat", "Field 'text' must be a non-empty string.")
                return

            with self._lock:
                client = self._clients.get(addr)
                if client is None:
                    self._send_error(addr, "not_joined", "Must send 'join' before 'chat'.")
                    return
                client.last_seen = now
                sender_name = client.name
                recipients = list(self._clients.keys())

            clean_text = raw_text.strip()
            self._log("CHAT", f"{sender_name}: {clean_text}")
            self._broadcast({"type": "chat", "name": sender_name, "text": clean_text}, recipients)
            return

        if msg_type == "leave":
            with self._lock:
                client = self._clients.pop(addr, None)
                if client is None:
                    self._send_error(addr, "not_joined", "Must send 'join' before 'leave'.")
                    return
                recipients = list(self._clients.keys())
                count = len(self._clients)

            self._log("LEAVE", f"{client.name} ({addr[0]}:{addr[1]}) | active={count}")
            self._broadcast(
                {
                    "type": "system",
                    "text": f"{client.name} left the game. (active={count})",
                    "active": count,
                },
                recipients,
            )
            return

        self._send_error(addr, "unknown_type", f"Unknown message type: '{msg_type}'.")

    def prune_stale_clients(self, now: float | None = None) -> list[str]:
        """Remove clients inactive beyond client_timeout and broadcast notices."""
        current = time.monotonic() if now is None else now
        expired: list[tuple[Address, ClientState]] = []
        recipients: list[Address] = []

        with self._lock:
            stale_addrs = [
                addr
                for addr, state in self._clients.items()
                if (current - state.last_seen) > self.client_timeout
            ]
            for addr in stale_addrs:
                expired.append((addr, self._clients.pop(addr)))
            if expired:
                recipients = list(self._clients.keys())
                remaining = len(self._clients)
            else:
                remaining = len(self._clients)

        removed_names: list[str] = []
        for addr, state in expired:
            removed_names.append(state.name)
            self._log("LEAVE", f"{state.name} ({addr[0]}:{addr[1]}) timed out | active={remaining}")
            self._broadcast(
                {
                    "type": "system",
                    "text": f"{state.name} timed out after inactivity. (active={remaining})",
                    "active": remaining,
                },
                recipients,
            )
        return removed_names

    def serve_forever(self) -> None:
        """Run the blocking UDP receive and pruning loop until stop() is called."""
        self._running.set()
        self._log("SERVER", f"Listening on udp://{self.host}:{self.port} (timeout={self.client_timeout}s)")
        last_prune = time.monotonic()

        while self._running.is_set():
            try:
                raw, addr = self.sock.recvfrom(MAX_DATAGRAM_BYTES)
                self._handle_datagram(raw, addr)
            except TimeoutError:
                pass
            except ConnectionResetError:
                # Windows raises WinError 10054 when a remote UDP port closes after receiving data.
                continue
            except OSError:
                if not self._running.is_set():
                    break
                continue

            now = time.monotonic()
            if (now - last_prune) >= self.prune_interval:
                self.prune_stale_clients(now)
                last_prune = now

    def start_background(self) -> threading.Thread:
        """Start serve_forever() in a daemon thread and return the thread."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._running.set()
        self._thread = threading.Thread(target=self.serve_forever, name="UDPGameServer", daemon=True)
        self._thread.start()
        return self._thread

    def stop(self) -> None:
        """Stop the server loop and close the UDP socket."""
        self._running.clear()
        try:
            self.sock.close()
        except OSError:
            pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Connectionless UDP Game & Chat Relay Server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind IP address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=9999, help="Bind UDP port (default: 9999)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    server = UDPGameServer(host=args.host, port=args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[SERVER] Shutting down...")
    finally:
        server.stop()


if __name__ == "__main__":
    main()
