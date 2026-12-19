import sys
import threading
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QFrame, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QGridLayout, QSizePolicy, QGraphicsDropShadowEffect,
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QMutex
from PyQt6.QtGui import QFont, QColor, QCursor

from client import BookingClient

# ─────────────────────────────────────────────
# Design Tokens — Dark Purple Theme (matches server)
# ─────────────────────────────────────────────
BG_BASE        = "#0D0D12"
BG_PANEL       = "#13131A"
BG_CARD        = "#1A1A26"
BG_HOVER       = "#22223A"
ACCENT         = "#7C3AED"
ACCENT_LIGHT   = "#A78BFA"
ACCENT_PALE    = "#7C3AED22"
ACCENT_DARK    = "#5B21B6"
WARNING        = "#F59E0B"
WARNING_PALE   = "#F59E0B22"
DANGER         = "#EF4444"
DANGER_PALE    = "#950606"
SUCCESS        = "#10B981"
SUCCESS_PALE   = "#10B98122"
TEXT_PRIMARY   = "#F0EDFF"
TEXT_SECONDARY = "#9B8EC4"
TEXT_MUTED     = "#4B4570"
BORDER         = "#2A2640"
BORDER_LIGHT   = "#2A2640"
BOOKED_BG      = "#1A1A26"


# ─────────────────────────────────────────────
# Signal Bridge — ALL cross-thread UI updates go here
# ─────────────────────────────────────────────
class ClientSignals(QObject):
    slots_data_ready   = pyqtSignal(dict)
    connection_changed = pyqtSignal(bool, str)
    book_success       = pyqtSignal(str)          # slot
    book_conflict      = pyqtSignal(str, list)    # slot, alternatives
    book_error         = pyqtSignal(str, str)     # slot, message
    cancel_success     = pyqtSignal(str)          # slot
    cancel_error       = pyqtSignal(str, str)     # slot, message


signals = ClientSignals()


# ─────────────────────────────────────────────
# Reusable Card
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
        shadow.setColor(QColor("#A78BFA"))
        shadow.setOffset(0, 4)
        self.setGraphicsEffect(shadow)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 14, 16, 16)
        self._layout.setSpacing(10)

        if title:
            label = QLabel(title)
            label.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
            label.setStyleSheet(f"color: {ACCENT_LIGHT}; letter-spacing: 1.5px; border: none;")
            self._layout.addWidget(label)

            line = QFrame()
            line.setFrameShape(QFrame.Shape.HLine)
            line.setStyleSheet(f"background: {BORDER}; border: none; max-height: 1px;")
            self._layout.addWidget(line)

    def body(self):
        return self._layout


# ─────────────────────────────────────────────
# Stat Badge
# ─────────────────────────────────────────────
class StatBadge(QFrame):
    def __init__(self, label, value="0", color=ACCENT_LIGHT, pale=ACCENT_PALE, parent=None):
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

        self._val = QLabel(value)
        self._val.setFont(QFont("Segoe UI", 28, QFont.Weight.Bold))
        self._val.setStyleSheet(f"color: {color}; border: none;")
        self._val.setAlignment(Qt.AlignmentFlag.AlignCenter)

        desc = QLabel(label.upper())
        desc.setFont(QFont("Segoe UI", 8))
        desc.setStyleSheet(f"color: {TEXT_MUTED}; letter-spacing: 1.5px; border: none;")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(self._val)
        layout.addWidget(desc)

    def set_value(self, v):
        self._val.setText(str(v))


