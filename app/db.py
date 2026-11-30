"""Подключение к MongoDB Atlas через Motor"""
from __future__ import annotations

import os

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo.server_api import ServerApi

# Строка подключения Atlas.
# Лучше через переменную окружения: $env:MONGO_URL = "..."
# Написана в мэйн Readme, но не в коде, чтобы не светить пароль в env.
# Хотя один фиг так и так видно его, иначе не знаю как передать
MONGO_URL = os.getenv(
    "MONGO_URL",
    "mongodb+srv://kdr_app:<password>@cluster0.xxxxx.mongodb.net/"
    "?retryWrites=true&w=majority&appName=Cluster0",
)
DB_NAME = "kdr_oee"

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


async def connect_db() -> None:
    global _client, _db
    _client = AsyncIOMotorClient(MONGO_URL, server_api=ServerApi("1"))
    _db = _client[DB_NAME]
    await _client.admin.command("ping")
    await _db.users.create_index("username", unique=True)
    print(f"Connected to MongoDB Atlas: {DB_NAME}")


async def close_db() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("MongoDB не инициализирована")
    return _db


def users_collection():
    return get_db().users