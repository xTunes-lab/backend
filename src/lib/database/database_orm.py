from datetime import datetime
from sqlalchemy import (
    Boolean,
    Column,
    Integer,
    String,
    JSON,
    Double,
    DateTime,
)
from sqlalchemy.orm.decl_api import DeclarativeBase
from sqlalchemy.orm import Mapped, mapped_column


# Create a base class for declarative class definitions
class Base(DeclarativeBase):
    pass


class MusicData:
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    album_artist: Mapped[str | None] = mapped_column(String)
    album_name: Mapped[str | None] = mapped_column(String)
    artist_id: Mapped[list | None] = mapped_column(JSON)
    artists: Mapped[list | None] = mapped_column(JSON)
    bit_rate: Mapped[int | None] = mapped_column(Integer)
    channels: Mapped[int | None] = mapped_column(Integer)
    codec: Mapped[str | None] = mapped_column(String)
    comment: Mapped[str | None] = mapped_column(String)
    compilation: Mapped[bool | None] = mapped_column(Boolean)
    composer_id: Mapped[list | None] = mapped_column(JSON)
    composers: Mapped[list | None] = mapped_column(JSON)
    content_id: Mapped[list | None] = mapped_column(JSON)
    copyright: Mapped[list | None] = mapped_column(JSON)
    covers: Mapped[list | None] = mapped_column(JSON)

    date_added: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    date_modified: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    disk_count: Mapped[int | None] = mapped_column(Integer)
    disk_number: Mapped[int | None] = mapped_column(Integer)
    duration: Mapped[float | None] = mapped_column(Double)
    external_identifier: Mapped[list | None] = mapped_column(JSON)
    file_path: Mapped[str | None] = mapped_column(String)
    genre: Mapped[str | None] = mapped_column(String)
    genre_id: Mapped[list | None] = mapped_column(JSON)
    itunes_store_kind: Mapped[list | None] = mapped_column(JSON)
    last_played_date: Mapped[datetime | None] = mapped_column(DateTime)
    lyrics: Mapped[list | None] = mapped_column(JSON)
    owner: Mapped[list | None] = mapped_column(JSON)

    play_count: Mapped[int] = mapped_column(Integer, default=0)

    pregenerated_audio_perception: Mapped[bool | None] = mapped_column(Boolean)
    purchase_date: Mapped[list | None] = mapped_column(JSON)
    purchased_apple_id: Mapped[list | None] = mapped_column(JSON)
    rating: Mapped[int | None] = mapped_column(Integer)
    release_date: Mapped[datetime | None] = mapped_column(DateTime)
    sample_rate: Mapped[int | None] = mapped_column(Integer)
    seller_storefront_id: Mapped[list | None] = mapped_column(JSON)
    skip_count: Mapped[int | None] = mapped_column(Integer)
    skip_date: Mapped[datetime | None] = mapped_column(DateTime)

    title: Mapped[str] = mapped_column(String, nullable=False)

    track_count: Mapped[int | None] = mapped_column(Integer)
    track_number: Mapped[int | None] = mapped_column(Integer)


class Music(Base, MusicData):
    __tablename__ = "music"


class DeletedMusic(Base, MusicData):
    __tablename__ = "deleted"


class Playlist(Base):
    __tablename__ = "playlist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, unique=True)
    song_ids: Mapped[list | None] = mapped_column(JSON)
    description: Mapped[str | None] = mapped_column(String)


# class Config(Base):
#     __tablename__ = "config"


# if __name__ == "__main__":
#     DeletedMusic.__table__.create(bind=self._engine, checkfirst=True)
