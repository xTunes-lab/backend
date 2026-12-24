import ipaddress
import socket
import re
import zipfile
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import urllib3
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
    """Fetch an xTunes bundle directly from a public endpoint."""
    try:
        parsed = urlsplit(link.url)
        host = (parsed.hostname or "").encode("idna").decode("ascii")
        port = parsed.port
        if not re.fullmatch(r"[a-zA-Z0-9.:-]+", host) or port == 0:
            raise ValueError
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
    try:
        addresses = socket.getaddrinfo(
            host,
            port or (443 if parsed.scheme == "https" else 80),
            type=socket.SOCK_STREAM,
        )
    except OSError as exc:
        raise HTTPException(502, "Cannot resolve the sharing host") from exc
    # Connect to the validated address directly to prevent a second DNS lookup.
    ips = [ipaddress.ip_address(item[4][0]) for item in addresses]
    if not ips or any(
        not ip.is_global
        or ip.is_multicast
        or ip.is_reserved
        or getattr(ip, "ipv4_mapped", None)
        for ip in ips
    ):
        raise HTTPException(403, "Sharing links require a public address")
    address = str(ips[0])
    authority = f"[{host}]" if ":" in host else host
    if port:
        authority += f":{port}"
    pool = (
        urllib3.HTTPSConnectionPool(
            address,
            port,
            server_hostname=host,
            assert_hostname=host,
            cert_reqs="CERT_REQUIRED",
        )
        if parsed.scheme == "https"
        else urllib3.HTTPConnectionPool(address, port)
    )
    payload = BytesIO()
    try:
        with pool as client:
            with client.request(
                "GET",
                f"/download_music_bundle_by_id?id={int(track)}",
                headers={"Host": authority},
                redirect=False,
                retries=False,
                preload_content=False,
                decode_content=False,
                timeout=urllib3.Timeout(connect=5, read=20),
            ) as response:
                if response.status != 200:
                    raise HTTPException(
                        502, "Connected library did not return a bundle"
                    )
                for block in response.stream(65536):
                    if payload.tell() + len(block) > MAX_BUNDLE:
                        raise HTTPException(413, "Bundle too large")
                    payload.write(block)
    except (urllib3.exceptions.HTTPError, OSError) as exc:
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
