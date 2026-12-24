from fastapi import APIRouter, WebSocket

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
