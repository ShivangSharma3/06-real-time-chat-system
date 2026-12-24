from sqlalchemy import BigInteger, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    name: Mapped[str] = mapped_column(String(24), primary_key=True)
    password: Mapped[str]


class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    pair: Mapped[str | None] = mapped_column(unique=True)


class Member(Base):
    __tablename__ = "members"
    room: Mapped[int] = mapped_column(ForeignKey("rooms.id"), primary_key=True)
    name: Mapped[str] = mapped_column(ForeignKey("users.name"), primary_key=True)
    seen: Mapped[int] = mapped_column(default=0)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("author", "nonce"), Index("timeline", "room", "id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    room: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    author: Mapped[str]
    body: Mapped[str]
    nonce: Mapped[str]
    sent: Mapped[int] = mapped_column(BigInteger)


class Presence(Base):
    __tablename__ = "presence"
    session: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    heartbeat: Mapped[int] = mapped_column(BigInteger)
    typing_room: Mapped[int | None]
    typing_until: Mapped[int] = mapped_column(BigInteger, default=0)
