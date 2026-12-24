from pathlib import Path, PurePosixPath
from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import ValidationError
from src.lib.audio.library_manager import LibraryManager
from src.lib.entities.contracts import NotificationMessage, OkResponse
from src.lib.entities.metadata import ExchangeMetaInfo, PlaylistInfoLite
from src.lib.entities.notification import NotificationType
from src.web.routers.library import get_library
from src.web.routers.notification import music_update_manager
import zipfile
from io import BytesIO
from fastapi import Depends, HTTPException
from fastapi.responses import StreamingResponse

router = APIRouter(tags=["Sharing"])


@router.post("/add_music_from_sharing_link")
def add_music_from_sharing_link(
    id: int,
    library: LibraryManager = Depends(get_library),
):
    pass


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
async def import_from_bundle(
    bundle: UploadFile = File(...),
    library: LibraryManager = Depends(get_library),
):
    if not bundle.filename or not bundle.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="bundle must be a zip file")

    try:
        payload = await bundle.read()
        with zipfile.ZipFile(BytesIO(payload)) as zf:
            info_name = next(
                (name for name in zf.namelist() if Path(name).name == "info.json"),
                None,
            )
            if info_name is None:
                raise ValueError("bundle missing info.json")

            info_data = zf.read(info_name).decode("utf-8")
            einfo = ExchangeMetaInfo.model_validate_json(info_data)

            audio_name = next(
                (
                    name
                    for name in zf.namelist()
                    if Path(name).name != "info.json" and not name.endswith("/")
                ),
                None,
            )
            if audio_name is None:
                raise ValueError("bundle missing audio file")

            audio_data = zf.read(audio_name)
            if not audio_data:
                raise ValueError("audio file is empty")

            if not einfo.file_path:
                einfo.file_path = Path(audio_name).name

            library.add_audio(BytesIO(audio_data), einfo)
    except (ValueError, TypeError, UnicodeDecodeError, ValidationError, zipfile.BadZipFile) as exc:
        detail = str(exc)
        if isinstance(exc, ValidationError):
            detail = f"invalid metadata in bundle: {exc}"
        elif isinstance(exc, zipfile.BadZipFile):
            detail = "invalid zip bundle"
        raise HTTPException(status_code=400, detail=detail) from exc
    except FileExistsError as exc:
        raise HTTPException(
            status_code=409, detail="song already exists in library"
        ) from exc

    message = NotificationMessage(type=NotificationType.MUSIC_UPDATE)
    import asyncio

    asyncio.run(music_update_manager.broadcast(message))
    return OkResponse()
