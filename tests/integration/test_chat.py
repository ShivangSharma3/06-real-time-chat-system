from fastapi.testclient import TestClient
from chat.api import create_app


def login(socket, name, kind="register"):
    socket.send_json({"type":kind, "name":name, "password":"local-test"})
    assert socket.receive_json()["type"] == "welcome"
    return socket.receive_json()


def test_offline_and_reconnect(tmp_path):
    url = f"sqlite:///{tmp_path}/chat.db"
    with TestClient(create_app(url, "")) as client:
        assert client.get("/ui/").status_code == 200
        with client.websocket_connect("/ws") as bob:
            login(bob, "bob")
        with client.websocket_connect("/ws") as alice:
            login(alice, "alice")
            alice.send_json({"type":"create", "people":["bob"]})
            room = alice.receive_json()["room"]
            alice.send_json({"type":"send","nonce":"m1","body":"hi","room":room})
            assert alice.receive_json()["type"] == "ack"
    with TestClient(create_app(url, "")) as client:
        with client.websocket_connect("/ws") as bob:
            state = login(bob, "bob", "login")
            assert state["rooms"][0]["unread"] == 1
            bob.send_json({"type":"open","room":room})
            assert bob.receive_json()["messages"][0]["body"] == "hi"


def test_invalid_session(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path}/chat.db", "")) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type":"send"})
            assert ws.receive_json()["type"] == "error"
