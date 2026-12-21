"""Generate publication-grade PDF report (UDP_Client_Server_Report.pdf)."""

from __future__ import annotations

import ast
import html
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image as PILImage
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent
OUTPUT_PDF = ROOT / "UDP_Client_Server_Report.pdf"

NAVY = colors.HexColor("#1B365D")
NAVY_LIGHT = colors.HexColor("#EBF1F8")
SLATE = colors.HexColor("#4A5568")
DARK_TEXT = colors.HexColor("#1A202C")
BG_SHADE = colors.HexColor("#F4F6F9")
BORDER_GRAY = colors.HexColor("#CBD5E0")
ACCENT_TEAL = colors.HexColor("#2B6CB0")

PROJECT_TITLE = (
    "Connectionless Client-Server Application Using UDP Sockets "
    "(Real-Time Gaming & Chat Relay)"
)

SCREENSHOT_META: dict[str, tuple[int, str]] = {
    "Screenshot 2026-12-21 155023.png": (
        1,
        "Server terminal running udp_server.py on 127.0.0.1:9999 showing client registrations "
        "([JOIN]), real-time chat relays ([CHAT]), and 60s inactivity timeout pruning ([LEAVE]).",
    ),
    "Screenshot 2026-12-21 155017.png": (
        2,
        "Client 1 terminal (udp_client.py) running as Alice and bhaskar, showing [SYSTEM] "
        "join/timeout notices, [CHAT] relay, and [ERROR] (not_joined) handling after timeout.",
    ),
    "Screenshot 2026-12-21 155011.png": (
        3,
        "Client 2 terminal (udp_client.py) running as Bob, demonstrating multi-client chat "
        "synchronization, inactivity notifications, and clean reconnect behavior.",
    ),
}


