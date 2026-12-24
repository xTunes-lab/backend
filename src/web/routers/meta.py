from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from src.lib.audio.library_manager import LibraryManager
from src.lib.entities.contracts import (
    MetaInfoQueryRequest,
    NotificationMessage,
    OkResponse,
    SyncAudioRequest,
    UpdateAlbumPicture,
    DeleteSongRequest,
)
from src.lib.entities.metadata import (
    AlbumInfoLite,
    ArtistInfoLite,
    ExchangeMetaInfo,
    GenreInfoLite,
    PlaylistInfoLite,
    RecentAddedInfoLite,
)
from src.lib.entities.notification import NotificationType
from src.web.routers.library import get_library
from src.web.routers.notification import notify_music_update
router = APIRouter(tags=["Meta"])



@router.get("/get_all_song_info_lite", response_model_exclude_none=True)
def get_all_song_info_lite(
    library: LibraryManager = Depends(get_library),
) -> dict[int, ExchangeMetaInfo]:
    data = library.get_all_song_modified_info()
    id_to_obj = {}
    for o in data:
        id_to_obj[o.id] = o
    return id_to_obj


@router.get("/get_all_playlists", response_model_exclude_none=True)
def get_all_playlists(
    library: LibraryManager = Depends(get_library),
) -> list[PlaylistInfoLite]:
    return library.get_all_playlists()


@router.post("/get_meta_info_by_id", response_model_exclude_none=True)
def get_meta_info_by_id(
    request: MetaInfoQueryRequest, library: LibraryManager = Depends(get_library)
) -> ExchangeMetaInfo | None:
    einfo = library.get_meta_info_by_id(request.id)
    if einfo:
        einfo.resize_artwork()
    return einfo


@router.get("/get_all_meta_info")
def get_all_meta_info(
    library: LibraryManager = Depends(get_library),
) -> dict[int, ExchangeMetaInfo]:
    data = library.get_all_song_info()
    id_to_obj = {}
    for o in data:
        if o.id is None:
            raise ValueError(f"object with None id: {o!r}")
        o.resize_artwork()
        id_to_obj[o.id] = o
    return id_to_obj


@router.get("/get_recent_added")
def get_recent_added(
    library: LibraryManager = Depends(get_library),
) -> list[RecentAddedInfoLite]:
    return library.get_recent_added()


def media_path(library: LibraryManager, file_path: str | None) -> Path:
    if not file_path:
        raise HTTPException(404, "Song has no file")
    try:
        path = Path(library.au_manager.get_full_path(file_path))
    except ValueError as exc:
        raise HTTPException(400, "Invalid audio path") from exc
    if not path.is_file():
        raise HTTPException(404, "Audio file not found")
    return path


def song_path(library: LibraryManager, song_id: int) -> Path:
    info = library.get_meta_info_by_id(song_id)
    if not info:
        raise HTTPException(404, "Song not found")
    return media_path(library, info.file_path)


@router.post("/download_music_by_id")
def download_music_by_id(request: MetaInfoQueryRequest, library: LibraryManager = Depends(get_library)):
    path = song_path(library, request.id)
    return FileResponse(path, media_type="audio/mp4", filename=path.name)


@router.post("/organize_audio_files")
def organize_audio_files(library: LibraryManager = Depends(get_library)):
    summary = library.organize_audio_file()
    if summary["updated"]:
        notify_music_update()
    return summary


@router.get("/get_ids_by_artist")
def get_ids_by_artist(
    library: LibraryManager = Depends(get_library),
) -> list[ArtistInfoLite]:
    return library.get_ids_by_artist()


@router.get("/get_ids_by_album")
def get_ids_by_album(library: LibraryManager = Depends(get_library)) -> list[AlbumInfoLite]:
    return library.get_ids_by_album()


@router.get("/get_ids_by_genre")
def get_ids_by_genre(library: LibraryManager = Depends(get_library)) -> list[GenreInfoLite]:
    return library.get_ids_by_genre()


@router.get("/get_music_stream_by_abs_path")
def get_music_stream_by_abs_path(file_path: str, library: LibraryManager = Depends(get_library)):
    return FileResponse(media_path(library, file_path), media_type="audio/mp4")


@router.get("/get_music_stream")
def get_music_stream(file_relative_path: str, library: LibraryManager = Depends(get_library)):
    return FileResponse(media_path(library, file_relative_path), media_type="audio/mp4")


@router.get("/get_music_stream_by_id")
def get_music_stream_by_id(id: int, library: LibraryManager = Depends(get_library)):
    return FileResponse(song_path(library, id), media_type="audio/mp4")


@router.post("/update_album_picture")
def update_album_picture(
    data: UpdateAlbumPicture, library: LibraryManager = Depends(get_library)
):
    if not library.get_meta_info_by_id(data.id):
        raise HTTPException(404, "Song not found")
    library.update_album_picture(data.id, data.picture)
    notify_music_update()
    return OkResponse()


@router.post("/update_meta_info")
def update_meta_info(
    info: ExchangeMetaInfo, library: LibraryManager = Depends(get_library)
) -> ExchangeMetaInfo:
    if info.id is None:
        raise HTTPException(422, "Missing song id")
    if not library.get_meta_info_by_id(info.id):
        raise HTTPException(404, "Song not found")
    try:
        if library.update_meta_info(info):
            notify_music_update()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    saved = library.get_meta_info_by_id(info.id)
    if not saved:
        raise HTTPException(404, "Song not found")
    saved.resize_artwork()
    return saved


@router.post("/sync_single")
def sync_single(request: SyncAudioRequest, library: LibraryManager = Depends(get_library)):
    library.sync_audio_from_id(request.id)
    notify_music_update()
    return OkResponse()


@router.post("/delete_song")
def delete_song_by_id(
    request: DeleteSongRequest, library: LibraryManager = Depends(get_library)
) -> OkResponse:
    library.delete_song(request.id)
    notify_music_update()
    return OkResponse()
