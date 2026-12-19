import socket

from shared.protocol import (
    MSG_VIEW, MSG_BOOK, MSG_CANCEL, MSG_MODIFY,
    encode_message, decode_message,
    make_view_request, make_book_request,
    make_cancel_request, make_modify_request,
    MessageBuffer
)

# ─────────────────────────────────────────────
# Server Configuration
# ─────────────────────────────────────────────
HOST = '127.0.0.1'
PORT = 5000


class BookingClient:
    """
    Manages the full client-side lifecycle:
    - Connects to the server over TCP
    - Sends requests using protocol.py
    - Receives and decodes responses
    - Exposes a clean API for the GUI to call
    """

    # ─────────────────────────────────────────────
    # 1. Connection Management (Task 1)
    # ─────────────────────────────────────────────
    def __init__(self):
        self._socket = None
        self._buf = MessageBuffer()

    def connect(self, host=HOST, port=PORT):
        """
        Creates a TCP socket and connects to the server.
        Raises ConnectionRefusedError if the server is not running.
        """
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._socket.connect((host, port))
        print(f"Connected to server at {host}:{port}")

    def disconnect(self):
        """Closes the socket cleanly."""
        if self._socket:
            self._buf.clear()
            self._socket.close()
            self._socket = None
            print("Disconnected from server.")

    # ─────────────────────────────────────────────
    # 2. Send & Receive (Tasks 2 & 3)
    # ─────────────────────────────────────────────
    def send_request(self, request_dict):
        """
        Encodes and sends a request dict to the server.
        Raises RuntimeError if not connected.
        """
        if not self._socket:
            raise RuntimeError("Not connected to server. Call connect() first.")
        self._socket.sendall(encode_message(request_dict))

    def receive_response(self):
        """
        Reads from the socket until a complete message arrives.
        Uses MessageBuffer to handle TCP stream boundaries.
        Returns the decoded response dict.
        Raises RuntimeError if the server closes the connection.
        """
        while True:
            chunk = self._socket.recv(4096)
            if not chunk:
                raise RuntimeError("Server closed the connection.")
            messages = self._buf.feed(chunk)
            if messages:
                return messages[0]  # one request → one response

    def _send_and_receive(self, request_dict):
        """Internal helper — send a request and return the response."""
        self.send_request(request_dict)
        return self.receive_response()

    # ─────────────────────────────────────────────
    # 3. Client Operations (Task 4)
    # ─────────────────────────────────────────────
    def view_slots(self):
        """
        Requests the full list of slots and their booking status.

        Returns:
            dict — { "HH:MM": client_id or None, ... }
                   or None on failure.
        """
        response = self._send_and_receive(make_view_request(self._client_id()))
        if response.get("status") == "SUCCESS":
            return response.get("data", {}).get("slots", {})
        print(f"VIEW failed: {response.get('message')}")
        return None

    def book_slot(self, slot):
        """
        Requests to book a specific slot.

        Returns:
            response dict with status SUCCESS, CONFLICT, or ALTERNATIVE_SUGGESTED.
        """
        return self._send_and_receive(make_book_request(self._client_id(), slot))

    def cancel_booking(self, slot):
        """
        Requests to cancel an existing booking.

        Returns:
            response dict with status SUCCESS or ERROR.
        """
        return self._send_and_receive(make_cancel_request(self._client_id(), slot))

    def modify_booking(self, old_slot, new_slot):
        """
        Requests to move a booking from old_slot to new_slot.

        Returns:
            response dict with status SUCCESS, CONFLICT, or ALTERNATIVE_SUGGESTED.
        """
        return self._send_and_receive(make_modify_request(self._client_id(), old_slot, new_slot))

    # ─────────────────────────────────────────────
    # 4. Helpers
    # ─────────────────────────────────────────────
    def _client_id(self):
        """
        Returns a unique client identifier based on the local socket address.
        Matches the format the server uses: "ip:port".
        """
        if self._socket:
            addr = self._socket.getsockname()
            return f"{addr[0]}:{addr[1]}"
        return "unknown"

    def is_connected(self):
        """Returns True if the socket is currently open."""
        return self._socket is not None

'''
# ─────────────────────────────────────────────
# Quick Manual Test — remove before GUI integration
# ─────────────────────────────────────────────
if __name__ == "__main__":
    client = BookingClient()

    try:
        client.connect()

        # View all slots
        print("\n--- Available Slots ---")
        slots = client.view_slots()
        if slots:
            for slot, owner in slots.items():
                status = f"Booked by {owner}" if owner else "Free"
                print(f"  {slot} — {status}")

        # Book a slot
        print("\n--- Booking 09:00 ---")
        response = client.book_slot("09:00")
        print(f"  Status : {response.get('status')}")
        print(f"  Message: {response.get('message')}")

        # Book same slot again — expect conflict
        print("\n--- Booking 09:00 again (expect conflict) ---")
        response = client.book_slot("09:00")
        print(f"  Status      : {response.get('status')}")
        print(f"  Message     : {response.get('message')}")
        data = response.get("data", {})
        if data.get("alternatives"):
            print(f"  Alternatives: {data['alternatives']}")

        # Modify booking
        print("\n--- Modifying 09:00 → 10:00 ---")
        response = client.modify_booking("09:00", "10:00")
        print(f"  Status : {response.get('status')}")
        print(f"  Message: {response.get('message')}")

        # Cancel booking
        print("\n--- Cancelling 10:00 ---")
        response = client.cancel_booking("10:00")
        print(f"  Status : {response.get('status')}")
        print(f"  Message: {response.get('message')}")

    except ConnectionRefusedError:
        print("Could not connect — is the server running?")
    except Exception as e:
        print(f"Error: {e}")
    finally:
        client.disconnect()
'''