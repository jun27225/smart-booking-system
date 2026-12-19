import json

# ─────────────────────────────────────────────
# 1. Message Type Constants (Task 1)
# ─────────────────────────────────────────────
MSG_VIEW     = 'VIEW'
MSG_BOOK     = 'BOOK'
MSG_CANCEL   = 'CANCEL'
MSG_MODIFY   = 'MODIFY'
MSG_RESPONSE = 'RESPONSE'

# ─────────────────────────────────────────────
# 2. Response Status Codes (Task 6)
# ─────────────────────────────────────────────
STAT_SUCCESS       = 'SUCCESS'
STAT_CONFLICT      = 'CONFLICT'
STAT_NOT_FOUND     = 'SLOT_NOT_FOUND'
STAT_ALT_SUGGESTED = 'ALTERNATIVE_SUGGESTED'
STAT_ERROR         = 'ERROR'

# ─────────────────────────────────────────────
# 3. Encoding — dict → bytes (Task 3)
# ─────────────────────────────────────────────
def encode_message(msg_dict):
    """
    Serializes a dictionary to newline-terminated JSON bytes for socket transmission.
    Raises TypeError if input is not a dict.
    Raises ValueError if the dict cannot be serialized.
    """
    if not isinstance(msg_dict, dict):
        raise TypeError(f"encode_message expects a dict, got {type(msg_dict).__name__}")
    try:
        return (json.dumps(msg_dict) + '\n').encode('utf-8')
    except (TypeError, ValueError) as e:
        raise ValueError(f"Message could not be serialized: {e}") from e

# ─────────────────────────────────────────────
# 4. Decoding — bytes → dict (Task 4)
# ─────────────────────────────────────────────
def decode_message(raw_bytes):
    """
    Deserializes incoming bytes back to a Python dictionary.
    Raises TypeError if input is not bytes.
    Raises ValueError if payload is empty or not valid JSON.
    """
    if not isinstance(raw_bytes, bytes):
        raise TypeError(f"decode_message expects bytes, got {type(raw_bytes).__name__}")

    text = raw_bytes.decode('utf-8').strip()

    if not text:
        raise ValueError("decode_message received an empty payload")

    try:
        msg = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"Malformed JSON: {e}") from e

    if not isinstance(msg, dict):
        raise ValueError(f"Decoded JSON is not an object, got {type(msg).__name__}")

    return msg

# ─────────────────────────────────────────────
# 5. MessageBuffer — solves TCP stream boundary problem (Task 5)
# ─────────────────────────────────────────────
class MessageBuffer:
    """
    Accumulates raw bytes from socket recv() calls and yields
    complete messages delimited by newlines.

    Why this is needed:
        TCP is a stream — a single recv() may return half a message,
        two messages joined together, or anything in between.
        Without this buffer, the server will randomly misparse messages.

    Usage (inside server/client recv loop):
        buf = MessageBuffer()
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            for msg in buf.feed(chunk):
                handle(msg)
    """

    def __init__(self):
        self._buffer = b""

    def feed(self, chunk):
        """
        Feed a raw chunk from the socket.
        Returns a list of fully decoded message dicts (may be empty).
        Malformed messages are skipped without crashing.
        """
        self._buffer += chunk
        messages = []

        while b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
            if not line.strip():
                continue  # skip blank lines
            try:
                messages.append(decode_message(line))
            except (TypeError, ValueError):
                pass  # skip malformed messages, don't crash the handler

        return messages

    def clear(self):
        """Reset buffer on client disconnect."""
        self._buffer = b""

# ─────────────────────────────────────────────
# 6. Request Helpers — used by Student 4 (client.py)
# ─────────────────────────────────────────────
def create_request(msg_type, **kwargs):
    """Generic request builder. Used by the client to send any request."""
    return {"type": msg_type, **kwargs}

def make_view_request(client_id):
    return create_request(MSG_VIEW, client_id=client_id)

def make_book_request(client_id, slot):
    return create_request(MSG_BOOK, client_id=client_id, slot=slot)

def make_cancel_request(client_id, slot):
    return create_request(MSG_CANCEL, client_id=client_id, slot=slot)

def make_modify_request(client_id, old_slot, new_slot):
    return create_request(MSG_MODIFY, client_id=client_id, old_slot=old_slot, new_slot=new_slot)

# ─────────────────────────────────────────────
# 7. Response Helpers — used by Student 1 (server.py)
# ─────────────────────────────────────────────
def create_response(status, message, data=None):
    """Generic response builder. Used by the server to reply to any request."""
    return {"type": MSG_RESPONSE, "status": status, "message": message, "data": data}

def make_success_response(message, data=None):
    return create_response(STAT_SUCCESS, message, data)

def make_conflict_response(slot):
    return create_response(STAT_CONFLICT, f"Slot {slot} is already booked.", data={"slot": slot})

def make_alternative_response(requested_slot, alternatives):
    return create_response(
        STAT_ALT_SUGGESTED,
        f"Slot {requested_slot} is taken. Here are alternatives.",
        data={"requested_slot": requested_slot, "alternatives": alternatives}
    )

def make_not_found_response(slot):
    return create_response(STAT_NOT_FOUND, f"Slot {slot} does not exist.", data={"slot": slot})

def make_error_response(message):
    return create_response(STAT_ERROR, message)