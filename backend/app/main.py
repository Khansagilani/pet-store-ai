from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import asyncio
import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.chat import router as chat_router
from app.routes.dashboard import router as dashboard_router
from app.routes.upload import router as upload_router
from app.services.seed import seed_pets

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async def load_seed_data() -> None:
        try:
            await asyncio.to_thread(seed_pets)
        except Exception:
            # The API remains available while external knowledge services are unconfigured or unavailable.
            logger.warning("Pet seed data could not be loaded; chat may be temporarily unavailable.", exc_info=True)

    # External embedding calls must never delay the API becoming available.
    seed_task = asyncio.create_task(load_seed_data())
    yield
    if not seed_task.done():
        seed_task.cancel()


app = FastAPI(title="Pet Store AI API", version="0.1.0", lifespan=lifespan)
local_origins = ["http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:5174", "http://localhost:5174"]
configured_origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[*local_origins, *configured_origins],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(upload_router)
app.include_router(chat_router)
app.include_router(dashboard_router)


@app.get("/health")
async def health() -> dict[str, str]:
    """Return a lightweight readiness response."""
    return {"status": "ok"}
