import hashlib
import hmac
import re
import secrets
import time
from contextlib import contextmanager

from sqlalchemy import create_engine, delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Base, Member, Message, Presence, Room, User


def now():
    return int(time.time() * 1000)


def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1).hex()


def serialize(message):
    return {k: getattr(message, k) for k in ("id", "author", "body", "sent", "nonce")}


class Store:
    def __init__(self, url):
        self.engine = create_engine(url, pool_pre_ping=True)
        Base.metadata.create_all(self.engine)

    @contextmanager
    def write(self):
        with Session(self.engine) as db, db.begin():
            if self.engine.dialect.name == "sqlite":
                db.execute(text("BEGIN IMMEDIATE"))
            yield db

    def connect(self, sid, name, password, register):
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_]{2,24}", name):
            raise ValueError("Use 2–24 letters, numbers or underscores for your username.")
        name = name.lower()
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            raise ValueError("Use a password with 8–128 characters.")
        if register:
            salt = secrets.token_bytes(16)
            encoded = salt.hex() + ":" + digest(password, salt)
            try:
                with self.write() as db:
                    db.add(User(name=name, password=encoded))
            except IntegrityError:
                raise ValueError("Username taken. Sign in or choose a different name.") from None
        else:
            with Session(self.engine) as db:
                account = db.get(User, name)
                if not account:
                    raise ValueError("Check your username and password.")
                salt, expected = account.password.split(":")
                if not hmac.compare_digest(digest(password, bytes.fromhex(salt)), expected):
                    raise ValueError("Check your username and password.")
        with self.write() as db:
            db.add(Presence(session=sid, name=name, heartbeat=now()))
        return name

    def disconnect(self, sid):
        with self.write() as db:
            db.execute(delete(Presence).where(Presence.session == sid))

    def create(self, name, people, title):
        if not isinstance(people, list) or not all(isinstance(p, str) for p in people):
            raise ValueError("Choose participants.")
        names = sorted(set(people) | {name})
        if not 2 <= len(names) <= 20:
            raise ValueError("Select 1–19 other people.")
        pair = "|".join(names) if len(names) == 2 else None
        if not pair and (not isinstance(title, str) or not 1 <= len(title.strip()) <= 48):
            raise ValueError("Enter a group name of up to 48 characters.")
        try:
            with self.write() as db:
                if pair:
                    existing = db.scalar(select(Room.id).where(Room.pair == pair))
                    if existing:
                        return existing
                if any(db.get(User, person) is None for person in names):
                    raise ValueError("Unknown participant.")
                room = Room(pair=pair, title="" if pair else title.strip())
                db.add(room)
                db.flush()
                for person in names:
                    db.add(Member(room=room.id, name=person))
                return room.id
        except IntegrityError:
            if pair:
                with Session(self.engine) as db:
                    existing = db.scalar(select(Room.id).where(Room.pair == pair))
                    if existing:
                        return existing
            raise

    def action(self, sid, name, event):
        kind = event.get("type")
        room = event.get("room")
        with self.write() as db:
            if kind == "ping":
                db.execute(update(Presence).where(Presence.session == sid).values(heartbeat=now()))
                return
            if type(room) is not int or not db.get(Member, (room, name)):
                raise ValueError("Chat unavailable.")
            if kind == "send":
                body, nonce = event.get("body"), event.get("nonce")
                if not isinstance(body, str) or not 1 <= len(body.strip()) <= 2000:
                    raise ValueError("Enter 1–2,000 characters.")
                if not isinstance(nonce, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", nonce):
                    raise ValueError("Invalid message identifier.")
                # Serialize inserts per room to keep read cursors in commit order.
                db.execute(select(Room.id).where(Room.id == room).with_for_update())
                old = db.scalar(select(Message).where(Message.author == name, Message.nonce == nonce))
                if old and (old.body != body.strip() or old.room != room):
                    raise ValueError("Message identifier already used.")
                if not old:
                    db.add(Message(room=room, author=name, body=body.strip(), sent=now(), nonce=nonce))
                db.execute(update(Presence).where(Presence.session == sid).values(typing_until=0))
            elif kind == "read":
                last = event.get("last")
                message = db.get(Message, last) if type(last) is int else None
                if not message or message.room != room:
                    raise ValueError("Invalid read cursor.")
                db.execute(update(Member).where(Member.room == room, Member.name == name,
                                                 Member.seen < last).values(seen=last))
            elif kind == "typing":
                db.execute(update(Presence).where(Presence.session == sid).values(
                    typing_room=room, typing_until=now()+3000 if event.get("on") else 0))
            else:
                raise ValueError("Unknown action.")

    def snapshot(self, name, selected, size):
        with Session(self.engine) as db:
            current = now()
            online = db.scalars(select(Presence).where(Presence.heartbeat > current-30000)).all()
            users = list(db.scalars(select(User.name).order_by(User.name)))
            rooms = []
            messages = []
            more = False
            for member in db.scalars(select(Member).where(Member.name == name)):
                room = db.get(Room, member.room)
                members = dict(db.execute(select(Member.name, Member.seen).where(Member.room == room.id)).all())
                query = select(Message).where(Message.room == room.id).order_by(Message.id.desc())
                latest = db.scalar(query.limit(1))
                unread = db.scalar(select(func.count()).select_from(Message).where(
                    Message.room == room.id, Message.id > member.seen, Message.author != name))
                rooms.append(dict(id=room.id, title=room.title or next(p for p in members if p != name),
                                  group=bool(room.title), members=members, unread=unread,
                                  latest=serialize(latest) if latest else None))
                if room.id == selected:
                    rows = db.scalars(query.limit(size + 1)).all()
                    more = len(rows) > size
                    messages = [serialize(m) for m in reversed(rows[:size])]
            rooms.sort(key=lambda r: (r["latest"] or {}).get("id", 0), reverse=True)
            typing = sorted({x.name for x in online if x.name != name and x.typing_room == selected
                             and x.typing_until > current and any(r["id"] == selected for r in rooms)})
            return dict(type="state", users=users, online=sorted({x.name for x in online}),
                        rooms=rooms, messages=messages, room=selected, more=more, typing=typing)
