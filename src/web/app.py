from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.web.routers import (
    library,
    meta,
    sharing,
    upload,
    search,
    playlist,
    notification,
)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(library.router)
app.include_router(meta.router)
app.include_router(upload.router)
app.include_router(search.router)
app.include_router(playlist.router)
app.include_router(notification.router)
app.include_router(sharing.router)
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8080)

# frontend_build_path = Path(__file__).resolve().parent.parent/"static/build"
# app.mount("/", StaticFiles(directory=frontend_build_path, html=True), name="webapp")
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8080)
