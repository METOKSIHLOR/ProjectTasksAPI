import pytest

from tests.helpers import login_user, register_user, add_member


@pytest.mark.asyncio
async def test_create_task_happy_path(owner_client, owner_project_id):
    response = await owner_client.post(
        f"/projects/{owner_project_id}/tasks",
        json={
            "title": "Implement API",
            "description": "Create endpoints",
            "assignee_email": "owner@example.com",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "todo"


@pytest.mark.asyncio
async def test_create_task_validation_error_for_empty_title(owner_client, owner_project_id):
    response = await owner_client.post(
        f"/projects/{owner_project_id}/tasks",
        json={"title": "", "description": "desc", "assignee_email": "owner@example.com"},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_task_assignee_not_in_project_returns_404(test_client):
    await register_user(test_client, "Owner", "owner4@example.com")
    await login_user(test_client, "owner4@example.com")
    project_id = (await test_client.post("/projects", json={"name": "Tasks"})).json()["id"]

    await register_user(test_client, "Alien", "alien@example.com")
    response = await test_client.post(
        f"/projects/{project_id}/tasks",
        json={"title": "Task", "description": "Desc", "assignee_email": "alien@example.com"},
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_all_tasks_requires_project_membership(test_client, owner_project_id):
    await register_user(test_client, "Outsider", "outsider2@example.com")
    await login_user(test_client, "outsider2@example.com")

    response = await test_client.get(f"/projects/{owner_project_id}/tasks")

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_get_single_task_happy_path(owner_client, owner_project_id, owner_task_id):
    response = await owner_client.get(f"/projects/{owner_project_id}/tasks/{owner_task_id}")

    assert response.status_code == 200
    assert response.json()["id"] == owner_task_id


@pytest.mark.asyncio
async def test_update_task_edge_case_only_status_change(owner_client, owner_project_id, owner_task_id):
    response = await owner_client.patch(
        f"/projects/{owner_project_id}/tasks/{owner_task_id}",
        json={"status": "done"},
    )

    assert response.status_code == 200
    assert response.json() == {"success": True}


@pytest.mark.asyncio
async def test_update_task_invalid_status_returns_422(owner_client, owner_project_id, owner_task_id):
    response = await owner_client.patch(
        f"/projects/{owner_project_id}/tasks/{owner_task_id}",
        json={"status": "invalid"},
    )

    assert response.status_code == 422

@pytest.mark.asyncio
async def test_member_can_only_update_task_status_not_other_fields(test_client, db_sessionmaker):
    await register_user(test_client, "Owner", "owner_tasks_member@example.com")
    await login_user(test_client, "owner_tasks_member@example.com")
    project_id = (await test_client.post("/projects", json={"name": "Team Tasks"})).json()["id"]
    await register_user(test_client, "Member", "member_tasks_member@example.com")
    await add_member(test_client, db_sessionmaker, project_id, "member_tasks_member@example.com")
    task_id = (
        await test_client.post(
            f"/projects/{project_id}/tasks",
            json={
                "title": "Initial",
                "description": "Initial description",
                "assignee_email": "member_tasks_member@example.com",
            },
        )
    ).json()["id"]

    await test_client.post("/users/auth/logout")
    await login_user(test_client, "member_tasks_member@example.com")
    forbidden = await test_client.patch(
        f"/projects/{project_id}/tasks/{task_id}", json={"title": "Cannot change title"}
    )
    allowed = await test_client.patch(
        f"/projects/{project_id}/tasks/{task_id}", json={"status": "in_progress"}
    )
    assert forbidden.status_code == 403
    assert allowed.status_code == 200

@pytest.mark.asyncio
async def test_owner_can_change_task_assignee_to_existing_member(test_client, db_sessionmaker):
    await register_user(test_client, "Owner", "owner_assign@example.com")
    await login_user(test_client, "owner_assign@example.com")
    project_id = (await test_client.post("/projects", json={"name": "Assign Project"})).json()["id"]
    await register_user(test_client, "Member", "member_assign@example.com")
    await add_member(test_client, db_sessionmaker, project_id, "member_assign@example.com")
    task_id = (
        await test_client.post(
            f"/projects/{project_id}/tasks",
            json={"title": "Task", "description": "Desc", "assignee_email": "owner_assign@example.com"},
        )
    ).json()["id"]

    update = await test_client.patch(
        f"/projects/{project_id}/tasks/{task_id}",
        json={"assignee_email": "member_assign@example.com"},
    )
    task = await test_client.get(f"/projects/{project_id}/tasks/{task_id}")

    assert update.status_code == 200
    assert task.json()["assignee_email"] == "member_assign@example.com"

@pytest.mark.asyncio
async def test_owner_change_task_assignee_to_non_member_returns_404(test_client):
    await register_user(test_client, "Owner", "owner_assign2@example.com")
    await login_user(test_client, "owner_assign2@example.com")
    project_id = (await test_client.post("/projects", json={"name": "Assign2 Project"})).json()["id"]
    task_id = (
        await test_client.post(
            f"/projects/{project_id}/tasks",
            json={
                "title": "Task",
                "description": "Desc",
                "assignee_email": "owner_assign2@example.com",
            },
        )
    ).json()["id"]
    await register_user(test_client, "Alien", "alien_assign2@example.com")

    response = await test_client.patch(
        f"/projects/{project_id}/tasks/{task_id}",
        json={"assignee_email": "alien_assign2@example.com"},
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_task_from_wrong_project_returns_404(owner_client, owner_project_id, owner_task_id):
    second_project_id = (await owner_client.post("/projects", json={"name": "Second Project"})).json()["id"]
    response = await owner_client.get(f"/projects/{second_project_id}/tasks/{owner_task_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_task_happy_path(owner_client, owner_project_id, owner_task_id):
    delete_response = await owner_client.delete(f"/projects/{owner_project_id}/tasks/{owner_task_id}")
    get_response = await owner_client.get(f"/projects/{owner_project_id}/tasks/{owner_task_id}")

    assert delete_response.status_code == 200
    assert get_response.status_code == 404

@pytest.mark.asyncio
async def test_task_routes_require_authentication(test_client, owner_project_id):
    await test_client.post("/users/auth/logout")
    response = await test_client.get(f"/projects/{owner_project_id}/tasks")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_task_routes_reject_invalid_task_uuid(owner_client, owner_project_id):
    response = await owner_client.get(f"/projects/{owner_project_id}/tasks/not-a-uuid")
    assert response.status_code == 422

async def _setup_project_with_member_task(client, db_sessionmaker, tag: str):
    owner_email = f"owner_{tag}@example.com"
    member_email = f"member_{tag}@example.com"

    await register_user(client, "Owner", owner_email)
    await login_user(client, owner_email)
    project_id = (await client.post("/projects", json={"name": f"Project {tag}"})).json()["id"]

    await register_user(client, "Member", member_email)
    await add_member(client, db_sessionmaker, project_id, member_email)

    task_id = (
        await client.post(
            f"/projects/{project_id}/tasks",
            json={"title": "Task", "description": "Desc", "assignee_email": member_email},
        )
    ).json()["id"]
    return project_id, task_id, owner_email, member_email


@pytest.mark.asyncio
async def test_assignee_cannot_move_status_backwards(test_client, db_sessionmaker):
    project_id, task_id, _, member_email = await _setup_project_with_member_task(
        test_client, db_sessionmaker, "back"
    )
    await test_client.post("/users/auth/logout")
    await login_user(test_client, member_email)

    forward = await test_client.patch(f"/projects/{project_id}/tasks/{task_id}", json={"status": "done"})
    backward = await test_client.patch(f"/projects/{project_id}/tasks/{task_id}", json={"status": "todo"})

    assert forward.status_code == 200
    assert backward.status_code == 403


@pytest.mark.asyncio
async def test_owner_can_move_status_backwards(test_client, db_sessionmaker):
    project_id, task_id, _, _ = await _setup_project_with_member_task(
        test_client, db_sessionmaker, "ownerback"
    )
    await test_client.patch(f"/projects/{project_id}/tasks/{task_id}", json={"status": "done"})

    response = await test_client.patch(f"/projects/{project_id}/tasks/{task_id}", json={"status": "todo"})
    task = await test_client.get(f"/projects/{project_id}/tasks/{task_id}")

    assert response.status_code == 200
    assert task.json()["status"] == "todo"


@pytest.mark.asyncio
async def test_non_assignee_member_cannot_update_status(test_client, db_sessionmaker):
    project_id, task_id, _, _ = await _setup_project_with_member_task(
        test_client, db_sessionmaker, "nonassignee"
    )
    other_email = "other_nonassignee@example.com"
    await register_user(test_client, "Other", other_email)
    await add_member(test_client, db_sessionmaker, project_id, other_email)

    await test_client.post("/users/auth/logout")
    await login_user(test_client, other_email)
    response = await test_client.patch(
        f"/projects/{project_id}/tasks/{task_id}", json={"status": "in_progress"}
    )

    assert response.status_code == 403