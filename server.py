import socket
import threading
import logging

from booking_manager import BookingManager
from shared.protocol import (
    MSG_VIEW, MSG_BOOK, MSG_CANCEL, MSG_MODIFY,
    encode_message, decode_message,
    make_error_response, MessageBuffer
)

# ─────────────────────────────────────────────
# Server Configuration
# ─────────────────────────────────────────────
HOST = '127.0.0.1'
PORT = 5000

# ─────────────────────────────────────────────
# Logging Configuration
# ─────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(threadName)s : %(message)s'
)

# ─────────────────────────────────────────────
# Request Dispatcher
# ─────────────────────────────────────────────
def process_request(msg, client_id, manager):
    """
    Routes an incoming message to the correct BookingManager method.
    Returns a response dict ready to be encoded and sent back.
    """
    msg_type = msg.get("type")

    if msg_type == MSG_VIEW:
        return manager.get_all_slots()

    elif msg_type == MSG_BOOK:
        slot = msg.get("slot")
        if not slot:
            return make_error_response("BOOK request missing 'slot' field.")
        return manager.book_slot(client_id, slot)

    elif msg_type == MSG_CANCEL:
        slot = msg.get("slot")
        if not slot:
            return make_error_response("CANCEL request missing 'slot' field.")
        return manager.cancel_booking(client_id, slot)

    elif msg_type == MSG_MODIFY:
        old_slot = msg.get("old_slot")
        new_slot = msg.get("new_slot")
        if not old_slot or not new_slot:
            return make_error_response("MODIFY request missing 'old_slot' or 'new_slot'.")
        return manager.modify_booking(client_id, old_slot, new_slot)

    else:
        return make_error_response(f"Unknown message type: '{msg_type}'.")


# ─────────────────────────────────────────────
# Client Handler — runs in its own thread
# ─────────────────────────────────────────────
def handle_client(conn, addr, manager):
    """
    Handles the full lifecycle of one connected client.
    Spawned as a daemon thread — one per client connection.
    """
    client_id = f"{addr[0]}:{addr[1]}"
    logging.info(f"Client connected: {addr}")

    buf = MessageBuffer()

    try:
        while True:
            chunk = conn.recv(4096)

            # Empty chunk means client disconnected cleanly
            if not chunk:
                logging.info(f"Client disconnected: {addr}")
                break

            # Feed raw bytes — buffer handles TCP stream boundaries
            # and decodes only complete newline-delimited messages
            for msg in buf.feed(chunk):
                try:
                    response = process_request(msg, client_id, manager)
                    conn.sendall(encode_message(response))
                    logging.info(f"Handled '{msg.get('type')}' from {addr}")

                except Exception as e:
                    logging.error(f"Request error from {addr}: {e}")
                    conn.sendall(encode_message(make_error_response(str(e))))

    except ConnectionResetError:
        logging.warning(f"Client {addr} disconnected abruptly.")
    except Exception as e:
        logging.error(f"Connection error with {addr}: {e}")
        try:
            conn.sendall(encode_message(make_error_response(str(e))))
        except Exception:
            pass
    finally:
        buf.clear()
        conn.close()
        logging.info(f"Connection closed: {addr}")


# ─────────────────────────────────────────────
# Server Entry Point
# ─────────────────────────────────────────────
def start_server():
    """
    Creates the TCP socket, binds to the port, and enters the
    accept loop. Spawns a named daemon thread per client connection.
    """
    manager = BookingManager()

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((HOST, PORT))
    server_socket.listen()

    logging.info(f"Server started on {HOST}:{PORT}")

    try:
        while True:
            conn, addr = server_socket.accept()

            thread = threading.Thread(
                target=handle_client,
                args=(conn, addr, manager),
                daemon=True,
                name=f"Client-{addr}"   # your idea — makes logs readable
            )
            thread.start()

            logging.info(f"Active Clients: {threading.active_count() - 1}")

    except KeyboardInterrupt:
        logging.info("Server shutting down...")
    finally:
        server_socket.close()


# ─────────────────────────────────────────────
# Main Entry Point
# ─────────────────────────────────────────────
if __name__ == "__main__":
    start_server()