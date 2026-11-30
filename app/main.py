"""KDR OEE API — точка входа."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import hash_password
from app.db import close_db, connect_db, users_collection
from app.routers import auth, imports, shifts, simulations, stops, users


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    if await users_collection().count_documents({}) == 0:
        await users_collection().insert_many([])
        print("Первый запуск")
    yield
    await close_db()


app = FastAPI(
    title="KDR OEE API",
    version="0.3.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(shifts.router)
app.include_router(stops.router)
app.include_router(simulations.router)
app.include_router(imports.router)


@app.get("/", tags=["health"])
def root() -> dict:
    return {"status": "ok", "docs": "/docs"}