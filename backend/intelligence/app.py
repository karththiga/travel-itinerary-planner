"""ExploreLanka intelligence service.

An internal FastAPI process that the Express backend calls over HTTP
(see backend/services/intelligenceClient.js). It is not exposed to the
mobile app or admin dashboard directly, and it never reads MongoDB:
Express sends the catalog data each request needs as JSON.

Run from backend/:  uvicorn intelligence.app:app --port 8001
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import state
from .assistant import api as assistant_api
from .kg import api as kg_api
from .recommend import api as recommend_api
from .repair import api as repair_api
from .route import api as route_api

VERSION = "0.1.0"

# Components register here as each research-gap milestone lands
# (kg, relevance, ranking, diversity, context, repair, route, assistant).
COMPONENTS: dict[str, bool | str] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Reload artifacts that earlier builds saved, so a restart keeps the last knowledge graph.
    kg_api.load_saved()
    state.relevance_model()
    if os.environ.get("INTELLIGENCE_PRELOAD", "1") != "0":
        # Loading SBERT takes seconds, so it happens at start-up and not on the first request.
        try:
            state.embedder().warm()
            # Embedding review profiles takes a while the first time; later starts read the cache.
            state.review_profiles().warm(state.embedder())
        except Exception:  # noqa: BLE001 - recommendations fall back in Express if SBERT is missing
            logging.getLogger(__name__).exception("Could not load the SBERT model.")
    yield


app = FastAPI(title="ExploreLanka intelligence service", version=VERSION, lifespan=lifespan)
app.include_router(assistant_api.router)
app.include_router(kg_api.router)
app.include_router(recommend_api.router)
app.include_router(repair_api.router)
app.include_router(route_api.router)


@app.get("/health")
def health() -> dict:
    COMPONENTS["kg"] = kg_api._state["graph"] is not None
    COMPONENTS["relevance"] = state.relevance_model().source
    COMPONENTS["repair"] = "cp-sat"
    COMPONENTS["route"] = "hgs"
    COMPONENTS["assistant"] = assistant_api.status()
    return {"status": "ok", "version": VERSION, "components": COMPONENTS}
