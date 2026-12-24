from fastapi import APIRouter, Depends, HTTPException
from src.lib.audio.library_manager import LibraryManager
from src.lib.entities.contracts import OkResponse
from src.lib.entities.metadata import PlaylistInfoLite
from src.web.routers.library import get_library

router = APIRouter(tags=["Playlist"])



@router.post("/update_playlist")
def update_playlists(
    info: PlaylistInfoLite, library: LibraryManager = Depends(get_library)
):
    library.update_playlist(info)
    return OkResponse()


@router.post("/delete_playlist")
def delete_playlist(id: int, library: LibraryManager = Depends(get_library)):
    try:
        library.delete_playlist(id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return OkResponse()