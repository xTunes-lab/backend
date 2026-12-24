from fastapi import APIRouter
from src.lib.entities.contracts import ITunesSearchRequest
from src.lib.utils.itunes_search import (
    ITunesSongSearchResult,
    ItunesAlbumSearchResult,
    album_search,
    song_search,
)

router = APIRouter(tags=["Search"])

@router.post("/search_album", response_model_by_alias=False)
def album_search_itunes(request: ITunesSearchRequest) -> list[ItunesAlbumSearchResult]:
    return album_search(request.name, request.artist)


@router.post("/search_song", response_model_by_alias=False)
def song_search_itunes(request: ITunesSearchRequest) -> list[ITunesSongSearchResult]:
    return song_search(request.name, request.artist)