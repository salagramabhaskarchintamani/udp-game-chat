# Real-Time Gaming & Chat Relay using UDP Sockets

A lightweight, connectionless UDP client-server multiplayer position & chat relay built exclusively with the Python standard library (`socket.AF_INET`, `socket.SOCK_DGRAM`, `threading`, `json`).

## Features
- **Zero external runtime dependencies** (`pytest` is only required for running tests).
- **Connectionless UDP relay** with UTF-8 JSON datagrams (`join`, `move`, `chat`, `ping`/`pong`, `leave`, `state`, `system`, `error`).
- **Thread-safe player registry** keyed by `(ip, port)` with automatic stale-client pruning (`CLIENT_TIMEOUT = 60.0` seconds).
- **Windows UDP resilience**: handles `ConnectionResetError` (`WinError 10054`) on `recvfrom()` and sends `join` before listening so Windows binds an ephemeral port first.

## UDP Datagram Protocol

| Direction | `type` | Payload Fields | Description |
|---|---|---|---|
| Client -> Server | `join` | `name` | Register player at `(0, 0)` and broadcast join notice |
| Client -> Server | `move` | `dx`, `dy` (integers) | Update player `(x, y)` and broadcast `state` |
| Client -> Server | `chat` | `text` (non-empty) | Broadcast chat message to all active players |
| Client -> Server | `ping` | `seq`, `ts` | Keep-alive & RTT probe; updates `last_seen` if joined |
| Client -> Server | `leave` | — | Unregister player and broadcast departure notice |
| Server -> Clients | `state` | `name`, `x`, `y`, `players` | Broadcast updated player coordinates & grid snapshot |
| Server -> Clients | `system` | `text`, `active` | Broadcast join, leave, or timeout notification |
| Server -> Client | `pong` | `seq`, `ts` | Direct reply echoing `ping` sequence & timestamp |
| Server -> Client | `error` | `code`, `message` | Structured error for malformed JSON, invalid types/moves, or pre-join actions |

## Setup

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

*(On Linux/macOS, use `.venv/bin/python` instead of `.venv\Scripts\python.exe`.)*

## Running

### 1. Automated Single-Command Demo
```powershell
.venv\Scripts\python.exe demo_simulation.py
```

### 2. Test Suite
```powershell
.venv\Scripts\python.exe -m pytest -v
```

### 3. Interactive 3-Terminal Mode
- **Terminal 1 (Server):**
  ```powershell
  .venv\Scripts\python.exe udp_server.py --host 127.0.0.1 --port 9999
  ```
- **Terminal 2 (Player 1 - Alice):**
  ```powershell
  .venv\Scripts\python.exe udp_client.py --host 127.0.0.1 --port 9999 --name Alice
  ```
- **Terminal 3 (Player 2 - Bob):**
  ```powershell
  .venv\Scripts\python.exe udp_client.py --host 127.0.0.1 --port 9999 --name Bob
  ```

Interactive client commands:
- `w` / `a` / `s` / `d`: move 1 unit (`+y`, `-x`, `-y`, `+x`)
- `/move <dx> <dy>`: move by integer delta
- `/ping`: measure live round-trip time (`rtt=X.XX ms`)
- `/quit`: send `leave` and exit cleanly
- Any other text: broadcast as chat

## LAN Testing Note
To accept clients from other machines on your local network, start the server on all interfaces:
```powershell
.venv\Scripts\python.exe udp_server.py --host 0.0.0.0 --port 9999
```
If Windows Defender Firewall prompts on first run, allow Python on Private networks (or permit inbound UDP port `9999`), and pass the server machine's LAN IPv4 address via `--host` on each client.
