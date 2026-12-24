import os
import zipfile
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import requests
from fastapi import APIRouter, Depends, File, UploadFile, HTTPException
from fastapi.responses import StreamingResponse
from mutagen import MutagenError
from pydantic import BaseModel

from src.lib.audio.library_manager import LibraryManager
from src.lib.entities.contracts import OkResponse
from src.lib.entities.metadata import ExchangeMetaInfo
from src.web.routers.library import get_library
from src.web.routers.notification import notify_music_update

router = APIRouter(tags=["Sharing"])
MAX_BUNDLE = 110 * 1024 * 1024


class ShareLink(BaseModel):
    url: str


@router.post("/add_music_from_sharing_link")
def add_music_from_sharing_link(
    link: ShareLink, library: LibraryManager = Depends(get_library)
):
    """Import only from explicitly connected xTunes libraries, never arbitrary URLs."""
    origins = {
        item.strip().rstrip("/")
        for item in os.getenv("XTUNES_SHARE_ORIGINS", "").split(",")
        if item.strip()
    }
    try:
        parsed = urlsplit(link.url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        query = parse_qs(parsed.query, strict_parsing=True)
        [track] = query["id"]
        if (
            parsed.scheme not in ("http", "https")
            or parsed.username is not None
            or parsed.path != "/download_music_bundle_by_id"
            or parsed.fragment
            or set(query) != {"id"}
            or not track.isascii()
            or not track.isdigit()
            or int(track) < 1
        ):
            raise ValueError
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, "Expected an xTunes bundle link") from exc
    if origin not in origins:
        raise HTTPException(
            403, "Connect this xTunes library in XTUNES_SHARE_ORIGINS first"
        )
    payload = BytesIO()
    try:
        with requests.Session() as client:
            client.trust_env = False
            with client.get(
                origin + "/download_music_bundle_by_id",
                params={"id": int(track)},
                allow_redirects=False,
                stream=True,
                timeout=(5, 20),
            ) as response:
                if response.status_code != 200:
                    raise HTTPException(
                        502, "Connected library did not return a bundle"
                    )
                for block in response.iter_content(65536):
                    if payload.tell() + len(block) > MAX_BUNDLE:
                        raise HTTPException(413, "Bundle too large")
                    payload.write(block)
    except requests.RequestException as exc:
        raise HTTPException(502, "Connected library unavailable") from exc
    payload.seek(0)
    return import_bundle(payload, library)


@router.get("/download_music_bundle_by_id")
def download_music_bundle_by_id(
    id: int,
    library: LibraryManager = Depends(get_library),
):
    info = library.get_meta_info_by_id(id)
    if not info or not info.file_path:
        raise HTTPException(status_code=404, detail="metadata or audio path not found")

    if not library.au_manager.is_audio_file_exist(info):
        raise HTTPException(status_code=404, detail="audio file not found")

    audio_path = library.au_manager.get_full_path(info.file_path)

    info.id = None
    info_data = info.model_dump_json(exclude_none=True)
    audio_filename = Path(audio_path).name
    zip_buffer = BytesIO()
    with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("info.json", info_data)
        zf.write(audio_path, arcname=audio_filename)

    zip_buffer.seek(0)

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="music_{id}.zip"'},
    )


@router.post("/import_from_bundle")
def import_from_bundle(
    bundle: UploadFile = File(...), library: LibraryManager = Depends(get_library)
):
    if not (bundle.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "Expected a ZIP file")
    if bundle.size and bundle.size > MAX_BUNDLE:
        raise HTTPException(413, "Bundle too large")
    return import_bundle(bundle.file, library)


def import_bundle(stream, library: LibraryManager):
    try:
        with zipfile.ZipFile(stream) as archive:
            files = [entry for entry in archive.infolist() if not entry.is_dir()]
            if len(files) != 2 or sum(entry.file_size for entry in files) > MAX_BUNDLE:
                raise HTTPException(
                    400, "Expected one info.json and one M4A file within 110 MiB"
                )
            [metadata] = [
                entry for entry in files if Path(entry.filename).name == "info.json"
            ]
            [audio] = [
                entry for entry in files if entry.filename.lower().endswith(".m4a")
            ]
            if not audio.file_size or metadata.file_size > 10 * 1024 * 1024:
                raise HTTPException(400, "Invalid bundle content size")
            info = ExchangeMetaInfo.model_validate_json(archive.read(metadata))
            info.id = None
            info.file_path = None
            info.compute_file_path()
            with archive.open(audio) as content:
                library.add_audio(content, info)
    except FileExistsError as exc:
        raise HTTPException(409, "Song already exists") from exc
    except (ValueError, MutagenError, zipfile.BadZipFile, NotImplementedError) as exc:
        raise HTTPException(400, "Invalid music bundle") from exc

    notify_music_update()
    return OkResponse()
