import tempfile
from pathlib import Path
from io import BytesIO
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import StreamingResponse

from src.lib.audio.audio_processor import AudioFileProcessor, AudioStreamProcessor
from src.lib.audio.library_manager import LibraryManager
from src.lib.entities.contracts import NotificationMessage, OkResponse
from src.lib.utils.itunes_search import ITunesSongSearchResult
from src.lib.utils.misc import check_audio_file
from src.lib.entities.notification import NotificationType
from src.web.routers.library import get_library
from src.web.routers.notification import music_update_manager

router = APIRouter(tags=["Upload & Process"])


@router.post("/get_audio_meta_info")
def get_meta_info(file: UploadFile):
    from filesizelib import FileSize

    check_audio_file(file)
    if file.size is None:
        raise Exception("upload file must contain size")
    if file.size > FileSize("100 MB").convert_to_bytes():
        raise Exception("file size must less than 100MB")

    f_io = BytesIO(file.file.read())
    audio = AudioStreamProcessor(file_io=f_io)
    return audio.info


@router.post("/add_song")
def add_song(
    file: UploadFile = File(),
    info: str = Form(),
    library: LibraryManager = Depends(get_library),
):
    if file.filename is None:
        raise ValueError("upload file missing file name")
    check_audio_file(file)

    einfo = ITunesSongSearchResult.model_validate_json(
        info, by_name=True
    ).to_exchange_meta_info()
    library.add_audio(file.file, einfo)

    message = NotificationMessage(type=NotificationType.MUSIC_UPDATE)
    import asyncio

    asyncio.run(music_update_manager.broadcast(message))
    return OkResponse()


@router.post("/update_audio_meta")
def update_audio_meta(
    file: UploadFile = File(), info: str = Form()
) -> StreamingResponse:
    einfo = ITunesSongSearchResult.model_validate_json(
        info, by_name=True
    ).to_exchange_meta_info()
    with tempfile.NamedTemporaryFile(suffix=".m4a", delete=True) as tmp:
        tmp.write(file.file.read())
        finfo = einfo.to_file_meta_info()
        audio = AudioFileProcessor(tmp.name)
        audio.update_meta_info(finfo)
        audio.save()
        with open(tmp.name, "rb") as f:
            buffer = f.read()
    assert buffer
    filename = Path(einfo.generate_audio_file_path()).name
    from urllib.parse import quote

    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
    }
    return StreamingResponse(BytesIO(buffer), media_type="audio/mp4", headers=headers)
