import pytest

from src.api.authorization.hash import hash_password
from src.core.exceptions.comments_exceptions import CommentNotFoundException
from src.core.exceptions.project_exceptions import ProjectDeleteConflictException, ProjectMemberNotFoundException
from src.core.exceptions.tasks_exceptions import TaskNotFoundException
from src.core.exceptions.users_exceptions import (
    ConflictEmailException,
    InvalidUserCredentialsException,
    UserNotAuthenticatedException,
)
from src.api.schemas.comments_schemas import CreateCommentSchema
from src.api.schemas.project_schemas import CreateProjectSchema
from src.api.schemas.tasks_schemas import CreateTaskSchema, UpdateTaskSchema
from src.api.schemas.user_schemas import UserCredsSchema, UserRegistrationSchema, UserInvitesUpdateSchema
from src.db.models import User
from src.db.redis_storage import storage
from src.db.repositories.user_repo import UserRepository
from src.services.comments_services import CommentsServices
from src.services.project_services import ProjectServices
from src.services.tasks_services import TasksService
from src.services.user_services import UserServices


class _FakeStorage:
    def __init__(self):
        self.data: dict[str, str] = {}

    async def set(self, key: str, value: str, ex: int | None = None):
        self.data[key] = value

    async def get(self, key: str):
        return self.data.get(key)

    async def delete(self, key: str):
        self.data.pop(key, None)

async def _add_member(session, project_id, member):
    invite = await ProjectServices(session).send_member_invite(
        member_email=member.email, project_id=project_id, connection_id=None
    )
    await UserServices(session).accept_or_deny_invite(
        user_id=member.id,
        invite_id=invite.id,
        solution=UserInvitesUpdateSchema(status="accepted"),
        connection_id=None,
    )

@pytest.mark.asyncio
async def test_user_service_register_and_auth(db_sessionmaker, monkeypatch):
    async with db_sessionmaker() as session:
        service = UserServices(session)
        fake_storage = _FakeStorage()
        monkeypatch.setattr(storage, "set", fake_storage.set)
        monkeypatch.setattr(storage, "get", fake_storage.get)
        monkeypatch.setattr(storage, "delete", fake_storage.delete)

        user = await service.register(
            UserRegistrationSchema(
                name="Service User", email="service_user@example.com", password="secret123"
            )
        )
        session_id = await service.auth(
            UserCredsSchema(email="service_user@example.com", password="secret123")
        )

        stored_user_id = await fake_storage.get(f"session_id:{session_id}")

        assert user.email == "service_user@example.com"
        assert stored_user_id == str(user.id)


@pytest.mark.asyncio
async def test_user_service_register_duplicate_and_invalid_auth(db_sessionmaker, monkeypatch):
    async with db_sessionmaker() as session:
        service = UserServices(session)
        fake_storage = _FakeStorage()
        monkeypatch.setattr(storage, "set", fake_storage.set)
        monkeypatch.setattr(storage, "get", fake_storage.get)
        monkeypatch.setattr(storage, "delete", fake_storage.delete)

        await service.register(
            UserRegistrationSchema(
                name="Service User", email="dup_service@example.com", password="secret123"
            )
        )

        with pytest.raises(ConflictEmailException):
            await service.register(
                UserRegistrationSchema(
                    name="Service User 2", email="dup_service@example.com", password="secret123"
                )
            )

        with pytest.raises(InvalidUserCredentialsException):
            await service.auth(UserCredsSchema(email="dup_service@example.com", password="wrong"))


@pytest.mark.asyncio
async def test_project_service_remove_self_forbidden(db_sessionmaker):
    async with db_sessionmaker() as session:
        user_repo = UserRepository(session)
        owner = await user_repo.create_user(
            User(email="owner_service@example.com", name="Owner", hash_password=hash_password("secret123"))
        )
        await user_repo.commit()

        project_service = ProjectServices(session)
        project = await project_service.create_new_project(
            CreateProjectSchema(name="Service project"), owner.id, connection_id=None
        )

        with pytest.raises(ProjectDeleteConflictException):
            await project_service.remove_member(
                project_id=project.id,
                member_email="owner_service@example.com",
                user_id=owner.id,
                connection_id=None,
            )



