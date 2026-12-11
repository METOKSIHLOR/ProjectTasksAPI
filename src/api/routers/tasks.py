from typing import List
from uuid import UUID

from fastapi import APIRouter, Header
from fastapi.params import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import CheckUserPerms, get_current_user, get_session
from src.api.schemas.tasks_schemas import UpdateTaskSchema, CreateTaskSchema, TaskInfoSchema, \
    TaskInfoSchemaWithOwnerEmail
from src.docs.task import TaskDocumentation
from src.services.tasks_services import TasksService

router = APIRouter(prefix="/projects/{project_id}/tasks", tags=["tasks"])

@router.post("", **TaskDocumentation.create_task)
async def create_task(project_id: UUID,
                      task: CreateTaskSchema,
                      session: AsyncSession = Depends(get_session),
                      x_connection_id: str | None = Header(None),
                      _: None = Depends(CheckUserPerms(["owner"]))) -> TaskInfoSchema:
    """Создание новой таски в указанном проекте по его айди, если пользователь является создателем проекта"""
    task_serv = TasksService(session)
    task = await task_serv.create_task(project_id=project_id, task=task, connection_id=x_connection_id)
    return task

@router.get("", 
            **TaskDocumentation.get_all_tasks_in_project)
async def get_all_tasks_in_project(project_id: UUID,
                            session: AsyncSession = Depends(get_session),
                            _: None = Depends(CheckUserPerms(["member","owner"]))) -> List[TaskInfoSchema]:
    """Получение всех тасок в указанном проекте, если пользователь является его участником"""
    task_serv = TasksService(session)
    tasks = await task_serv.get_tasks_by_project_id(project_id=project_id)
    return tasks

@router.get("/{task_id}", **TaskDocumentation.get_task)
async def get_task(project_id: UUID,
                   task_id: UUID,
                   session: AsyncSession = Depends(get_session),
                   _: None = Depends(CheckUserPerms(["member","owner"]))) -> TaskInfoSchemaWithOwnerEmail:
    task_serv = TasksService(session=session)
    # проверяем есть ли такая таска в этом проекте. если да - возвращаем ее
    task = await task_serv.get_task_in_project_with_owner(task_id=task_id, project_id=project_id)
    return task

@router.delete("/{task_id}", **TaskDocumentation.delete_task)
async def delete_task(
        project_id: UUID,
        task_id: UUID,
        session = Depends(get_session),
        x_connection_id: str | None = Header(None),
        _: None = Depends(CheckUserPerms(["owner"]))):
    """Удаление таски из проекта и бд, если юзер является создателем проекта"""

    service = TasksService(session)
    await service.delete_task(task_id=task_id, project_id=project_id, connection_id=x_connection_id)

    return {"success": True}

@router.patch("/{task_id}", **TaskDocumentation.update_task,)
async def update_task(project_id: UUID,
                      task_id: UUID,
                      new_task: UpdateTaskSchema,
                      user_id: UUID = Depends(get_current_user),
                      x_connection_id: str | None = Header(None),
                      session = Depends(get_session),
                      _: None = Depends(CheckUserPerms(["member","owner"]))):
    """Обновление данных о таске. Исполнитель может менять только статус задачи, владелец все поля. 
    Обновляются только данные в непустых столбцах"""
    service = TasksService(session)
    await service.update_task(task_id=task_id, new_task=new_task, user_id=user_id, project_id=project_id, connection_id=x_connection_id)
    return {"success": True}

