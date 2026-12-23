import asyncio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from ecotwin_env import EcoTwinEnv

app = FastAPI(title="EcoTwin API")


@app.websocket("/ws")
async def stream(ws: WebSocket):
    await ws.accept()
    env = EcoTwinEnv()
    try:
        while env.time < env.END:
            env.tick()
            await ws.send_json(env.snapshot())
            await asyncio.sleep(0.2)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        env.close()