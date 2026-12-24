from fastapi import APIRouter, WebSocket
from anyio import from_thread
from src.lib.entities.contracts import NotificationMessage
from src.lib.entities.notification import NotificationType

from src.lib.utils.connection_manager import WebsocketManager

router = APIRouter()
music_update_manager = WebsocketManager()


@router.websocket("/notifications")
async def music_update_notification(websocket: WebSocket):
    await music_update_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except Exception:
        await music_update_manager.disconnect(websocket)


def notify_music_update():
    """Sync FastAPI routes run in AnyIO workers. Send on the server event loop."""
    from_thread.run(
        music_update_manager.broadcast,
        NotificationMessage(type=NotificationType.MUSIC_UPDATE),
    )
