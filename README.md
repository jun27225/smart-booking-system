# Smart Booking System

A client–server booking system written in Python. A TCP server manages booking slots, and clients can view, book, cancel and modify bookings. Both the server and the client have a PyQt6 GUI.

## Structure

| Path | Purpose |
|------|---------|
| `server.py` | TCP server (127.0.0.1:5000), handles each client in its own thread |
| `client.py` | `BookingClient` – connection and requests used by the GUI |
| `booking_manager.py` | Booking logic (slots, book / cancel / modify) |
| `shared/protocol.py` | Message types and encode / decode helpers shared by both sides |
| `gui/server_gui.py` | Server GUI |
| `gui/client_gui.py` | Client GUI |

## Requirements

- Python 3.11+
- PyQt6 (`pip install -r requirements.txt`)

## Run

Start the server GUI first, then one or more client GUIs (from the project root):

```powershell
python -m gui.server_gui
python -m gui.client_gui
```

## Demo

A short video demo of the project: [demo/demo.mp4](demo/demo.mp4)
