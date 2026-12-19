import threading
from datetime import datetime, timedelta

# ─────────────────────────────────────────────
# Importing response helpers from protocol
# ─────────────────────────────────────────────
from shared.protocol import (
    STAT_SUCCESS, STAT_CONFLICT, STAT_NOT_FOUND, STAT_ALT_SUGGESTED, STAT_ERROR,
    make_success_response, make_conflict_response,
    make_alternative_response, make_not_found_response, make_error_response,
)


class BookingManager:
    """
    Thread-safe booking engine — the brain of the Smart Booking System.

    All public methods acquire self._lock before touching slot data.
    Even reads are locked because a read-then-act sequence can race
    between two threads if the read is unprotected.

    Slot format: "HH:MM"  (e.g. "09:00", "14:30")
    """

    # ─────────────────────────────────────────────
    # 1. Initialization (Task 1)
    # ─────────────────────────────────────────────
    def __init__(self, start_hour=9, end_hour=17, interval_minutes=30):
        """
        Generates all available time slots between start_hour and end_hour
        at the given interval. Default: 09:00 → 17:00 every 30 minutes.

        Args:
            start_hour:        First slot hour  (default 9  → 09:00)
            end_hour:          Last slot hour   (default 17 → slots up to 16:30)
            interval_minutes:  Minutes between slots (default 30)
        """
        self._lock = threading.Lock()
        self._slots = {}     # { "HH:MM": client_id or None }
        self._log  = []      # list of action log dicts for GUI

        # Auto-generate slots
        current = datetime(2000, 1, 1, start_hour, 0)
        end     = datetime(2000, 1, 1, end_hour,   0)
        delta   = timedelta(minutes=interval_minutes)

        while current < end:
            self._slots[current.strftime("%H:%M")] = None
            current += delta

    # ─────────────────────────────────────────────
    # 2. Availability Check (Task 2)
    # ─────────────────────────────────────────────
    def is_available(self, slot):
        """
        Returns True if the slot exists and is not booked.
        Lock is acquired because availability is used in book_slot
        as part of a read-then-write — always keep them together.
        """
        with self._lock:
            return self._is_available_unsafe(slot)

    def _is_available_unsafe(self, slot):
        """
        Internal check WITHOUT acquiring the lock.
        Only call this from methods that already hold self._lock.
        """
        return slot in self._slots and self._slots[slot] is None

    # ─────────────────────────────────────────────
    # 3. Book Slot (Task 3)
    # ─────────────────────────────────────────────
    def book_slot(self, client_id, slot):
        """
        Attempts to book a slot for client_id.

        Returns:
            SUCCESS response           — slot was free and is now booked
            CONFLICT response          — slot is taken (with alternatives)
            SLOT_NOT_FOUND response    — slot doesn't exist
        """
        with self._lock:
            if slot not in self._slots:
                return make_not_found_response(slot)

            if self._slots[slot] is not None:
                # Slot taken — suggest alternatives (lock already held)
                alternatives = self._suggest_alternatives_unsafe(slot)
                self._add_log("BOOK_CONFLICT", client_id, slot)
                if alternatives:
                    return make_alternative_response(slot, alternatives)
                return make_conflict_response(slot)

            # Book it
            self._slots[slot] = client_id
            self._add_log("BOOK_SUCCESS", client_id, slot)
            return make_success_response(f"Slot {slot} booked successfully.", data={"slot": slot})

    # ─────────────────────────────────────────────
    # 4. Cancel & Modify (Task 4)
    # ─────────────────────────────────────────────
    def cancel_booking(self, client_id, slot):
        """
        Cancels client_id's booking on slot.

        Returns:
            SUCCESS          — booking cancelled
            SLOT_NOT_FOUND   — slot doesn't exist
            ERROR            — slot isn't booked by this client
        """
        with self._lock:
            if slot not in self._slots:
                return make_not_found_response(slot)

            if self._slots[slot] != client_id:
                owner = self._slots[slot]
                if owner is None:
                    msg = f"Slot {slot} is not booked."
                else:
                    msg = f"Slot {slot} is booked by a different client."
                return make_error_response(msg)

            self._slots[slot] = None
            self._add_log("CANCEL", client_id, slot)
            return make_success_response(f"Slot {slot} cancelled successfully.", data={"slot": slot})

    def modify_booking(self, client_id, old_slot, new_slot):
        """
        Atomically moves client_id's booking from old_slot to new_slot.
        Both the release and the new booking happen inside one lock
        acquisition so no other thread can steal new_slot in between.

        Returns:
            SUCCESS              — booking moved
            SLOT_NOT_FOUND       — old or new slot doesn't exist
            ERROR                — old_slot not owned by this client
            CONFLICT/ALTERNATIVE — new_slot is already taken
        """
        with self._lock:
            # Validate old slot
            if old_slot not in self._slots:
                return make_not_found_response(old_slot)
            if self._slots[old_slot] != client_id:
                return make_error_response(f"Slot {old_slot} is not booked by you.")

            # Validate new slot
            if new_slot not in self._slots:
                return make_not_found_response(new_slot)
            if self._slots[new_slot] is not None:
                alternatives = self._suggest_alternatives_unsafe(new_slot)
                self._add_log("MODIFY_CONFLICT", client_id, new_slot)
                if alternatives:
                    return make_alternative_response(new_slot, alternatives)
                return make_conflict_response(new_slot)

            # Atomic swap
            self._slots[old_slot] = None
            self._slots[new_slot] = client_id
            self._add_log("MODIFY", client_id, f"{old_slot} → {new_slot}")
            return make_success_response(
                f"Booking moved from {old_slot} to {new_slot}.",
                data={"old_slot": old_slot, "new_slot": new_slot}
            )

    # ─────────────────────────────────────────────
    # 5. Suggest Alternatives (Task 5)
    # ─────────────────────────────────────────────
    def suggest_alternatives(self, slot, count=3):
        """
        Public method — returns up to `count` free slots nearest to `slot`.
        """
        with self._lock:
            return self._suggest_alternatives_unsafe(slot, count)

    def _suggest_alternatives_unsafe(self, slot, count=3):
        """
        Internal alternative finder. Caller must already hold self._lock.

        Strategy: sorts all free slots by time-distance from the requested
        slot and returns the closest `count` ones.
        """
        try:
            target = datetime.strptime(slot, "%H:%M")
        except ValueError:
            return []

        free_slots = [
            s for s, owner in self._slots.items() if owner is None
        ]

        free_slots.sort(key=lambda s: abs(
            (datetime.strptime(s, "%H:%M") - target).total_seconds()
        ))

        return free_slots[:count]

    # ─────────────────────────────────────────────
    # 6. View All Slots (for MSG_VIEW)
    # ─────────────────────────────────────────────
    def get_all_slots(self):
        """
        Returns a snapshot of all slots and their booking status.
        Used by the server to respond to MSG_VIEW requests.

        Returns:
            SUCCESS response with data = { "HH:MM": client_id or None }
        """
        with self._lock:
            snapshot = dict(self._slots)
        return make_success_response("Slots retrieved.", data={"slots": snapshot})

    # ─────────────────────────────────────────────
    # 7. Action Log — for GUI (Task 6)
    # ─────────────────────────────────────────────
    def _add_log(self, action, client_id, detail):
        """Append a timestamped log entry. Called only from within the lock."""
        self._log.append({
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "action":    action,
            "client_id": client_id,
            "detail":    detail,
        })

    def get_log(self):
        """
        Returns a copy of the action log for the GUI to display.
        Lock acquired to avoid reading a partially-written log entry.
        """
        with self._lock:
            return list(self._log)