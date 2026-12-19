import sys
import threading
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QFrame, QTableWidget, QTableWidgetItem, QHeaderView,
    QScrollArea, QSizePolicy, QGraphicsDropShadowEffect
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QThread
from PyQt6.QtGui import QFont, QColor, QPalette, QLinearGradient, QPainter

from booking_manager import BookingManager
from server import start_server, HOST, PORT

# ─────────────────────────────────────────────
# Design Tokens
# ─────────────────────────────────────────────
BG_BASE      = "#0D0D12"
BG_PANEL     = "#13131A"
BG_CARD      = "#1A1A26"
BG_HOVER     = "#22223A"
ACCENT       = "#7C3AED"
ACCENT_LIGHT = "#A78BFA"
ACCENT_GLOW  = "#7C3AED44"
SUCCESS      = "#10B981"
WARNING      = "#F59E0B"
DANGER       = "#EF4444"
TEXT_PRIMARY = "#F0EDFF"
TEXT_SECONDARY = "#9B8EC4"
TEXT_MUTED   = "#4B4570"
BORDER       = "#2A2640"


# ─────────────────────────────────────────────
# Signal Bridge — safely update GUI from threads
# ─────────────────────────────────────────────
class ServerSignals(QObject):
    client_connected    = pyqtSignal(str)
    client_disconnected = pyqtSignal(str)
    booking_action      = pyqtSignal(dict)
    slots_updated       = pyqtSignal(dict)


signals = ServerSignals()


# ─────────────────────────────────────────────
# Instrumented BookingManager — emits signals on every action
# ─────────────────────────────────────────────
class GUIBookingManager(BookingManager):

    def book_slot(self, client_id, slot):
        response = super().book_slot(client_id, slot)
        signals.booking_action.emit({
            "time":      datetime.now().strftime("%H:%M:%S"),
            "action":    "BOOK",
            "client":    client_id,
            "slot":      slot,
            "status":    response.get("status"),
        })
        signals.slots_updated.emit(dict(self._slots))
        return response

    def cancel_booking(self, client_id, slot):
        response = super().cancel_booking(client_id, slot)
        signals.booking_action.emit({
            "time":      datetime.now().strftime("%H:%M:%S"),
            "action":    "CANCEL",
            "client":    client_id,
            "slot":      slot,
            "status":    response.get("status"),
        })
        signals.slots_updated.emit(dict(self._slots))
        return response

    def modify_booking(self, client_id, old_slot, new_slot):
        response = super().modify_booking(client_id, old_slot, new_slot)
        signals.booking_action.emit({
            "time":      datetime.now().strftime("%H:%M:%S"),
            "action":    "MODIFY",
            "client":    client_id,
            "slot":      f"{old_slot} → {new_slot}",
            "status":    response.get("status"),
        })
        signals.slots_updated.emit(dict(self._slots))
        return response


