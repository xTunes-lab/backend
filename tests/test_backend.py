"""Run from the repository root with python -m pytest tests/test_backend.py. No real media library is used."""

import io
import json
import plistlib
import sqlite3
import struct
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from mutagen.mp4 import MP4

from src.lib.audio.audio_file_manager import ITUNES_AUDIO_INNER_PATH
from src.lib.database.database_manager import DATABASE_NAME
from src.lib.entities.itunes_exports import XmlTrackInfo
from src.lib.entities.metadata import ExchangeMetaInfo, PlaylistInfoLite
from src.web.app import app
from src.web.routers import library, notification

# Metadata-only MP4 with a padding box. No audio packets.
DATA = (
    Path(__file__).with_name("empty.m4a").read_bytes()
    + struct.pack(">I4s", 16384, b"free")
    + bytes(16376)
)
META = dict(
    artistId=7,
    collectionId=8,
    artistName="Test",
    collectionName="Album",
    trackCount=1,
    releaseDate="2024-01-01T00:00:00Z",
    primaryGenreName="QA",
    artworkUrl100="https://example.invalid/100x100",
    trackName="Changed",
    trackId=123,
    trackNumber=1,
    discNumber=1,
    discCount=1,
)
COVER = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
REL = "Test/Album/01 Fixture.m4a"


@pytest.fixture
def c(tmp_path, monkeypatch):
    library.library = None

    def no_net(*a, **k):
        raise AssertionError("Unexpected external request")

    monkeypatch.setattr("requests.sessions.Session.request", no_net)
    (tmp_path / ITUNES_AUDIO_INNER_PATH).mkdir(parents=True)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client
    library.library = None


def ok(r):
    assert r.status_code == 200, (r.status_code, r.text[:180])
    return r.json()


def setup(c, path):
    ok(c.post("/create_library", json={"path": str(path)}))
    return library.library.db_manager


def meta(c):
    return ok(c.post("/get_meta_info_by_id", json={"id": 1}))


def lists(c):
    return ok(c.get("/get_all_playlists"))


def current(c):
    return next((p for p in lists(c) if p["name"] == "@current_playing"), None)


@pytest.fixture
def db(c, tmp_path):
    m = setup(c, tmp_path)
    m.add_music(
        ExchangeMetaInfo(
            title="Fixture",
            album_name="Album",
            album_artist="Test",
            artists=["Test"],
            file_path=REL,
            genre="QA",
            track_number=1,
            track_count=1,
            play_count=2,
        )
    )
    return m


@pytest.fixture
def container(db, tmp_path):
    f = tmp_path / ITUNES_AUDIO_INNER_PATH / REL
    f.parent.mkdir(parents=True)
    f.write_bytes(DATA)
    return f


def test_openapi(c):
    paths = ok(c.get("/openapi.json"))["paths"]
    required = {
        "/load_library": ["post"],
        "/create_library": ["post"],
        "/import_from_itunes": ["post"],
        "/get_all_song_info_lite": ["get"],
        "/get_all_playlists": ["get"],
        "/get_meta_info_by_id": ["post"],
        "/get_all_meta_info": ["get"],
        "/get_recent_added": ["get"],
        "/download_music_by_id": ["post"],
        "/organize_audio_files": ["post"],
        "/get_ids_by_artist": ["get"],
        "/get_ids_by_album": ["get"],
        "/get_ids_by_genre": ["get"],
        "/get_music_stream_by_abs_path": ["get"],
        "/get_music_stream": ["get"],
        "/get_music_stream_by_id": ["get"],
        "/update_album_picture": ["post"],
        "/update_meta_info": ["post"],
        "/sync_single": ["post"],
        "/delete_song": ["post"],
        "/get_audio_meta_info": ["post"],
        "/add_song": ["post"],
        "/update_audio_meta": ["post"],
        "/search_album": ["post"],
        "/search_song": ["post"],
        "/update_playlist": ["post"],
        "/delete_playlist": ["post"],
        "/add_music_from_sharing_link": ["post"],
        "/download_music_bundle_by_id": ["get"],
        "/import_from_bundle": ["post"],
    }
    for path, methods in required.items():
        assert set(methods) <= paths[path].keys()


def test_create(c, tmp_path):
    setup(c, tmp_path)
    assert (tmp_path / DATABASE_NAME).is_file() and current(c)["song_ids"] == []


def test_load_existing(c, db, tmp_path):
    ok(c.post("/load_library", json={"path": str(tmp_path)}))
    assert meta(c)["title"] == "Fixture"


def test_load_missing_for_frontend(c, tmp_path):
    assert c.post("/load_library", json={"path": str(tmp_path)}).status_code == 404


def test_duplicate_create(c, db, tmp_path):
    r = c.post("/create_library", json={"path": str(tmp_path)})
    assert r.status_code in (400, 409, 422)


