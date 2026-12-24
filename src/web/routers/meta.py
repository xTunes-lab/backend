import os
import asyncio
from fastapi import APIRouter, Depends, Request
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
from src.web.routers.notification import music_update_manager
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


@router.post("/download_music_by_id")
def download_music_by_id(request: dict, library: LibraryManager = Depends(get_library)):
    pass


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
def get_music_stream_by_abs_path(file_path: str) -> FileResponse:
    return FileResponse(file_path, media_type="audio/mpeg")


@router.get("/get_music_stream")
def get_music_stream(
    file_relative_path: str, library: LibraryManager = Depends(get_library)
) -> FileResponse:
    f_path = library.au_manager.get_full_path(file_relative_path)
    if not os.path.exists(f_path):
        raise FileNotFoundError("audio file not found")
    return FileResponse(f_path, media_type="audio/mpeg")


@router.get("/get_music_stream_by_id")
def get_music_stream_by_id(id: int, library: LibraryManager = Depends(get_library)):
    info = library.get_meta_info_by_id(id)
    assert info
    assert info.file_path
    if not library.au_manager.is_audio_file_exist(info):
        raise FileNotFoundError("audio file not found")
    f_path = library.au_manager.get_full_path(info.file_path)
    return FileResponse(f_path, media_type="audio/mpeg")


@router.post("/update_album_picture")
def update_album_picture(
    data: UpdateAlbumPicture, library: LibraryManager = Depends(get_library)
):
    library.update_album_picture(data.id, data.picture)
    message = NotificationMessage(type=NotificationType.MUSIC_UPDATE)
    asyncio.run(music_update_manager.broadcast(message))
    return OkResponse()


@router.post("/update_meta_info")
def update_meta_info(
    info: ExchangeMetaInfo, library: LibraryManager = Depends(get_library)
):
    assert info.id
    is_updated = library.update_meta_info(info)
    if is_updated:
        message = NotificationMessage(type=NotificationType.MUSIC_UPDATE)
        asyncio.run(music_update_manager.broadcast(message))
    return OkResponse()


@router.post("/sync_single")
def sync_single(request: SyncAudioRequest, library: LibraryManager = Depends(get_library)):
    library.sync_audio_from_id(request.id)
    message = NotificationMessage(type=NotificationType.MUSIC_UPDATE)
    asyncio.run(music_update_manager.broadcast(message))
    return OkResponse()


@router.post("/delete_song")
def delete_song_by_id(
    request: DeleteSongRequest, library: LibraryManager = Depends(get_library)
) -> OkResponse:
    library.delete_song(request.id)
    message = NotificationMessage(type=NotificationType.MUSIC_UPDATE)
    asyncio.run(music_update_manager.broadcast(message))
    return OkResponse()