# ─────────────────────────────────────────────
# Slot Button
# ─────────────────────────────────────────────
class SlotButton(QPushButton):
    def __init__(self, slot, parent=None):
        super().__init__(slot, parent)
        self.slot = slot
        self._booked_by_me = False
        self.setFixedSize(86, 40)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._apply_free()

    def _apply_free(self):
        self.setStyleSheet(f"""
            QPushButton {{
                background: {BG_PANEL};
                color: {SUCCESS};
                border: 1px solid {SUCCESS}44;
                border-radius: 6px;
                font-family: 'Segoe UI';
                font-size: 11px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background: {SUCCESS}22;
                border-color: {SUCCESS};
            }}
            QPushButton:pressed {{
                background: {SUCCESS}44;
            }}
        """)
        self.setToolTip("Click to book this slot")
        self.setEnabled(True)

    def _apply_mine(self):
        self.setStyleSheet(f"""
            QPushButton {{
                background: {"#351c75"};
                color: {ACCENT_LIGHT};
                border: 1px solid {ACCENT};
                border-radius: 6px;
                font-family: 'Segoe UI';
                font-size: 11px;
                font-weight: 700;
            }}
            QPushButton:hover {{
                background: {ACCENT};
                color: white;
            }}
        """)
        self.setToolTip("Your booking — click to cancel")
        self.setEnabled(True)

    def _apply_taken(self):
        self.setStyleSheet(f"""
            QPushButton {{
                background: {BG_CARD};
                color: {TEXT_MUTED};
                border: 1px solid {BORDER};
                border-radius: 6px;
                font-family: 'Segoe UI';
                font-size: 11px;
                font-weight: 500;
            }}
        """)
        self.setToolTip("Booked by another client")
        self.setEnabled(False)

    def mark_free(self):
        self._booked_by_me = False
        self._apply_free()

    def mark_mine(self):
        self._booked_by_me = True
        self._apply_mine()

    def mark_taken(self):
        self._booked_by_me = False
        self._apply_taken()

    def is_mine(self):
        return self._booked_by_me