# ─────────────────────────────────────────────
# Reusable Card Widget
# ─────────────────────────────────────────────
class Card(QFrame):
    def __init__(self, title="", parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background: {BG_CARD};
                border: 1px solid {BORDER};
                border-radius: 12px;
            }}
        """)
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(24)
        shadow.setColor(QColor(ACCENT_GLOW))
        shadow.setOffset(0, 4)
        self.setGraphicsEffect(shadow)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 14, 16, 16)
        self._layout.setSpacing(10)

        if title:
            header = QLabel(title)
            header.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
            header.setStyleSheet(f"color: {ACCENT_LIGHT}; letter-spacing: 1px; border: none;")
            self._layout.addWidget(header)

            line = QFrame()
            line.setFrameShape(QFrame.Shape.HLine)
            line.setStyleSheet(f"background: {BORDER}; border: none; max-height: 1px;")
            self._layout.addWidget(line)

    def body(self):
        return self._layout


# ─────────────────────────────────────────────
# Stat Badge — single metric display
# ─────────────────────────────────────────────
class StatBadge(QFrame):
    def __init__(self, label, value="0", color=ACCENT_LIGHT, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            QFrame {{
                background: {BG_PANEL};
                border: 1px solid {BORDER};
                border-radius: 10px;
            }}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)

        self._value_label = QLabel(value)
        self._value_label.setFont(QFont("Segoe UI", 28, QFont.Weight.Bold))
        self._value_label.setStyleSheet(f"color: {color}; border: none;")
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        desc = QLabel(label.upper())
        desc.setFont(QFont("Segoe UI", 8))
        desc.setStyleSheet(f"color: {TEXT_MUTED}; letter-spacing: 1.5px; border: none;")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(self._value_label)
        layout.addWidget(desc)

    def set_value(self, val):
        self._value_label.setText(str(val))


# ─────────────────────────────────────────────
# Slot Grid — visual occupancy map
# ─────────────────────────────────────────────
class SlotGrid(QWidget):
    def __init__(self, slots, parent=None):
        super().__init__(parent)
        self._cells = {}
        self._grid_layout = None
        self._build(slots)

    def _build(self, slots):
        from PyQt6.QtWidgets import QGridLayout
        layout = QGridLayout(self)
        layout.setSpacing(6)
        layout.setContentsMargins(0, 0, 0, 0)
        self._grid_layout = layout

        for i, slot in enumerate(sorted(slots.keys())):
            cell = QLabel(slot)
            cell.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.setFont(QFont("Segoe UI", 8, QFont.Weight.Medium))
            cell.setFixedSize(72, 36)
            cell.setStyleSheet(self._free_style())
            self._cells[slot] = cell
            layout.addWidget(cell, i // 4, i % 4)

    def _free_style(self):
        return f"""
            QLabel {{
                background: {BG_PANEL};
                color: {SUCCESS};
                border: 1px solid {SUCCESS}44;
                border-radius: 6px;
            }}
        """

    def _booked_style(self):
        return f"""
            QLabel {{
                background: {"#351c75"};
                color: {ACCENT_LIGHT};
                border: 1px solid {ACCENT};
                border-radius: 6px;
            }}
        """

    def update_slots(self, slots_dict):
        for slot, owner in slots_dict.items():
            if slot in self._cells:
                if owner:
                    self._cells[slot].setStyleSheet(self._booked_style())
                    self._cells[slot].setToolTip(f"Booked by {owner}")
                else:
                    self._cells[slot].setStyleSheet(self._free_style())
                    self._cells[slot].setToolTip("Free")


# ─────────────────────────────────────────────
# Main Window
# ─────────────────────────────────────────────
class ServerDashboard(QMainWindow):

    def __init__(self, manager):
        super().__init__()
        self._manager = manager
        self._active_clients = {}   # client_id → row index
        self._log_rows = 0
        self._total_connections = 0
        self._total_bookings = 0

        self._setup_window()
        self._setup_ui()
        self._connect_signals()

        # Refresh active thread count every second
        self._timer = QTimer()
        self._timer.timeout.connect(self._refresh_thread_count)
        self._timer.start(1000)

    # ── Window Setup ──────────────────────────
    def _setup_window(self):
        self.setWindowTitle("Smart Booking — Server Dashboard")
        self.setMinimumSize(1100, 720)
        self.setStyleSheet(f"""
            QMainWindow, QWidget {{
                background: {BG_BASE};
                color: {TEXT_PRIMARY};
                font-family: 'Segoe UI';
            }}
            QScrollBar:vertical {{
                background: {BG_PANEL};
                width: 6px;
                border-radius: 3px;
            }}
            QScrollBar::handle:vertical {{
                background: {ACCENT};
                border-radius: 3px;
            }}
            QTableWidget {{
                background: transparent;
                border: none;
                gridline-color: {BORDER};
                color: {TEXT_PRIMARY};
            }}
            QTableWidget::item {{
                padding: 6px 10px;
                border: none;
            }}
            QTableWidget::item:selected {{
                background: {ACCENT}33;
                color: {TEXT_PRIMARY};
            }}
            QHeaderView::section {{
                background: {BG_PANEL};
                color: {TEXT_SECONDARY};
                font-size: 9px;
                letter-spacing: 1px;
                padding: 6px 10px;
                border: none;
                border-bottom: 1px solid {BORDER};
            }}
        """)

    # ── UI Layout ─────────────────────────────
    def _setup_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(20, 20, 20, 20)
        root_layout.setSpacing(16)

        # ── Header
        root_layout.addWidget(self._build_header())

        # ── Stat Badges Row
        root_layout.addWidget(self._build_stats_row())

        # ── Main Content (left + right columns)
        content = QHBoxLayout()
        content.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_connections_panel())
        left.addWidget(self._build_slots_panel())

        right = QVBoxLayout()
        right.setSpacing(16)
        right.addWidget(self._build_log_panel())

        content.addLayout(left, 55)
        content.addLayout(right, 45)
        root_layout.addLayout(content)

    def _build_header(self):
        frame = QFrame()
        frame.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)

        # Title
        title = QLabel("SMART BOOKING")
        title.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {TEXT_PRIMARY};")

        subtitle = QLabel("SERVER DASHBOARD")
        subtitle.setFont(QFont("Segoe UI", 10))
        subtitle.setStyleSheet(f"color: {ACCENT_LIGHT}; letter-spacing: 3px;")

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(title)
        title_col.addWidget(subtitle)

        # Server status pill
        self._status_pill = QLabel(f"  ● LIVE  {HOST}:{PORT}  ")
        self._status_pill.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        self._status_pill.setStyleSheet(f"""
            color: {SUCCESS};
            background: {SUCCESS}22;
            border: 1px solid {SUCCESS}66;
            border-radius: 12px;
            padding: 4px 10px;
        """)

        # Clock
        self._clock = QLabel()
        self._clock.setFont(QFont("Segoe UI", 11))
        self._clock.setStyleSheet(f"color: {TEXT_SECONDARY};")
        QTimer.singleShot(0, self._tick_clock)
        clock_timer = QTimer(self)
        clock_timer.timeout.connect(self._tick_clock)
        clock_timer.start(1000)

        layout.addLayout(title_col)
        layout.addStretch()
        layout.addWidget(self._status_pill)
        layout.addSpacing(12)
        layout.addWidget(self._clock)

        return frame

    def _tick_clock(self):
        self._clock.setText(datetime.now().strftime("%H:%M:%S"))

    def _build_stats_row(self):
        frame = QFrame()
        frame.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self._stat_active    = StatBadge("Active Clients",   "0", ACCENT_LIGHT)
        self._stat_threads   = StatBadge("Live Threads",     "0", DANGER)
        self._stat_bookings  = StatBadge("Total Bookings",   "0", SUCCESS)
        self._stat_free      = StatBadge("Free Slots",       str(len(self._manager._slots)), TEXT_SECONDARY)

        layout.addWidget(self._stat_active)
        layout.addWidget(self._stat_threads)
        layout.addWidget(self._stat_bookings)
        layout.addWidget(self._stat_free)

        return frame

    def _build_connections_panel(self):
        card = Card("ACTIVE CONNECTIONS")

        self._conn_table = QTableWidget(0, 3)
        self._conn_table.setHorizontalHeaderLabels(["CLIENT ID", "CONNECTED AT", "STATUS"])
        self._conn_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._conn_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._conn_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._conn_table.verticalHeader().setVisible(False)
        self._conn_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._conn_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._conn_table.setFixedHeight(180)

        card.body().addWidget(self._conn_table)
        return card

    def _build_slots_panel(self):
        card = Card("SLOT OCCUPANCY MAP")

        legend_row = QHBoxLayout()
        for label, color in [("Free", SUCCESS), ("Booked", ACCENT_LIGHT)]:
            dot = QLabel(f"● {label}")
            dot.setStyleSheet(f"color: {color}; font-size: 10px; border: none;")
            legend_row.addWidget(dot)
        legend_row.addStretch()
        card.body().addLayout(legend_row)

        self._slot_grid = SlotGrid(self._manager._slots)
        card.body().addWidget(self._slot_grid)
        return card

    def _build_log_panel(self):
        card = Card("BOOKING ACTIVITY LOG")

        self._log_table = QTableWidget(0, 4)
        self._log_table.setHorizontalHeaderLabels(["TIME", "ACTION", "CLIENT", "STATUS"])
        self._log_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._log_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._log_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._log_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._log_table.verticalHeader().setVisible(False)
        self._log_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._log_table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        card.body().addWidget(self._log_table)
        return card

    # ── Signal Connections ────────────────────
    def _connect_signals(self):
        signals.client_connected.connect(self._on_client_connected)
        signals.client_disconnected.connect(self._on_client_disconnected)
        signals.booking_action.connect(self._on_booking_action)
        signals.slots_updated.connect(self._on_slots_updated)

    # ── Slot Handlers ─────────────────────────
    def _on_client_connected(self, client_id):
        self._total_connections += 1
        row = self._conn_table.rowCount()
        self._conn_table.insertRow(row)
        self._active_clients[client_id] = row

        items = [
            client_id,
            datetime.now().strftime("%H:%M:%S"),
            "● Connected"
        ]
        colors = [TEXT_PRIMARY, TEXT_SECONDARY, SUCCESS]

        for col, (text, color) in enumerate(zip(items, colors)):
            item = QTableWidgetItem(text)
            item.setForeground(QColor(color))
            self._conn_table.setItem(row, col, item)

        self._stat_active.set_value(len(self._active_clients))

    def _on_client_disconnected(self, client_id):
        if client_id in self._active_clients:
            row = self._active_clients[client_id]
            status_item = self._conn_table.item(row, 2)
            if status_item:
                status_item.setText("○ Disconnected")
                status_item.setForeground(QColor(TEXT_MUTED))
            del self._active_clients[client_id]
        self._stat_active.set_value(len(self._active_clients))

    def _on_booking_action(self, data):
        self._total_bookings += 1
        self._stat_bookings.set_value(self._total_bookings)

        row = self._log_table.rowCount()
        self._log_table.insertRow(row)

        status = data.get("status", "")
        status_color = (
            SUCCESS if status == "SUCCESS" else
            WARNING if status == "ALTERNATIVE_SUGGESTED" else
            DANGER
        )
        action_color = {
            "BOOK":   ACCENT_LIGHT,
            "CANCEL": DANGER,
            "MODIFY": WARNING,
        }.get(data.get("action", ""), TEXT_PRIMARY)

        values  = [data["time"], data["action"], data["client"], status]
        colors  = [TEXT_SECONDARY, action_color, TEXT_PRIMARY, status_color]

        for col, (text, color) in enumerate(zip(values, colors)):
            item = QTableWidgetItem(text)
            item.setForeground(QColor(color))
            self._log_table.setItem(row, col, item)

        self._log_table.scrollToBottom()

    def _on_slots_updated(self, slots_dict):
        self._slot_grid.update_slots(slots_dict)
        free = sum(1 for v in slots_dict.values() if v is None)
        self._stat_free.set_value(free)

    def _refresh_thread_count(self):
        # Subtract 1 for main thread, 1 for this timer thread
        count = max(0, threading.active_count() - 2)
        self._stat_threads.set_value(count)


# ─────────────────────────────────────────────
# Instrumented Server — emits GUI signals on connect/disconnect
# ─────────────────────────────────────────────
def gui_handle_client(conn, addr, manager):
    """Wraps handle_client to emit connect/disconnect signals."""
    from server import handle_client
    client_id = f"{addr[0]}:{addr[1]}"
    signals.client_connected.emit(client_id)
    handle_client(conn, addr, manager)
    signals.client_disconnected.emit(client_id)


def start_gui_server(manager):
    """Runs the TCP server in a background thread using the GUI manager."""
    import socket
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((HOST, PORT))
    server_socket.listen()

    def accept_loop():
        while True:
            try:
                conn, addr = server_socket.accept()
                t = threading.Thread(
                    target=gui_handle_client,
                    args=(conn, addr, manager),
                    daemon=True,
                    name=f"Client-{addr}"
                )
                t.start()
            except Exception:
                break

    threading.Thread(target=accept_loop, daemon=True).start()


# ─────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────
if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    manager = GUIBookingManager()
    start_gui_server(manager)

    window = ServerDashboard(manager)
    window.show()

    sys.exit(app.exec())