class NumberedCanvas(canvas.Canvas):
    """Canvas drawing running header (pages > 1) and strict 'Page X of Y' footer only."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(total_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, total_pages: int) -> None:
        page_num = self._pageNumber
        width, height = A4
        margin = 0.65 * inch

        self.saveState()
        # Running header on pages after Page 1
        if page_num > 1:
            self.setFont("Helvetica", 8)
            self.setFillColor(SLATE)
            self.drawString(margin, height - 0.42 * inch, PROJECT_TITLE)
            self.setStrokeColor(BORDER_GRAY)
            self.setLineWidth(0.5)
            self.line(margin, height - 0.48 * inch, width - margin, height - 0.48 * inch)

        # Strict minimal footer: ONLY "Page X of Y" (no student name or roll number)
        self.setStrokeColor(BORDER_GRAY)
        self.setLineWidth(0.5)
        self.line(margin, 0.48 * inch, width - margin, 0.48 * inch)
        self.setFont("Helvetica", 8.5)
        self.setFillColor(SLATE)
        self.drawRightString(width - margin, 0.32 * inch, f"Page {page_num} of {total_pages}")
        self.restoreState()


def build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "ReportTitle",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=19,
            textColor=NAVY,
            spaceAfter=6,
        ),
        "h1": ParagraphStyle(
            "SectionH1",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12.5,
            leading=16,
            textColor=NAVY,
            spaceBefore=12,
            spaceAfter=6,
            keepWithNext=True,
        ),
        "h2": ParagraphStyle(
            "SectionH2",
            parent=base["Heading3"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=ACCENT_TEAL,
            spaceBefore=8,
            spaceAfter=4,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "BodyTextCustom",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13.5,
            textColor=DARK_TEXT,
            alignment=TA_JUSTIFY,
            spaceAfter=6,
        ),
        "bullet": ParagraphStyle(
            "BulletCustom",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9.2,
            leading=13,
            textColor=DARK_TEXT,
            leftIndent=12,
            spaceAfter=4,
        ),
        "caption": ParagraphStyle(
            "CaptionCustom",
            parent=base["BodyText"],
            fontName="Helvetica-Oblique",
            fontSize=8.5,
            leading=11.5,
            textColor=SLATE,
            alignment=TA_CENTER,
            spaceBefore=4,
            spaceAfter=10,
        ),
        "tbl_hdr": ParagraphStyle(
            "TblHdr",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=colors.white,
        ),
        "tbl_cell": ParagraphStyle(
            "TblCell",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=8.3,
            leading=11,
            textColor=DARK_TEXT,
        ),
        "tbl_mono": ParagraphStyle(
            "TblMono",
            parent=base["BodyText"],
            fontName="Courier",
            fontSize=7.8,
            leading=10.5,
            textColor=DARK_TEXT,
        ),
        "code_ln": ParagraphStyle(
            "CodeLn",
            parent=base["BodyText"],
            fontName="Courier",
            fontSize=7.3,
            leading=9.6,
            textColor=SLATE,
            alignment=TA_RIGHT,
        ),
        "code_txt": ParagraphStyle(
            "CodeTxt",
            parent=base["BodyText"],
            fontName="Courier",
            fontSize=7.3,
            leading=9.6,
            textColor=DARK_TEXT,
            alignment=TA_LEFT,
        ),
        "terminal": ParagraphStyle(
            "TerminalOut",
            parent=base["BodyText"],
            fontName="Courier",
            fontSize=7.3,
            leading=9.8,
            textColor=DARK_TEXT,
        ),
    }


def make_architecture_diagram(avail_width: float) -> Drawing:
    """Create a vector UDP architecture and message-flow diagram."""
    w = avail_width
    h = 205
    d = Drawing(w, h)

    # Background panel
    d.add(Rect(0, 0, w, h, fillColor=BG_SHADE, strokeColor=BORDER_GRAY, strokeWidth=0.8, rx=4, ry=4))
    d.add(String(12, h - 18, "Connectionless UDP Socket Relay Architecture (AF_INET, SOCK_DGRAM)", fontName="Helvetica-Bold", fontSize=9.5, fillColor=NAVY))

    def box(x: float, y: float, bw: float, bh: float, title: str, lines: list[str], fill: Any = colors.white) -> None:
        d.add(Rect(x, y, bw, bh, fillColor=fill, strokeColor=NAVY, strokeWidth=1.0, rx=4, ry=4))
        d.add(Rect(x, y + bh - 18, bw, 18, fillColor=NAVY, strokeColor=NAVY, strokeWidth=0.5, rx=2, ry=2))
        d.add(String(x + 8, y + bh - 12.5, title, fontName="Helvetica-Bold", fontSize=8.5, fillColor=colors.white))
        cur_y = y + bh - 31
        for ln in lines:
            d.add(String(x + 8, cur_y, ln, fontName="Courier", fontSize=7.3, fillColor=DARK_TEXT))
            cur_y -= 11

    def arrow(x1: float, y1: float, x2: float, y2: float, label: str, label_dy: float = 4) -> None:
        d.add(Line(x1, y1, x2, y2, strokeColor=ACCENT_TEAL, strokeWidth=1.2))
        # Arrowhead pointing left or right
        dx = 6 if x2 > x1 else -6
        d.add(Polygon([x2, y2, x2 - dx, y2 + 3.2, x2 - dx, y2 - 3.2], fillColor=ACCENT_TEAL, strokeColor=ACCENT_TEAL))
        mid_x = (x1 + x2) / 2
        d.add(String(mid_x, y1 + label_dy, label, fontName="Helvetica", fontSize=7.2, fillColor=SLATE, textAnchor="middle"))

    # Left: Clients
    cw = 135
    box(14, 108, cw, 66, "Client 1 (Alice)", ["Ephemeral UDP Port", "join -> start recvfrom", "Daemon Recv Thread"], colors.white)
    box(14, 20, cw, 66, "Client 2 (Bob)", ["Ephemeral UDP Port", "join -> start recvfrom", "Daemon Recv Thread"], colors.white)

    # Center: Server
    sx = w * 0.42
    sw = 175
    box(
        sx,
        36,
        sw,
        136,
        "UDPGameServer (:9999)",
        [
            "socket(AF_INET, SOCK_DGRAM)",
            "bind((host, port))",
            "recvfrom(4096) / sendto()",
            "WinError 10054 Catch",
            "Lock -> _clients[(ip,port)]",
            "  {name, x, y, last_seen}",
            "Prune > CLIENT_TIMEOUT",
        ],
        NAVY_LIGHT,
    )

    # Right: Broadcast / Telemetry output
    rx = w - 122
    box(rx, 46, 108, 114, "Relay Outputs", ["state (x, y, map)", "chat (broadcast)", "system (join/leave)", "pong (seq, ts)", "error (structured)"], colors.white)

    # Arrows Client 1 <-> Server
    arrow(14 + cw, 152, sx, 152, "sendto(): join, move, chat", 4)
    arrow(sx, 134, 14 + cw, 134, "recvfrom(): state, chat, pong", -10)

    # Arrows Client 2 <-> Server
    arrow(14 + cw, 64, sx, 64, "sendto(): join, move, ping", 4)
    arrow(sx, 46, 14 + cw, 46, "recvfrom(): system, state, pong", -10)

    # Arrow Server -> Outputs
    arrow(sx + sw, 104, rx, 104, "JSON UTF-8", 5)

    return d


def wrap_code_lines(source_text: str, max_chars: int = 88) -> list[tuple[str, str]]:
    """Return (line_number_str, wrapped_line_text) pairs with zero horizontal overflow."""
    rows: list[tuple[str, str]] = []
    for idx, raw_line in enumerate(source_text.splitlines(), start=1):
        line = raw_line.expandtabs(4)
        if len(line) <= max_chars:
            rows.append((str(idx), line))
            continue
        # Preserve leading indentation on wrapped continuation lines
        indent_len = len(line) - len(line.lstrip(" "))
        cont_indent = " " * min(indent_len + 4, 24)
        first = True
        remaining = line
        while remaining:
            limit = max_chars if first else max(20, max_chars - len(cont_indent))
            if len(remaining) <= limit:
                chunk = remaining
                remaining = ""
            else:
                split_at = remaining.rfind(" ", 0, limit + 1)
                if split_at <= indent_len:
                    split_at = limit
                chunk = remaining[:split_at]
                remaining = remaining[split_at:].lstrip(" ")
            display = chunk if first else f"{cont_indent}{chunk}"
            rows.append((str(idx) if first else "", display))
            first = False
    return rows


def build_code_table(path: Path, styles: dict[str, ParagraphStyle], avail_width: float) -> Table:
    """Render a source file in a clean monospace code block with line numbers."""
    text = path.read_text(encoding="utf-8")
    wrapped = wrap_code_lines(text, max_chars=88)

    table_data: list[list[Paragraph]] = []
    for ln_no, code_ln in wrapped:
        escaped = html.escape(code_ln).replace(" ", "&nbsp;") or "&nbsp;"
        table_data.append([
            Paragraph(ln_no or "&nbsp;", styles["code_ln"]),
            Paragraph(escaped, styles["code_txt"]),
        ])

    ln_col = 28
    code_col = avail_width - ln_col
    tbl = Table(table_data, colWidths=[ln_col, code_col], repeatRows=0, splitByRow=1)
    tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BG_SHADE),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EAEFF5")),
            ("BOX", (0, 0), (-1, -1), 0.7, BORDER_GRAY),
            ("LINEAFTER", (0, 0), (0, -1), 0.5, BORDER_GRAY),
            ("TOPPADDING", (0, 0), (-1, -1), 0.6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0.6),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ])
    )
    return tbl


def discover_screenshots() -> list[Path]:
    """Locate all workspace screenshots sorted logically."""
    candidates: list[Path] = []
    for folder in [ROOT, ROOT / "screenshots"]:
        if folder.is_dir():
            for ext in ("*.png", "*.jpg", "*.jpeg"):
                candidates.extend(folder.glob(ext))

    unique = list({p.resolve(): p for p in candidates}.values())

    def sort_key(p: Path) -> tuple[int, str]:
        if p.name in SCREENSHOT_META:
            return (SCREENSHOT_META[p.name][0], p.name)
        return (99, p.name)

    return sorted(unique, key=sort_key)


def extract_code_blocks_summary(server_path: Path, client_path: Path) -> list[list[str]]:
    """Parse AST of udp_server.py and udp_client.py to list every main class/function."""
    rows: list[list[str]] = []
    descriptions = {
        "ClientState": "Dataclass storing player name, (x, y) position, and last_seen monotonic timestamp.",
        "_is_strict_int": "Validates integer coordinates while rejecting booleans (isinstance(True, int)).",
        "UDPGameServer": "Connectionless AF_INET/SOCK_DGRAM server handling join, move, chat, ping, leave, and pruning.",
        "UDPGameServer.__init__": "Binds UDP socket, resolves ephemeral port, and initializes client registry and threading.Lock.",
        "UDPGameServer._handle_datagram": "Decodes UTF-8 JSON, validates payload schema, updates state, and broadcasts updates.",
        "UDPGameServer.prune_stale_clients": "Removes inactive clients exceeding CLIENT_TIMEOUT (60.0s) and broadcasts timeout notices.",
        "UDPGameServer.serve_forever": "Blocking recvfrom() loop catching WinError 10054 and running periodic pruning.",
        "UDPGameServer.start_background": "Launches serve_forever() inside a daemon thread for non-blocking test/demo hosting.",
        "UDPGameServer.stop": "Clears running flag, closes UDP socket cleanly, and joins server thread.",
        "UDPGameClient": "Thread-safe UDP client binding ephemeral port on join before starting daemon listener.",
        "UDPGameClient.join": "Sends initial join datagram (binds Windows ephemeral port) and starts receiver thread.",
        "UDPGameClient.move": "Transmits integer (dx, dy) movement deltas to the server.",
        "UDPGameClient.chat": "Transmits plain-text chat datagrams for server broadcast.",
        "UDPGameClient.ping": "Sends sequenced ping with time.perf_counter() timestamp for live RTT measurement.",
        "UDPGameClient._receive_loop": "Daemon thread receiving server datagrams, computing RTT, and queueing messages.",
        "UDPGameClient.close": "Sends leave datagram, stops receiver thread, and closes the UDP socket.",
        "format_server_message": "Formats incoming state, chat, system, pong (rtt=X.XX ms), and error datagrams.",
        "handle_user_line": "Parses w/a/s/d, /move dx dy, /ping, /quit, and chat text commands.",
    }

    for path in (server_path, client_path):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                rows.append([path.name, f"class {node.name}", descriptions.get(node.name, "Core class.")])
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.name in {
                        "__init__",
                        "_handle_datagram",
                        "prune_stale_clients",
                        "serve_forever",
                        "start_background",
                        "stop",
                        "join",
                        "move",
                        "chat",
                        "ping",
                        "_receive_loop",
                        "close",
                    }:
                        key = f"{node.name}.{item.name}"
                        rows.append([path.name, f"{node.name}.{item.name}()", descriptions.get(key, "Method.")])
            elif isinstance(node, ast.FunctionDef) and node.name not in {"parse_args", "main"}:
                rows.append([path.name, f"{node.name}()", descriptions.get(node.name, "Helper function.")])
    return rows


def extract_test_names(test_path: Path) -> list[str]:
    tree = ast.parse(test_path.read_text(encoding="utf-8"))
    return [
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]


def run_live_checks() -> tuple[str, str]:
    """Run pytest -v and demo_simulation.py to capture exact current output."""
    pytest_res = subprocess.run(
        [sys.executable, "-m", "pytest", "-v"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    demo_res = subprocess.run(
        [sys.executable, "demo_simulation.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return pytest_res.stdout.strip(), demo_res.stdout.strip()


def _wrap_plain_lines(text: str, max_chars: int = 104) -> str:
    """Wrap long terminal lines cleanly so monospace boxes never overflow page width."""
    out: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.expandtabs(4)
        while len(line) > max_chars:
            out.append(line[:max_chars])
            line = "  " + line[max_chars:]
        out.append(line)
    return "\n".join(out)


def _make_terminal_box(text: str, styles: dict[str, ParagraphStyle], avail_width: float, max_chars: int = 104) -> Table:
    wrapped = _wrap_plain_lines(text, max_chars=max_chars)
    rows = [
        [Paragraph(html.escape(ln).replace(" ", "&nbsp;") or "&nbsp;", styles["terminal"])]
        for ln in wrapped.splitlines()
    ]
    box = Table(rows, colWidths=[avail_width], splitByRow=1)
    box.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BG_SHADE),
            ("BOX", (0, 0), (-1, -1), 0.7, BORDER_GRAY),
            ("TOPPADDING", (0, 0), (-1, -1), 1.0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.0),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    return box


def styled_table(
    data: list[list[Any]],
    col_widths: list[float],
    styles: dict[str, ParagraphStyle],
    header_row: bool = True,
) -> Table:
    formatted: list[list[Any]] = []
    for r_idx, row in enumerate(data):
        out_row: list[Any] = []
        for c_idx, cell in enumerate(row):
            if isinstance(cell, Paragraph):
                out_row.append(cell)
            else:
                st = styles["tbl_hdr"] if (header_row and r_idx == 0) else styles["tbl_cell"]
                out_row.append(Paragraph(html.escape(str(cell)), st))
        formatted.append(out_row)

    tbl = Table(formatted, colWidths=col_widths, repeatRows=1 if header_row else 0)
    ts = [
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]
    if header_row:
        ts.extend([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BG_SHADE]),
        ])
    else:
        ts.append(("ROWBACKGROUNDS", (0, 0), (-1, -1), [BG_SHADE, colors.white]))
    tbl.setStyle(TableStyle(ts))
    return tbl


def build_pdf() -> list[str]:
    """Build UDP_Client_Server_Report.pdf and return embedded screenshot filenames."""
    margin = 0.65 * inch
    avail_width = A4[0] - 2 * margin
    styles = build_styles()

    pytest_out, demo_out = run_live_checks()
    screenshots = discover_screenshots()
    embedded_names: list[str] = []

    doc = SimpleDocTemplate(
        str(OUTPUT_PDF),
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        title=PROJECT_TITLE,
    )

    story: list[Any] = []

    # ------------------------------------------------------------------
    # PART A — TOP / FIRST PAGES (Core Project Proof)
    # 1. Header & Project Overview (Page 1)
    # ------------------------------------------------------------------
    story.append(Paragraph(PROJECT_TITLE, styles["title"]))
    header_rows = [
        [Paragraph("<b>Project Title</b>", styles["tbl_cell"]), Paragraph(PROJECT_TITLE, styles["tbl_cell"])],
        [Paragraph("<b>Submitted By</b>", styles["tbl_cell"]), Paragraph("Salagrama Bhaskara Chintamani", styles["tbl_cell"])],
        [Paragraph("<b>Roll Number</b>", styles["tbl_cell"]), Paragraph("25MVCSER0519", styles["tbl_cell"])],
        [Paragraph("<b>Class &amp; Section</b>", styles["tbl_cell"]), Paragraph("B.Tech CSE (2nd Year), Section B", styles["tbl_cell"])],
        [Paragraph("<b>Institution</b>", styles["tbl_cell"]), Paragraph("Malla Reddy Vishwavidyapeeth Technical Campus University, Hyderabad", styles["tbl_cell"])],
        [Paragraph("<b>Guided By</b>", styles["tbl_cell"]), Paragraph("Mr. M. Parameswar", styles["tbl_cell"])],
        [Paragraph("<b>Date</b>", styles["tbl_cell"]), Paragraph("December 21, 2026", styles["tbl_cell"])],
    ]
    story.append(styled_table(header_rows, [1.45 * inch, avail_width - 1.45 * inch], styles, header_row=False))
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Project Overview", styles["h1"]))
    story.append(
        Paragraph(
            "This project implements a connectionless User Datagram Protocol (UDP) client-server application "
            "using Python's standard library sockets (<font name='Courier'>socket.AF_INET</font>, "
            "<font name='Courier'>socket.SOCK_DGRAM</font>) with zero external runtime dependencies. "
            "Simulating a real-time multiplayer grid and chat relay, <font name='Courier'>UDPGameServer</font> "
            "tracks active players by <font name='Courier'>(ip, port)</font> using thread-safe state updates, "
            "broadcasts position changes and chat messages via UTF-8 JSON datagrams, echoes high-resolution "
            "ping/pong telemetry for live round-trip time (RTT) measurement, automatically prunes stale clients "
            "after <font name='Courier'>CLIENT_TIMEOUT = 60.0</font> seconds, and handles Windows-specific UDP "
            "behaviors including <font name='Courier'>WinError 10054</font> (<font name='Courier'>ConnectionResetError</font>) "
            "and ephemeral port binding prior to <font name='Courier'>recvfrom()</font>.",
            styles["body"],
        )
    )

    # ------------------------------------------------------------------
    # 2. End-to-End UDP Architecture & Message Flow
    # ------------------------------------------------------------------
    story.append(Paragraph("2. End-to-End UDP Architecture & Message Flow", styles["h1"]))
    story.append(make_architecture_diagram(avail_width))
    story.append(Spacer(1, 8))

    trace_rows = [
        ["Step", "Actor & API Call", "JSON Datagram Exchanged", "Server / Client Effect"],
        [
            "1. Join",
            "Alice -> Server\nsendto()",
            '{"type":"join","name":"Alice"}',
            "Binds Alice's ephemeral port; registers (0, 0); broadcasts system join (active=1).",
        ],
        [
            "2. Move",
            "Alice -> Server\nsendto('w')",
            '{"type":"move","dx":0,"dy":1}',
            "Validates int dx/dy; updates Alice -> (0, 1); broadcasts state to all peers.",
        ],
        [
            "3. Sync",
            "Server -> Peers\nrecvfrom()",
            '{"type":"state","name":"Alice","x":0,"y":1,...}',
            "Alice and Bob print [POS] Alice -> (0, 1) with synchronized players map.",
        ],
        [
            "4. Ping",
            "Alice <-> Server\nperf_counter()",
            '{"type":"ping","seq":1,"ts":...} -> pong',
            "Updates last_seen; server echoes seq & ts; client computes live rtt=X.XX ms.",
        ],
        [
            "5. Leave",
            "Alice -> Server\n/quit",
            '{"type":"leave"}',
            "Removes Alice from _clients registry; broadcasts system leave to remaining peers.",
        ],
    ]
    story.append(
        styled_table(
            trace_rows,
            [0.65 * inch, 1.15 * inch, 2.15 * inch, avail_width - 3.95 * inch],
            styles,
            header_row=True,
        )
    )

    # ------------------------------------------------------------------
    # 3. Execution & Output Screenshots
    # ------------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("3. Execution & Output Screenshots", styles["h1"]))
    story.append(
        Paragraph(
            "The screenshots below capture live multi-terminal execution on Windows PowerShell 5.1, "
            "demonstrating concurrent server logging, multi-client chat relay, and inactivity timeout pruning.",
            styles["body"],
        )
    )

    for shot in screenshots:
        embedded_names.append(shot.name)
        with PILImage.open(shot) as im:
            px_w, px_h = im.size
        aspect = px_h / float(px_w)
        img_w = min(avail_width, 6.4 * inch)
        img_h = img_w * aspect
        max_h = 3.85 * inch
        if img_h > max_h:
            img_h = max_h
            img_w = img_h / aspect

        fig_num, desc = SCREENSHOT_META.get(shot.name, (len(embedded_names), f"Execution output from {shot.name}."))
        img_flow = Image(str(shot), width=img_w, height=img_h)
        bordered_img = Table([[img_flow]], colWidths=[img_w])
        bordered_img.setStyle(
            TableStyle([
                ("BOX", (0, 0), (-1, -1), 0.75, BORDER_GRAY),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ])
        )
        caption = Paragraph(f"<b>Figure {fig_num}:</b> {html.escape(desc)} ({html.escape(shot.name)})", styles["caption"])
        story.append(KeepTogether([bordered_img, caption]))

    # ------------------------------------------------------------------
    # 4. Complete Project Code (udp_server.py & udp_client.py)
    # ------------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("4. Complete Project Code", styles["h1"]))

    story.append(Paragraph("4.1 udp_server.py", styles["h2"]))
    story.append(build_code_table(ROOT / "udp_server.py", styles, avail_width))
    story.append(Spacer(1, 10))

    story.append(Paragraph("4.2 udp_client.py", styles["h2"]))
    story.append(build_code_table(ROOT / "udp_client.py", styles, avail_width))

    # ------------------------------------------------------------------
    # PART B — LAST PAGES (Architecture Blocks & Reference Appendix)
    # 5. Core Functional Blocks & Engineering Design
    # ------------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("5. Core Functional Blocks & Engineering Design", styles["h1"]))
    block_rows = [["Module", "Class / Function", "Responsibility"]]
    block_rows.extend(extract_code_blocks_summary(ROOT / "udp_server.py", ROOT / "udp_client.py"))
    story.append(
        styled_table(
            block_rows,
            [0.95 * inch, 2.05 * inch, avail_width - 3.00 * inch],
            styles,
            header_row=True,
        )
    )
    story.append(Spacer(1, 8))
    story.append(Paragraph("Engineering Design Notes", styles["h2"]))
    notes = [
        ("<b>Connectionless UDP vs. TCP Trade-offs:</b> Using <font name='Courier'>SOCK_DGRAM</font> "
         "with <font name='Courier'>sendto()</font> and <font name='Courier'>recvfrom()</font> avoids "
         "TCP's three-way handshake (<font name='Courier'>listen</font>/<font name='Courier'>accept</font>) "
         "and head-of-line blocking, delivering low-latency position updates and chat fan-out suitable for real-time games."),
        ("<b>Windows UDP Quirks (<font name='Courier'>WinError 10054</font> &amp; Port Binding):</b> "
         "Windows raises <font name='Courier'>ConnectionResetError</font> (<font name='Courier'>WinError 10054</font>) "
         "on <font name='Courier'>recvfrom()</font> when an ICMP Port Unreachable arrives from a closed peer socket; "
         "both server and client catch and ignore it. Clients always send <font name='Courier'>join</font> before "
         "starting their receiver thread so Windows assigns an ephemeral port first."),
        ("<b>Thread Safety &amp; Stale-Client Pruning:</b> Shared <font name='Courier'>_clients</font> state "
         "keyed by <font name='Courier'>(ip, port)</font> is guarded by <font name='Courier'>threading.Lock</font>. "
         "Because UDP has no disconnect signal, <font name='Courier'>prune_stale_clients()</font> periodically evicts "
         "clients silent longer than <font name='Courier'>CLIENT_TIMEOUT = 60.0</font> seconds."),
        ("<b>Application-Layer Validation &amp; RTT Telemetry:</b> The server rejects malformed JSON, non-object "
         "payloads, boolean-disguised coordinates, unknown types, and pre-join actions with structured "
         "<font name='Courier'>error</font> datagrams, while <font name='Courier'>ping</font>/<font name='Courier'>pong</font> "
         "preserves <font name='Courier'>seq</font> and <font name='Courier'>time.perf_counter()</font> timestamps for sub-millisecond RTT."),
    ]
    for note in notes:
        story.append(Paragraph(f"• {note}", styles["bullet"]))

    # ------------------------------------------------------------------
    # 6. UDP Datagram Protocol Reference
    # ------------------------------------------------------------------
    story.append(Paragraph("6. UDP Datagram Protocol Reference", styles["h1"]))
    proto_rows = [
        ["Message Type", "Direction", "Payload Fields", "Purpose"],
        ["join", "Client -> Server", "name (str)", "Registers client at (0, 0) and broadcasts system join notice."],
        ["move", "Client -> Server", "dx (int), dy (int)", "Applies relative grid step and triggers state broadcast."],
        ["chat", "Client -> Server", "text (non-empty str)", "Relays chat message to all active registered clients."],
        ["ping", "Client -> Server", "seq (int), ts (float)", "Refreshes last_seen (if joined) and requests pong reply."],
        ["leave", "Client -> Server", "(none)", "Unregisters client and broadcasts departure system notice."],
        ["state", "Server -> Clients", "name, x, y, players", "Broadcasts updated coordinates and full player position map."],
        ["system", "Server -> Clients", "text, active", "Broadcasts join, leave, or inactivity timeout announcements."],
        ["pong", "Server -> Client", "seq, ts", "Direct unicast echo enabling client RTT calculation in ms."],
        ["error", "Server -> Client", "code, message", "Reports invalid JSON, schema errors, bad moves, or pre-join calls."],
    ]
    story.append(
        styled_table(
            proto_rows,
            [0.95 * inch, 1.25 * inch, 1.45 * inch, avail_width - 3.65 * inch],
            styles,
            header_row=True,
        )
    )

    # ------------------------------------------------------------------
    # 7. Verification, Simulation & Project Setup
    # ------------------------------------------------------------------
    story.append(Paragraph("7. Verification, Simulation & Project Setup", styles["h1"]))
    test_names = extract_test_names(ROOT / "test_udp.py")
    story.append(
        Paragraph(
            f"<b>Automated Pytest Suite (<font name='Courier'>test_udp.py</font>):</b> Verified "
            f"{len(test_names)} automated test cases against an ephemeral-port "
            f"<font name='Courier'>UDPGameServer</font> instance: "
            + ", ".join(f"<font name='Courier'>{n}</font>" for n in test_names)
            + ".",
            styles["body"],
        )
    )

    story.append(_make_terminal_box(pytest_out, styles, avail_width))
    story.append(Spacer(1, 6))

    story.append(Paragraph("Demo Simulation Excerpt (<font name='Courier'>demo_simulation.py</font>)", styles["h2"]))
    demo_lines = demo_out.splitlines()
    excerpt_lines = demo_lines[:6] + ["  ... (join, w/d, /move 2 -1, and chat relay steps) ..."] + demo_lines[-14:]
    story.append(_make_terminal_box("\n".join(excerpt_lines), styles, avail_width))
    story.append(Spacer(1, 6))

    story.append(Paragraph("Workspace Directory Tree & Windows PowerShell Commands", styles["h2"]))
    tree_text = "\n".join([
        "udp-game-chat/",
        "|-- udp_server.py                 # Connectionless UDP relay server",
        "|-- udp_client.py                 # Interactive UDP client & daemon listener",
        "|-- demo_simulation.py            # Automated 2-client demo transcript",
        "|-- test_udp.py                   # Ephemeral-port pytest verification suite",
        "|-- generate_report_pdf.py        # Publication-grade PDF report generator",
        "|-- UDP_Client_Server_Report.pdf  # Generated project report",
        "|-- requirements.txt              # pytest (plus reportlab/pillow for PDF)",
        "|-- README.md                     # Protocol & usage documentation",
        "|-- .gitignore                    # Ignores .venv, caches, and bytecode",
        "`-- Screenshot *.png              # Live multi-terminal execution captures",
    ])
    cmd_text = "\n".join([
        "# Terminal 1 (Server): .venv\\Scripts\\python.exe udp_server.py --host 127.0.0.1 --port 9999",
        "# Terminal 2 (Alice) : .venv\\Scripts\\python.exe udp_client.py --host 127.0.0.1 --port 9999 --name Alice",
        "# Terminal 3 (Bob)   : .venv\\Scripts\\python.exe udp_client.py --host 127.0.0.1 --port 9999 --name Bob",
        "# Automated Demo     : .venv\\Scripts\\python.exe demo_simulation.py",
        "# Automated Tests    : .venv\\Scripts\\python.exe -m pytest -v",
        "# Regenerate PDF     : .venv\\Scripts\\python.exe generate_report_pdf.py",
    ])
    story.append(_make_terminal_box(tree_text + "\n\n" + cmd_text, styles, avail_width))

    doc.build(story, canvasmaker=NumberedCanvas)
    return embedded_names


if __name__ == "__main__":
    shots = build_pdf()
    size_bytes = OUTPUT_PDF.stat().st_size if OUTPUT_PDF.exists() else 0
    print(f"Generated {OUTPUT_PDF.name} ({size_bytes} bytes), embedded {len(shots)} screenshots: {shots}")
