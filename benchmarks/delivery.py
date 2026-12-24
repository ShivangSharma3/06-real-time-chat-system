"""Measure sequential sender-to-recipient latency on an isolated local server."""
import argparse
import json
import statistics
import time
from uuid import uuid4

from websockets.sync.client import connect


def receive(socket, condition):
    deadline = time.monotonic() + 10
    while True:
        event = json.loads(socket.recv(timeout=max(0, deadline - time.monotonic())))
        if event["type"] == "error":
            raise RuntimeError(event["message"])
        if condition(event):
            return event


def send(socket, **data):
    socket.send(json.dumps(data))


def run(url):
    names = ["test_" + uuid4().hex[:10] for _ in range(2)]
    with connect(url) as sender, connect(url) as receiver:
        for socket, name in zip((sender, receiver), names):
            send(socket, type="register", name=name, password=uuid4().hex)
            receive(socket, lambda event: event["type"] == "state")
        send(sender, type="create", people=[names[1]])
        room = receive(sender, lambda e: e.get("room"))["room"]
        receive(receiver, lambda e: e.get("rooms"))
        send(receiver, type="open", room=room)
        receive(receiver, lambda e: e.get("room") == room)
        samples = []
        for index in range(50):
            nonce = str(index)
            start = time.perf_counter()
            send(sender, type="send", room=room, body="benchmark", nonce=nonce)
            receive(receiver, lambda e: e.get("messages") and e["messages"][-1]["nonce"] == nonce)
            samples.append((time.perf_counter() - start) * 1000)
            receive(sender, lambda e: e["type"] == "ack" and e["nonce"] == nonce)
        print(f"50 deliveries · median {statistics.median(samples):.2f} ms · p95 {sorted(samples)[47]:.2f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8005)
    run(f"ws://127.0.0.1:{parser.parse_args().port}/ws")
