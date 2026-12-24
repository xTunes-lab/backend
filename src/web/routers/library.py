from fastapi import APIRouter, Depends, UploadFile
from src.lib.audio.library_manager import LibraryManager
from src.lib.entities.contracts import LibPathChangeRequest, OkResponse

router = APIRouter(tags=["Library setup"])


def get_library() -> LibraryManager:
    if library is None:
        raise RuntimeError("library must be init before this operation")
    return library


# region Setup

library: LibraryManager | None = None


@router.post("/load_library")
def load_library(request: LibPathChangeRequest):
    global library
    library = LibraryManager(request.path)
    library.load()
    return OkResponse()


@router.post("/create_library")
def create_library(request: LibPathChangeRequest):
    global library
    library = LibraryManager(request.path)
    library.create()
    return OkResponse()


@router.post("/import_from_itunes")
def import_from_itunes(
    file: UploadFile, library: LibraryManager = Depends(get_library)
):
    if file.filename is None:
        raise NameError("can not determine file type")
    if not file.filename.lower().endswith(".xml"):
        raise TypeError("Only .xml files allowed")

    try:
        content = file.file.read()  # bytes
    except Exception as e:
        raise TypeError(f"Could not read uploaded file: {e}")
    finally:
        try:
            file.file.close()
        except Exception:
            pass
    library.import_from_itunes_xml(content)
    return OkResponse()