def test_plain_directory_atomicity(c, tmp_path):
    p = tmp_path / "blank"
    p.mkdir()
    r = c.post("/create_library", json={"path": str(p)})
    assert r.status_code == 200 or (
        400 <= r.status_code < 500 and not (p / DATABASE_NAME).exists()
    ), (r.status_code, (p / DATABASE_NAME).exists())


def test_failed_switch_preserves_library(c, db, tmp_path):
    c.post("/load_library", json={"path": str(tmp_path / "missing")})
    assert meta(c)["id"] == 1


def test_import_fresh(c, tmp_path):
    setup(c, tmp_path)
    track = {
        "Track ID": 1,
        "Name": "Fixture",
        "Artist": "Test",
        "Album": "Album",
        "Album Artist": "Test",
        "Genre": "QA",
        "Bit Rate": 128,
        "Date Added": datetime(2025, 1, 1),
        "Date Modified": datetime(2025, 1, 1),
        "File Folder Count": 1,
        "Library Folder Count": 1,
        "Location": "file:///Music/Test/Album/01%20Fixture.m4a",
        "Persistent ID": "0000000000000001",
        "Sample Rate": 44100,
        "Size": len(DATA),
        "Total Time": 0,
        "Track Type": "File",
    }
    XmlTrackInfo.model_validate(track).to_exchange_meta_info()
    xml = plistlib.dumps({"Tracks": {"1": track}, "Playlists": []})
    ok(
        c.post(
            "/import_from_itunes",
            files={"file": ("sample.xml", xml, "application/xml")},
        )
    )
    assert meta(c)["title"] == "Fixture"


def test_missing_reserved_queue(c, tmp_path):
    with sqlite3.connect(tmp_path / DATABASE_NAME) as con:
        con.executescript(Path(__file__).with_name("legacy.sql").read_text())
    ok(c.post("/load_library", json={"path": str(tmp_path)}))
    assert current(c) is not None


@pytest.mark.parametrize(
    "url,expected",
    [
        ("get_ids_by_artist", "Test"),
        ("get_ids_by_album", "Album"),
        ("get_ids_by_genre", "QA"),
        ("get_recent_added", "Album"),
        ("get_all_meta_info", "Fixture"),
        ("get_all_song_info_lite", "date_modified"),
        ("get_all_playlists", "@current_playing"),
    ],
)
def test_browse(c, db, url, expected):
    data = ok(c.get("/" + url))
    assert expected in str(data) and "1" in str(data)


def test_audio_id(c, container):
    r = c.get("/get_music_stream_by_id?id=1")
    assert r.status_code == 200 and r.content == DATA


def test_range(c, container):
    r = c.get("/get_music_stream_by_id?id=1", headers={"Range": "bytes=8-31"})
    assert (
        r.status_code == 206
        and r.content == DATA[8:32]
        and r.headers["content-range"] == f"bytes 8-31/{len(DATA)}"
    )


def test_relative(c, container):
    assert (
        c.get("/get_music_stream", params={"file_relative_path": REL}).content == DATA
    )


def test_absolute_fixture(c, container):
    assert (
        c.get(
            "/get_music_stream_by_abs_path", params={"file_path": str(container)}
        ).content
        == DATA
    )


def test_missing_stream_id(c, db):
    assert c.get("/get_music_stream_by_id?id=999").status_code == 404


def test_sync(c, container):
    ok(c.post("/sync_single", json={"id": 1}))
    assert meta(c)["sample_rate"] == 44100


def test_field_saved(c, db):
    ok(c.post("/update_meta_info", json={"id": 1, "rating": 80}))
    assert meta(c)["rating"] == 80


def test_save_frontend_response(c, db):
    result = ok(c.post("/update_meta_info", json={"id": 1, "rating": 80}))
    assert result.get("id") == 1 and result.get("rating") == 80, result


def test_organize_frontend(c, db):
    result = ok(c.post("/organize_audio_files"))
    assert {"updated", "unchanged", "failed"} <= set(result)


def test_picture(c, db):
    ok(c.post("/update_album_picture", json={"id": 1, "picture": COVER}))
    assert meta(c)["covers"]


def test_queue_persists(c, db, tmp_path):
    p = current(c)
    p["song_ids"] = [1]
    ok(c.post("/update_playlist", json=p))
    ok(c.post("/load_library", json={"path": str(tmp_path)}))
    assert current(c)["song_ids"] == [1]


def test_delete_playlist(c, db):
    db.add_playlist(PlaylistInfoLite(id=None, name="Test list", song_ids=[1]))
    pid = next(p["id"] for p in lists(c) if p["name"] == "Test list")
    ok(c.post("/delete_playlist", params={"id": pid}))
    assert not any(p["name"] == "Test list" for p in lists(c))


def test_delete_protected(c, db):
    r = c.post("/delete_playlist", params={"id": current(c)["id"]})
    assert current(c) and 400 <= r.status_code < 500, r.status_code


def test_delete_song(c, db):
    ok(c.post("/delete_song", json={"id": 1}))
    assert db.count_music() == 0