# ─────────────────────────────────────────────
# Toast Notification
# ─────────────────────────────────────────────
class Toast(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(250)
        self.setStyleSheet(f"""
            QFrame {{
                background: {BG_CARD};
                border: 1px solid {BORDER};
                border-radius: 10px;
            }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 2, 14, 2)

        self._icon = QLabel()
        self._icon.setFont(QFont("Segoe UI", 14))
        self._icon.setStyleSheet("border: none;")

        self._text = QLabel()
        self._text.setFont(QFont("Segoe UI", 12))
        self._text.setStyleSheet(f"color: {TEXT_PRIMARY}; border: none;")
        self._text.setWordWrap(True)

        layout.addWidget(self._icon)
        layout.addWidget(self._text, 1)

        self.hide()

    def show_message(self, text, kind="success"):
        icons  = {"success": "✓", "warning": "⚠", "error": "✕", "info": "ℹ"}
        colors = {
            "success": SUCCESS,
            "warning": WARNING,
            "error":   DANGER,
            "info":    ACCENT_LIGHT
        }
        self._icon.setText(icons.get(kind, "ℹ"))
        self._icon.setStyleSheet(f"color: {colors.get(kind, ACCENT_LIGHT)}; border: none;")
        self._text.setText(text)
        self.show()
        self.raise_()
        QTimer.singleShot(3000, self.hide)


# ─────────────────────────────────────────────
# Main Window
# ─────────────────────────────────────────────
class ClientDashboard(QMainWindow):

    def __init__(self):
        super().__init__()
        self._client          = BookingClient()
        self._slot_buttons    = {}
        self._my_bookings     = set()
        self._total_booked    = 0
        self._total_cancelled = 0
        self._is_connected    = False

        # Mutex to prevent concurrent network calls
        self._network_mutex = QMutex()

        self._setup_window()
        self._setup_ui()
        self._connect_signals()

        # Auto-refresh every 3 seconds
        self._refresh_timer = QTimer()
        self._refresh_timer.timeout.connect(self._refresh_slots)
        self._refresh_timer.start(3000)

        self._connect_to_server()

    # ── Window ────────────────────────────────
    def _setup_window(self):
        self.setWindowTitle("Smart Booking — Client")
        self.setMinimumSize(1050, 700)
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
                min-height: 30px;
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
                background: {ACCENT_PALE};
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
        main = QVBoxLayout(root)
        main.setContentsMargins(20, 20, 20, 20)
        main.setSpacing(16)

        main.addWidget(self._build_header())
        main.addWidget(self._build_stats_row())

        content = QHBoxLayout()
        content.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_slots_panel())
        left.addWidget(self._build_my_bookings_panel())

        right = QVBoxLayout()
        right.addWidget(self._build_activity_panel())

        content.addLayout(left, 58)
        content.addLayout(right, 42)
        main.addLayout(content)

        # Toast floated over content
        self._toast = Toast(root)
        self._toast.move(20, 68)

    def _build_header(self):
        frame = QFrame()
        frame.setStyleSheet(f"""
            QFrame {{
                background: {BG_CARD};
                border: 1px solid {BORDER};
                border-radius: 12px;
            }}
        """)
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(24)
        shadow.setColor(QColor("#A78BFA"))
        shadow.setOffset(0, 4)
        frame.setGraphicsEffect(shadow)

        layout = QHBoxLayout(frame)
        layout.setContentsMargins(20, 14, 20, 14)

        # Logo
        logo_dot = QLabel("◆")
        logo_dot.setFont(QFont("Segoe UI", 18))
        logo_dot.setStyleSheet(f"color: {ACCENT_LIGHT}; border: none;")

        title = QLabel("Smart Booking")
        title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {TEXT_PRIMARY}; border: none;")

        subtitle = QLabel("Client Portal")
        subtitle.setFont(QFont("Segoe UI", 10))
        subtitle.setStyleSheet(f"color: {ACCENT_LIGHT}; letter-spacing: 2px; border: none;")

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title_col.addWidget(title)
        title_col.addWidget(subtitle)

        logo_row = QHBoxLayout()
        logo_row.setSpacing(8)
        logo_row.addWidget(logo_dot)
        logo_row.addLayout(title_col)

        # Connection badge — dynamically updated
        self._conn_badge = QLabel("  ● Connecting...  ")
        self._conn_badge.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        self._set_badge_connecting()

        # Client ID
        self._client_id_label = QLabel("—")
        self._client_id_label.setFont(QFont("Segoe UI", 9))
        self._client_id_label.setStyleSheet(f"color: {TEXT_MUTED}; border: none;")

        # Clock
        self._clock = QLabel()
        self._clock.setFont(QFont("Segoe UI", 11, QFont.Weight.Medium))
        self._clock.setStyleSheet(f"color: {TEXT_SECONDARY}; border: none;")
        self._tick_clock()
        clock_timer = QTimer(self)
        clock_timer.timeout.connect(self._tick_clock)
        clock_timer.start(1000)

        layout.addLayout(logo_row)
        layout.addStretch()
        layout.addWidget(self._client_id_label)
        layout.addSpacing(16)
        layout.addWidget(self._conn_badge)
        layout.addSpacing(16)
        layout.addWidget(self._clock)

        return frame

    def _set_badge_connecting(self):
        self._conn_badge.setText("  ● Connecting...  ")
        self._conn_badge.setStyleSheet(f"""
            color: {WARNING};
            background: {WARNING_PALE};
            border: 1px solid {WARNING}66;
            border-radius: 10px;
            padding: 4px 10px;
        """)

    def _set_badge_connected(self):
        self._conn_badge.setText("  ● Connected  ")
        self._conn_badge.setStyleSheet(f"""
            color: {SUCCESS};
            background: {SUCCESS_PALE};
            border: 1px solid {SUCCESS}66;
            border-radius: 10px;
            padding: 4px 10px;
        """)

    def _set_badge_disconnected(self):
        self._conn_badge.setText("  ✕ Disconnected  ")
        self._conn_badge.setStyleSheet(f"""
            color: {DANGER};
            background: {"#950606"};
            border: 1px solid {DANGER}66;
            border-radius: 10px;
            padding: 4px 10px;
        """)

    def _tick_clock(self):
        self._clock.setText(datetime.now().strftime("%H:%M:%S"))

    def _build_stats_row(self):
        frame = QFrame()
        frame.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self._stat_free      = StatBadge("Free Slots",   "—",  ACCENT_LIGHT, ACCENT_PALE)
        self._stat_mine      = StatBadge("My Bookings",  "0",  ACCENT_LIGHT, ACCENT_PALE)
        self._stat_booked    = StatBadge("Total Booked", "0",  SUCCESS,      SUCCESS_PALE)
        self._stat_cancelled = StatBadge("Cancelled",    "0",  "#950606",       DANGER_PALE)

        layout.addWidget(self._stat_free)
        layout.addWidget(self._stat_mine)
        layout.addWidget(self._stat_booked)
        layout.addWidget(self._stat_cancelled)

        return frame

    def _build_slots_panel(self):
        self._slots_card = Card("AVAILABLE SLOTS")

        # Legend
        legend = QHBoxLayout()
        for label, color, border in [
            ("Free",       SUCCESS,      f"{SUCCESS}44"),
            ("My Booking", ACCENT_LIGHT, ACCENT),
            ("Taken",      TEXT_MUTED,   BORDER),
        ]:
            pill = QLabel(f"  {label}  ")
            pill.setFont(QFont("Segoe UI", 8))
            pill.setStyleSheet(f"""
                color: {color};
                background: {BG_PANEL};
                border: 1px solid {border};
                border-radius: 6px;
                padding: 2px 8px;
            """)
            legend.addWidget(pill)
        legend.addStretch()

        hint = QLabel("Click free slot to book · Click yours to cancel")
        hint.setFont(QFont("Segoe UI", 8))
        hint.setStyleSheet(f"color: {TEXT_MUTED}; border: none;")
        legend.addWidget(hint)

        self._slots_card.body().addLayout(legend)

        # ── Fix #3: scroll area so slots never overlap ──
        scroll_area = QWidget()
        scroll_area.setStyleSheet("background: transparent;")
        self._grid_layout = QGridLayout(scroll_area)
        self._grid_layout.setSpacing(10)          # clear spacing between buttons
        self._grid_layout.setContentsMargins(4, 4, 4, 4)

        self._slots_card.body().addWidget(scroll_area)
        return self._slots_card

    def _build_my_bookings_panel(self):
        card = Card("MY BOOKINGS")

        # ── Fix #1: correct column count and headers ──
        self._my_table = QTableWidget(0, 3)
        self._my_table.setHorizontalHeaderLabels(["SLOT", "BOOKED AT", "ACTION"])
        self._my_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._my_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._my_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._my_table.verticalHeader().setVisible(False)
        self._my_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._my_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._my_table.setFixedHeight(180)
        self._my_table.setShowGrid(False)

        card.body().addWidget(self._my_table)
        return card

    def _build_activity_panel(self):
        card = Card("ACTIVITY LOG")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        # ── Fix #1: correct column count and headers ──
        self._log_table = QTableWidget(0, 3)
        self._log_table.setHorizontalHeaderLabels(["TIME", "ACTION", "RESULT"])
        self._log_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._log_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._log_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._log_table.verticalHeader().setVisible(False)
        self._log_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._log_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._log_table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._log_table.setShowGrid(False)

        card.body().addWidget(self._log_table)
        return card

    # ── Signal Connections ────────────────────
    def _connect_signals(self):
        signals.slots_data_ready.connect(self._on_slots_ready)
        signals.connection_changed.connect(self._on_connection_changed)
        signals.book_success.connect(self._on_book_success)
        signals.book_conflict.connect(self._on_book_conflict)
        signals.book_error.connect(self._on_book_error)
        signals.cancel_success.connect(self._on_cancel_success)
        signals.cancel_error.connect(self._on_cancel_error)

    # ── Server Connection ─────────────────────
    def _connect_to_server(self):
        def _run():
            try:
                self._client.connect()
                cid = self._client._client_id()
                signals.connection_changed.emit(True, cid)
                slots = self._client.view_slots()
                if slots:
                    signals.slots_data_ready.emit(slots)
            except Exception:
                signals.connection_changed.emit(False, "")
        threading.Thread(target=_run, daemon=True).start()

    # ── Fix #2: connection badge fully updates ─
    def _on_connection_changed(self, connected, client_id):
        self._is_connected = connected
        if connected:
            self._client_id_label.setText(f"ID: {client_id}")
            self._set_badge_connected()
            self._toast.show_message("Connected to server.", "success")
        else:
            self._client_id_label.setText("—")
            self._set_badge_disconnected()
            self._toast.show_message("Disconnected from server.", "error")
            # Start trying to reconnect in background
            self._start_reconnect_loop()

    def _start_reconnect_loop(self):
        def _loop():
            import time
            while not self._is_connected:
                time.sleep(3)  # wait 3 seconds between attempts
                try:
                    self._client = BookingClient()  # fresh socket
                    self._client.connect()
                    cid = self._client._client_id()
                    signals.connection_changed.emit(True, cid)
                    slots = self._client.view_slots()
                    if slots:
                        signals.slots_data_ready.emit(slots)
                except Exception:
                    pass  # server still down, keep looping

        threading.Thread(target=_loop, daemon=True).start()


    # ── Slots Ready (main thread) ─────────────
    def _on_slots_ready(self, slots):
        if not self._slot_buttons:
            self._build_slot_grid(slots)
        else:
            self._update_slot_visuals(slots)

    # ── Fix #3: slot grid with proper sizing ──
    def _build_slot_grid(self, slots_dict):
        for btn in self._slot_buttons.values():
            btn.deleteLater()
        self._slot_buttons.clear()

        # Clear old grid items
        while self._grid_layout.count():
            item = self._grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        COLS = 4  # 4 per row — enough space for each button to breathe
        for i, slot in enumerate(sorted(slots_dict.keys())):
            btn = SlotButton(slot)
            btn.clicked.connect(lambda checked, s=slot: self._on_slot_clicked(s))
            self._slot_buttons[slot] = btn
            self._grid_layout.addWidget(btn, i // COLS, i % COLS)

        self._update_slot_visuals(slots_dict)

    def _update_slot_visuals(self, slots_dict):
        free_count = 0
        for slot, owner in slots_dict.items():
            btn = self._slot_buttons.get(slot)
            if not btn:
                continue
            if owner is None:
                btn.mark_free()
                free_count += 1
            elif slot in self._my_bookings:
                btn.mark_mine()
            else:
                btn.mark_taken()

        self._stat_free.set_value(free_count)
        self._stat_mine.set_value(len(self._my_bookings))

    # ── Slot Click ────────────────────────────
    def _on_slot_clicked(self, slot):
        btn = self._slot_buttons.get(slot)
        if not btn:
            return
        if btn.is_mine():
            self._do_cancel(slot)
        else:
            self._do_book(slot)

    # ── Fix #5: mutex prevents concurrent network calls ──
    def _do_book(self, slot):
        def _run():
            if not self._network_mutex.tryLock():
                return  # another operation in progress, skip
            try:
                response = self._client.book_slot(slot)
                status   = response.get("status")
                data     = response.get("data", {})

                if status == "SUCCESS":
                    self._my_bookings.add(slot)
                    self._total_booked += 1
                    signals.book_success.emit(slot)
                elif status == "ALTERNATIVE_SUGGESTED":
                    alts = data.get("alternatives", [])
                    signals.book_conflict.emit(slot, alts)
                else:
                    signals.book_error.emit(slot, response.get("message", status))

                slots = self._client.view_slots()
                if slots:
                    signals.slots_data_ready.emit(slots)

            except Exception as e:
                signals.book_error.emit(slot, str(e))
                signals.connection_changed.emit(False, "")
            finally:
                self._network_mutex.unlock()

        threading.Thread(target=_run, daemon=True).start()

    def _do_cancel(self, slot):
        def _run():
            if not self._network_mutex.tryLock():
                return
            try:
                response = self._client.cancel_booking(slot)
                status   = response.get("status")

                if status == "SUCCESS":
                    self._my_bookings.discard(slot)
                    self._total_cancelled += 1
                    signals.cancel_success.emit(slot)
                else:
                    signals.cancel_error.emit(slot, response.get("message", status))

                slots = self._client.view_slots()
                if slots:
                    signals.slots_data_ready.emit(slots)

            except Exception as e:
                signals.cancel_error.emit(slot, str(e))
                signals.connection_changed.emit(False, "")
            finally:
                self._network_mutex.unlock()

        threading.Thread(target=_run, daemon=True).start()

    # ── Fix #1: book/cancel handlers write correctly to tables ──
    def _on_book_success(self, slot):
        self._stat_booked.set_value(self._total_booked)
        self._add_my_booking_row(slot)
        self._log_action("BOOK", slot, "SUCCESS")
        self._toast.show_message(f"Slot {slot} booked successfully!", "success")

    def _on_book_conflict(self, slot, alternatives):
        alts_str = ", ".join(alternatives)
        self._log_action("BOOK", slot, "CONFLICT")
        self._toast.show_message(
            f"Slot {slot} is taken.\nAlternatives: {alts_str}", "warning"
        )

    def _on_book_error(self, slot, message):
        self._log_action("BOOK", slot, "ERROR")
        self._toast.show_message(message, "error")

    def _on_cancel_success(self, slot):
        self._stat_cancelled.set_value(self._total_cancelled)
        self._remove_my_booking_row(slot)
        self._log_action("CANCEL", slot, "SUCCESS")
        self._toast.show_message(f"Slot {slot} cancelled.", "info")

    def _on_cancel_error(self, slot, message):
        self._log_action("CANCEL", slot, "ERROR")
        self._toast.show_message(message, "error")

    # ── My Bookings Table ─────────────────────
    def _add_my_booking_row(self, slot):
        row = self._my_table.rowCount()
        self._my_table.insertRow(row)
        self._my_table.setRowHeight(row, 38)

        slot_item = QTableWidgetItem(slot)
        slot_item.setForeground(QColor(ACCENT_LIGHT))
        slot_item.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        slot_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

        time_item = QTableWidgetItem(datetime.now().strftime("%H:%M:%S"))
        time_item.setForeground(QColor(TEXT_SECONDARY))
        time_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setFixedSize(72, 26)
        cancel_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background: {DANGER_PALE};
                color: {DANGER};
                border: 1px solid {DANGER}66;
                border-radius: 6px;
                font-size: 9px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background: {DANGER};
                color: white;
            }}
        """)
        cancel_btn.clicked.connect(lambda: self._do_cancel(slot))

        self._my_table.setItem(row, 0, slot_item)
        self._my_table.setItem(row, 1, time_item)
        self._my_table.setCellWidget(row, 2, cancel_btn)

    def _remove_my_booking_row(self, slot):
        for row in range(self._my_table.rowCount()):
            item = self._my_table.item(row, 0)
            if item and item.text() == slot:
                self._my_table.removeRow(row)
                return

    # ── Activity Log ──────────────────────────
    def _log_action(self, action, slot, result):
        row = self._log_table.rowCount()
        self._log_table.insertRow(row)
        self._log_table.setRowHeight(row, 32)

        result_color = (
            SUCCESS      if result == "SUCCESS" else
            WARNING      if result in ("CONFLICT", "ALTERNATIVE_SUGGESTED") else
            DANGER
        )
        action_color = {
            "BOOK":   ACCENT_LIGHT,
            "CANCEL": DANGER,
            "MODIFY": WARNING,
        }.get(action, TEXT_PRIMARY)

        entries = [
            (datetime.now().strftime("%H:%M:%S"), TEXT_MUTED),
            (f"{action}  {slot}",                action_color),
            (result,                              result_color),
        ]
        for col, (text, color) in enumerate(entries):
            item = QTableWidgetItem(text)
            item.setForeground(QColor(color))
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            self._log_table.setItem(row, col, item)

        self._log_table.scrollToBottom()

    # ── Auto Refresh ──────────────────────────
    def _refresh_slots(self):
        if not self._is_connected:
            return

        def _run():
            if not self._network_mutex.tryLock():
                return  # skip refresh if a book/cancel is in progress
            try:
                slots = self._client.view_slots()
                if slots:
                    signals.slots_data_ready.emit(slots)
            except Exception:
                signals.connection_changed.emit(False, "")
            finally:
                self._network_mutex.unlock()

        threading.Thread(target=_run, daemon=True).start()

    # ── Cleanup ───────────────────────────────
    def closeEvent(self, event):
        self._refresh_timer.stop()
        self._client.disconnect()
        event.accept()


# ─────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────
if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = ClientDashboard()
    window.show()
    sys.exit(app.exec())