"""Управление пользователями. Доступно только роли admin."""
from fastapi import APIRouter, Depends, HTTPException

from app.auth import hash_password, require_role
from app.db import users_collection
from app.schemas import UserCreate, UserResponse

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserResponse])
async def list_users(
    _: dict = Depends(require_role("admin")),
) -> list[UserResponse]:
    cursor = users_collection().find({}, {"_id": 0, "username": 1, "role": 1})
    users = await cursor.to_list(length=200)
    return [UserResponse(**u) for u in users]


@router.post("", response_model=UserResponse, status_code=201)
async def create_user(
    req: UserCreate,
    _: dict = Depends(require_role("admin")),
) -> UserResponse:
    if req.role not in ("master", "admin"):
        raise HTTPException(422, "Роль должна быть master или admin")
    existing = await users_collection().find_one({"username": req.username})
    if existing:
        raise HTTPException(409, f"Пользователь {req.username} уже существует")
    await users_collection().insert_one({
        "username": req.username,
        "hashed_password": hash_password(req.password),
        "role": req.role,
    })
    return UserResponse(username=req.username, role=req.role)


@router.delete("/{username}", status_code=204)
async def delete_user(
    username: str,
    current: dict = Depends(require_role("admin")),
):
    if username == current["username"]:
        raise HTTPException(400, "Нельзя удалить самого себя")
    result = await users_collection().delete_one({"username": username})
    if result.deleted_count == 0:
        raise HTTPException(404, f"Пользователь {username} не найден")