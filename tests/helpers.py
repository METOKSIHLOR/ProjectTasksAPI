import uuid

import httpx

from src.api.schemas.user_schemas import UserInvitesUpdateSchema
from src.db.repositories.user_repo import UserRepository
from src.services.user_services import UserServices


async def register_user(client: httpx.AsyncClient, name: str, email: str, password: str = "secret123"):
    return await client.post(
        "/users/registration",
        json={"name": name, "email": email, "password": password},
    )


async def login_user(client: httpx.AsyncClient, email: str, password: str = "secret123"):
    return await client.post(
        "/users/auth/login",
        json={"email": email, "password": password},
    )

async def add_member(client, db_sessionmaker, project_id: str, email: str):
    """Приглашает через API (клиент залогинен владельцем) и принимает приглашение от имени пользователя."""
    response = await client.post(f"/projects/{project_id}/members", json={"email": email})
    assert response.status_code == 200

    async with db_sessionmaker() as session:
        repo = UserRepository(session)
        user = await repo.get_user_by_email(email)
        invite = await repo.get_user_invite_by_project_id(
            project_id=uuid.UUID(project_id), user_id=user.id
        )
        await UserServices(session).accept_or_deny_invite(
            user_id=user.id,
            invite_id=invite.id,
            solution=UserInvitesUpdateSchema(status="accepted"),
            connection_id=None,
        )
