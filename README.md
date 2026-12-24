# Threadline · Real-time chat

Exchange direct and group messages in a browser. FastAPI handles persistent WebSocket connections, SQLAlchemy stores conversations and read positions, and optional Redis Pub/Sub connects application instances.

## Run locally

Use Python 3.11 or later in the project root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn core.main:app --port 8005
```

1. Open [Threadline](http://127.0.0.1:8005/ui/) in two tabs. Register a different local test username in each tab using a password of at least eight characters.
2. Choose **New chat** in the first tab, select the second account and click **Start chat**. Open the conversation in the second tab.
3. Type a message, then press Enter to send or Shift+Enter for a new line. Watch the typing indicator and read receipt.
4. Register a third account in another tab. Choose two contacts and enter a group name.
5. Sign out in one tab, send another message from a different tab, then sign back in to see unread messages.

Usernames are case-insensitive. A tab keeps login details in memory to reconnect. Reloading requires signing in again. Local accounts, messages and read positions persist in `chat.db`. Use test data and keep this learning service on a trusted machine.

## Architecture

```mermaid
flowchart LR
  BrowserA <-->|WebSocket| ServerA[FastAPI]
  BrowserB <-->|WebSocket| ServerB[FastAPI]
  ServerA --> SQL[(Shared SQL database)]
  ServerB --> SQL
  ServerA <--> Redis[Optional Redis Pub/Sub]
  ServerB <--> Redis
```

Run `docker compose up --build` for PostgreSQL and Redis on the same API port. The default Docker configuration runs one app process. For multiple app processes, share DATABASE_URL and REDIS_URL and initialize the database before adding replicas. The native SQLite setup is intended for one server. Redis carries refresh signals. Reconnecting clients load history from SQL.

| Interface | Purpose |
| --- | --- |
| /ui/ | Browser chat |
| GET /health | Process status and local connection count |
| /ws | WebSocket session, authentication, room selection, messages, typing and reads |

The first socket frame is a JSON object with type `register` or `login`, name and password. A successful connection receives `welcome` and `state`. Use `create` with a people array and optional title, then `send` with room, body and a unique nonce. The server acknowledges committed messages. History initially returns 50 messages. Each `more` request expands the visible window by 50.

## Development

| Path | Responsibility |
| --- | --- |
| core/main.py | ASGI entry point |
| chat/api.py | Socket protocol, lifecycle and static frontend |
| chat/models.py | SQL tables and indexes |
| chat/store.py | Registration, login, membership checks, history and read positions |
| chat/events.py | Local and Redis refresh signals |
| frontend/ | HTML, CSS and browser WebSocket client |
| tests/unit/ and tests/integration/ | Persistence, permissions and WebSocket tests |
| benchmarks/delivery.py | Two-client delivery measurement |

Run `python -m pytest -q`. For a benchmark, start a separate disposable instance using `DATABASE_URL=sqlite:///benchmark.db python -m uvicorn core.main:app --port 8105`. In a second activated terminal run `python -m benchmarks.delivery --port 8105`. This creates two test accounts and sends 50 sequential messages. Timing includes the local socket, database commit and recipient refresh.

This lab sends full conversation snapshots and lists registered usernames. It is designed for small groups. Public deployments need TLS, origin controls, login throttling, abuse reporting and a data retention policy. Messages are stored as readable text.
