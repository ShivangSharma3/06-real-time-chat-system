"""Local WebSocket notifications with optional Redis fan-out."""
import asyncio
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError


class Events:
    def __init__(self, url):
        self.listeners = set()
        self.redis = Redis.from_url(url, socket_connect_timeout=1) if url else None
        self.channel = "chat:v1:changed"

    def wake(self):
        for listener in self.listeners:
            listener.set()

    async def notify(self):
        self.wake()
        if self.redis:
            try:
                await asyncio.wait_for(self.redis.publish(self.channel, "refresh"), 1)
            except (RedisError, TimeoutError):
                logging.warning("Redis unavailable. Using periodic refresh.")

    async def listen(self):
        while True:
            try:
                async with self.redis.pubsub() as bus:
                    await bus.subscribe(self.channel)
                    async for event in bus.listen():
                        if event["type"] == "message":
                            self.wake()
            except RedisError:
                await asyncio.sleep(2)
