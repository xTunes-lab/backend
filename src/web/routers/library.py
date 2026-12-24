from plistlib import InvalidFileException
from threading import Lock
from xml.parsers.expat import ExpatError

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.exc import DatabaseError, IntegrityError

from src.lib.audio.library_manager import LibraryManager
from src.lib.entities.contracts import LibPathChangeRequest, OkResponse

router = APIRouter(tags=["Library setup"])
library: LibraryManager | None = None
_switch_lock = Lock()


def get_library() -> LibraryManager:
    if library is None:
        raise HTTPException(409, "Select a library first")
    return library


def _switch(path: str, *, create: bool):
    global library
    with _switch_lock:
        try:
            candidate = LibraryManager(path)
            if create:
                candidate.create()
            else:
                candidate.load()
        except FileExistsError as exc:
            raise HTTPException(409, "Library already exists") from exc
        except FileNotFoundError as exc:
            raise HTTPException(404, "Library not found") from exc
        except (OSError, ValueError, RuntimeError, DatabaseError) as exc:
            raise HTTPException(400, "Invalid or inaccessible library") from exc
        library = candidate
    return OkResponse()


@router.post("/load_library")
def load_library(request: LibPathChangeRequest):
    return _switch(request.path, create=False)


@router.post("/create_library")
def create_library(request: LibPathChangeRequest):
    return _switch(request.path, create=True)


@router.post("/import_from_itunes")
def import_from_itunes(file: UploadFile, library: LibraryManager = Depends(get_library)):
    if not (file.filename or "").lower().endswith(".xml"):
        raise HTTPException(400, "Expected an iTunes XML library")
    try:
        library.import_from_itunes_xml(file.file.read())
    except (FileExistsError, IntegrityError) as exc:
        raise HTTPException(409, "Library is not empty or has duplicate playlists") from exc
    except (ValueError, KeyError, TypeError, AttributeError, InvalidFileException, ExpatError) as exc:
        raise HTTPException(400, "Invalid iTunes XML library") from exc
    return OkResponse()