@pytest.mark.asyncio
async def test_tasks_service_not_found_and_assignee_not_found(db_sessionmaker):
    async with db_sessionmaker() as session:
        user_repo = UserRepository(session)
        owner = await user_repo.create_user(
            User(email="owner_tasks_service@example.com", name="Owner", hash_password=hash_password("secret123"))
        )
        alien = await user_repo.create_user(
            User(email="alien_tasks_service@example.com", name="Alien", hash_password=hash_password("secret123"))
        )
        await user_repo.commit()

        project = await ProjectServices(session).create_new_project(
            CreateProjectSchema(name="Tasks service"), owner.id, connection_id=None
        )

        tasks_service = TasksService(session)
        with pytest.raises(TaskNotFoundException):
            await tasks_service.get_and_check_task_in_this_project(
                task_id=project.id, project_id=project.id
            )

        with pytest.raises(ProjectMemberNotFoundException):
            await tasks_service.create_task(
                project_id=project.id,
                task=CreateTaskSchema(title="Task", description="Desc", assignee_email=alien.email),
                connection_id=None,
            )


@pytest.mark.asyncio
async def test_comments_service_forbidden_update_and_not_found(db_sessionmaker):
    async with db_sessionmaker() as session:
        user_service = UserServices(session)
        owner = await user_service.register(
            UserRegistrationSchema(name="Owner", email="owner_comments_service@example.com", password="secret123")
        )
        member = await user_service.register(
            UserRegistrationSchema(name="Member", email="member_comments_service@example.com", password="secret123")
        )

        project = await ProjectServices(session).create_new_project(
            CreateProjectSchema(name="Comments service"), owner.id, connection_id=None
        )
        await _add_member(session, project.id, member)

        task = await TasksService(session).create_task(
            project_id=project.id,
            task=CreateTaskSchema(title="Task", description="Desc", assignee_email=owner.email),
            connection_id=None,
        )

        comments_service = CommentsServices(session)
        comment = await comments_service.create_comment(
            project_id=project.id,
            task_id=task.id,
            author_id=owner.id,
            comment=CreateCommentSchema(text="Comment", replied_to=None),
            connection_id=None,
        )

        with pytest.raises(UserNotAuthenticatedException):
            await comments_service.update_comment(
                project_id=project.id,
                comment_id=comment.id,
                task_id=task.id,
                user_id=member.id,
                text="new text",
                connection_id=None,
            )

        with pytest.raises(CommentNotFoundException):
            await comments_service.get_comment_belong_to_task(
                comment_id=project.id, task_id=task.id, project_id=project.id
            )


@pytest.mark.asyncio
async def test_tasks_service_owner_can_update_assignee(db_sessionmaker):
    async with db_sessionmaker() as session:
        user_service = UserServices(session)
        owner = await user_service.register(
            UserRegistrationSchema(name="Owner", email="owner_update_service@example.com", password="secret123")
        )
        member = await user_service.register(
            UserRegistrationSchema(name="Member", email="member_update_service@example.com", password="secret123")
        )

        project = await ProjectServices(session).create_new_project(
            CreateProjectSchema(name="Update service"), owner.id, connection_id=None
        )
        await _add_member(session, project.id, member)

        tasks_service = TasksService(session)
        task = await tasks_service.create_task(
            project_id=project.id,
            task=CreateTaskSchema(title="Task", description="Desc", assignee_email=owner.email),
            connection_id=None,
        )

        await tasks_service.update_task(
            user_id=owner.id,
            project_id=project.id,
            task_id=task.id,
            new_task=UpdateTaskSchema(assignee_email=member.email),
            connection_id=None,
        )
        updated_task = await tasks_service.get_and_check_task_in_this_project(task.id, project.id)
        assert updated_task.assignee_id == member.id