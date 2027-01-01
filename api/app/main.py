from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from neo4j.exceptions import ServiceUnavailable

from app import db
from app.cases import router as cases_router
from app.config import settings
from app.meta import router as meta_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    db.close()


app = FastAPI(title="AML Case Manager API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ServiceUnavailable)
def neo4j_down(request: Request, exc: ServiceUnavailable):
    return JSONResponse({"detail": "the graph database (Neo4j) is not reachable"}, 503)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(cases_router)
app.include_router(meta_router)