def test_delete_removes_from_queue(c, db):
    ok(c.post("/update_playlist", json=dict(current(c), song_ids=[1])))
    ok(c.post("/delete_song", json={"id": 1}))
    assert current(c)["song_ids"] == []


def test_socket(c, db):
    with c.websocket_connect("/notifications") as ws:
        assert len(notification.music_update_manager.pool) == 1
        ws.send_text("ping")
    assert not notification.music_update_manager.pool


@pytest.mark.parametrize("kind", ["song", "album"])
def test_search_offline(c, kind):
    with patch("src.lib.utils.itunes_search._search", return_value=[META]) as stub:
        result = ok(
            c.post("/search_" + kind, json={"name": "Fixture", "artist": "Test"})
        )
        assert stub.call_count == 1 and result[0]["album_name"] == "Album"


def upload(c, path):
    with patch(
        "src.lib.utils.artwork_helper.ArtworkHelper.artwork_to_base64",
        return_value=COVER,
    ):
        return c.post(
            path,
            files={"file": ("sample.m4a", DATA, "audio/mp4")},
            data={"info": json.dumps(META)},
        )


def test_read_tags(c):
    r = ok(
        c.post(
            "/get_audio_meta_info", files={"file": ("sample.m4a", DATA, "audio/mp4")}
        )
    )
    assert r["title"] == "Fixture" and r["sample_rate"] == 44100


def test_write_tags(c):
    r = upload(c, "/update_audio_meta")
    assert r.status_code == 200
    assert MP4(io.BytesIO(r.content))["©nam"] == ["Changed"]


def test_add(c, tmp_path):
    setup(c, tmp_path)
    ok(upload(c, "/add_song"))
    assert meta(c)["title"] == "Changed"


def test_bundle_export(c, container):
    r = c.get("/download_music_bundle_by_id?id=1")
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        assert (
            json.loads(z.read("info.json"))["title"] == "Fixture"
            and z.read(container.name) == DATA
        )


def test_bundle_import(c, container, tmp_path):
    data = c.get("/download_music_bundle_by_id?id=1").content
    dest = tmp_path / "other"
    (dest / ITUNES_AUDIO_INNER_PATH).mkdir(parents=True)
    setup(c, dest)
    ok(
        c.post(
            "/import_from_bundle",
            files={"bundle": ("data.zip", data, "application/zip")},
        )
    )
    assert meta(c)["title"] == "Fixture"


def test_bundle_invalid(c, db):
    assert (
        c.post(
            "/import_from_bundle", files={"bundle": ("broken.zip", b"not a zip")}
        ).status_code
        == 400
    )


def test_download_not_null(c, container):
    r = c.post("/download_music_by_id", json={"id": 1})
    assert r.status_code == 200 and r.content not in (b"", b"null")


def test_share_not_null(c, container):
    r = c.post("/add_music_from_sharing_link?id=1")
    assert 400 <= r.status_code < 500 or (
        r.status_code == 200 and r.content not in (b"", b"null")
    )


def test_connected_share(c, container, tmp_path):
    origin = "https://library.example"
    path = "/download_music_bundle_by_id?id=1"
    data = c.get(path).content
    dest = tmp_path / "other"
    dest.mkdir()
    setup(c, dest)
    endpoint = "/add_music_from_sharing_link"
    body = {"url": origin + path}
    with (
        patch(
            "socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]
        ),
        patch("urllib3.HTTPSConnectionPool") as pool,
    ):
        fetch = pool.return_value.__enter__.return_value.request
        response = fetch.return_value.__enter__.return_value
        response.status = 302
        assert c.post(endpoint, json=body).status_code == 502
        response.status = 200
        response.stream.return_value = [data]
        ok(c.post(endpoint, json=body))
        assert pool.call_args.args[0] == "93.184.216.34"
        assert pool.call_args.kwargs["server_hostname"] == "library.example"
        assert fetch.call_args.kwargs["redirect"] is False
        assert meta(c)["title"] == "Fixture"
        assert c.post(endpoint, json=body).status_code == 409


def test_organize_tracks(c, db, container):
    db.patch_music(1, {"title": "Renamed"})
    target = container.with_name("01 Renamed.m4a")
    target.write_bytes(b"existing")
    assert ok(c.post("/organize_audio_files"))["failed"]
    assert target.read_bytes() == b"existing" and container.exists()
    target.unlink()
    assert ok(c.post("/organize_audio_files"))["updated"] == 1
    assert target.read_bytes() == DATA and not container.exists()
    assert ok(c.post("/organize_audio_files"))["unchanged"] == 1


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "192.168.1.2", "[::1]", "169.254.169.254"]
)
def test_private_share_rejected(c, db, host):
    url = f"https://{host}/download_music_bundle_by_id?id=1"
    assert c.post("/add_music_from_sharing_link", json={"url": url}).status_code == 403
