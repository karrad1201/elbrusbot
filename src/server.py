import asyncio

from fastapi import FastAPI

from src.core.server.endpoints import router
from src.core.server.serverlifespan import handle_exit, app_lifespan, app
from src.infrastructure.services.logger.server_logger import logger


app.include_router(router)

from pathlib import Path
from fastapi.responses import HTMLResponse
import os

BASE_DIR = Path(__file__).parent

from fastapi.responses import FileResponse


from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


Path("static/avatars").mkdir(parents=True, exist_ok=True)
if not Path("static/default_avatar.jpg").exists():
    pass

app.mount("/static", StaticFiles(directory="static"), name="static")

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def root():
    html_file = Path("src/templates/docs.html")
    if not html_file.exists():
        return HTMLResponse(content="Documentation not found", status_code=404)

    return FileResponse(html_file)

if __name__ == "__main__":
    import uvicorn

    try:
        config = uvicorn.Config(
            app=app,
            host="0.0.0.0",
            port=8841,
            log_level="info",
            loop="asyncio",
            proxy_headers=True,
            server_header=False
        )
        server = uvicorn.Server(config)
        server.run()
    except KeyboardInterrupt:
        logger.info("Получен сигнал завершения работы")
    except Exception as e:
        logger.error(f"Ошибка запуска сервера: {e}")
        raise
    finally:
        try:
            loop = asyncio.get_running_loop()
            if loop.is_running():
                loop.create_task(handle_exit("shutdown"))
            else:
                loop.run_until_complete(handle_exit("shutdown"))
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(handle_exit("shutdown"))
            finally:
                loop.close()
        except Exception as e:
            logger.error(f"Ошибка при завершении работы: {e}")
            raise
