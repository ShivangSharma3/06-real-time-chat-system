import pytest
from chat.store import Store


@pytest.fixture
def store(tmp_path):
    db = Store(f"sqlite:///{tmp_path}/test.db")
    for name in ["alice", "bob", "cara"]:
        db.connect(name, name, "test-only", True)
    yield db
    db.engine.dispose()


def test_direct_pair_and_group(store):
    first = store.create("alice", ["bob"], "")
    assert store.create("bob", ["alice"], "") == first
    group = store.create("alice", ["bob", "cara"], "Team")
    assert store.snapshot("cara", group, 50)["rooms"][0]["title"] == "Team"


def test_membership(store):
    room = store.create("alice", ["bob"], "")
    with pytest.raises(ValueError):
        store.action("cara", "cara", {"type": "send", "body": "Hi", "room": room, "nonce":"1"})
    assert store.snapshot("cara", room, 50)["rooms"] == []


def test_replay_and_unread(store):
    room = store.create("alice", ["bob"], "")
    msg = {"type": "send", "body":"hello", "nonce":"1", "room":room}
    for _ in range(2):
        store.action("alice", "alice", msg)
    state = store.snapshot("bob", room, 50)
    assert len(state["messages"]) == state["rooms"][0]["unread"] == 1
    store.action("bob", "bob", {"type":"read", "room":room, "last":state["messages"][0]["id"]})
    assert store.snapshot("bob", room, 50)["rooms"][0]["unread"] == 0


def test_history(store):
    room = store.create("alice", ["bob"], "")
    for i in range(52):
        store.action("alice", "alice", {"type":"send","room":room,"nonce":str(i),"body":str(i)})
    state = store.snapshot("bob", room, 50)
    assert state["more"] and state["messages"][0]["body"] == "2"
    assert len(store.snapshot("bob", room, 100)["messages"]) == 52


def test_login(store):
    with pytest.raises(ValueError):
        store.connect("bad", "alice", "bad-password", False)
    with pytest.raises(ValueError):
        store.connect("bad", "ALICE", "test-only", True)
