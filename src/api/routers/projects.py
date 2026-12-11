from typing import List

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import CheckUserPerms, get_current_user, get_session
from src.api.schemas.project_schemas import CreateProjectSchema, UpdateProjectSchema, ProjectSchemaWithMembers, \
    ProjectMemberIdSchema, ProjectResponseSchema, ProjectSchemaWithId
from src.docs.project import ProjectDocumentation
from src.services.project_services import ProjectServices
from src.services.user_services import UserServices
from uuid import UUID

router = APIRouter(prefix="/projects", tags=["projects"])

@router.post("", response_model=ProjectSchemaWithId, **ProjectDocumentation.create_project)
async def create_project(project: CreateProjectSchema,
                         session: AsyncSession = Depends(get_session),
                         x_connection_id: str | None = Header(None),
                         user_id: UUID = Depends(get_current_user)):
    """Создание нового проекта"""
    services = ProjectServices(session)
    project = await services.create_new_project(project, user_id, connection_id=x_connection_id)
    return project

@router.delete("/{project_id}", **ProjectDocumentation.delete_project)
async def delete_project(project_id: UUID,
                         session: AsyncSession = Depends(get_session),
                         x_connection_id: str | None = Header(None),
                         _: None = Depends(CheckUserPerms(['owner']))):
    """Удаление всего проекта, если юзер является его создателем"""
    services = ProjectServices(session)
    await services.delete_project(project_id, connection_id=x_connection_id)
    return {"success": True}

@router.get("", **ProjectDocumentation.get_all_user_projects)
async def get_all_user_projects(user_id = Depends(get_current_user), session = Depends(get_session)):
    """Получение всех проектов конкретного пользователя по его айди, полученному из куков"""
    service = UserServices(session)
    projects = await service.get_user_projects(user_id)
    return projects

@router.get("/{project_id}", **ProjectDocumentation.get_project_details)
async def get_project_details(project_id: UUID,
                              session: AsyncSession = Depends(get_session),
                              _: None = Depends(CheckUserPerms(["member", "owner"]))) -> ProjectSchemaWithMembers:
    """Возвращает название и участников проекта по его айди"""
    service = ProjectServices(session)

    """Проверяем имеет ли пользователь доступ (Должен участвовать в проекте чтобы увидеть о нем информацию)"""
    project = await service.get_project_by_id(project_id=project_id)

    return project

@router.patch("/{project_id}", **ProjectDocumentation.update_project_name)
async def update_project_name(project_id: UUID,
                                 update: UpdateProjectSchema,
                                 session = Depends(get_session),
                                 x_connection_id: str | None = Header(None),
                                 _: None = Depends(CheckUserPerms(["owner"]))):
    """Обновление названия проекта, если юзер является его создателем"""
    service = ProjectServices(session)
    await service.update_project_name(project_id=project_id, name=update.name, connection_id=x_connection_id)

    return {"success": True}


@router.post("/{project_id}/members", **ProjectDocumentation.add_member_invite)
async def add_member_invite(project_id: UUID, member: ProjectMemberIdSchema,
                             session: AsyncSession = Depends(get_session),
                             x_connection_id: str | None = Header(None),
                             _: None = Depends(CheckUserPerms(["owner"]))):
    """Приглашение участника в группу, если пользователь является владельцем"""
    service = ProjectServices(session)

    await service.send_member_invite(member_email=member.email, project_id=project_id, connection_id=x_connection_id)

    return {"success": True}

@router.delete("/{project_id}/members", **ProjectDocumentation.remove_project_member)
async def remove_project_member(project_id: UUID,
                                member: ProjectMemberIdSchema,
                                session: AsyncSession = Depends(get_session),
                                user_id = Depends(get_current_user),
                                x_connection_id: str | None = Header(None),
                                _: None = Depends(CheckUserPerms(["owner"]))):
    """Удаление участника из группы, если таковой в ней присутствует и пользователь является ее создателем"""
    service = ProjectServices(session)
    await service.remove_member(project_id=project_id, member_email=member.email, user_id=user_id, connection_id=x_connection_id)
    return {"success": True}