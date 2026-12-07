import asyncio
import uuid

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1 import wake
from app.models.task import Task
from app.models.user import User
from app.schemas.me import MeUpdate
from app.schemas.tasks import TaskCreate
from app.services import account_service, activity_service, job_service, task_service
from tests.conftest import AuthHeaders


def test_profile_export_and_activity_search(db_session: Session, user: User) -> None:
    task_service.create_task(db_session, user_id=user.id, data=TaskCreate(title="100% done"))
    account_service.update_profile(db_session, user=user, data=MeUpdate(display_name="Sanjay"))

    export = account_service.export_data(db_session, user=user)
    found, total = activity_service.search(db_session, user_id=user.id, action="profile.")
    none, zero = activity_service.search(db_session, user_id=user.id, query="no such%thing")

    assert export["profile"]["display_name"] == "Sanjay"
    assert export["tasks"][0]["title"] == "100% done"
    assert "integration_tokens" not in export
    assert all("key_hash" not in row for row in export["api_keys"])
    assert (total, found[0].action, none, zero) == (1, "profile.updated", [], 0)


async def test_delete_account_removes_everything(db_session: Session, user: User) -> None:
    user_id: uuid.UUID = user.id
    task_service.create_task(db_session, user_id=user_id, data=TaskCreate(title="gone"))

    await account_service.delete_account(db_session, user_id=user_id, gmail=None, cipher=None)

    assert db_session.scalar(select(func.count(Task.id))) == 0
    assert db_session.get(User, user_id) is None


async def test_slow_or_failing_briefing_gives_no_headline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wake, "BRIEFING_WAIT_SECONDS", 0.01)

    async def slow() -> str:
        await asyncio.sleep(0.2)
        return "late"

    async def broken() -> str:
        raise RuntimeError

    task = asyncio.create_task(slow())

    assert await wake._headline_within_limit(task) is None
    assert await wake._headline_within_limit(asyncio.create_task(broken())) is None
    assert await task == "late"  # Not cancelled: it still finishes and is saved.


async def test_endpoints(
    app: FastAPI, client: AsyncClient, db_session: Session, auth_headers: AuthHeaders
) -> None:
    headers = auth_headers()
    api = "/api/v1"
    renamed = await client.patch(f"{api}/me", json={"timezone": "Asia/Kolkata"}, headers=headers)
    bad_zone = await client.patch(f"{api}/me", json={"timezone": "Mars/Base"}, headers=headers)
    quiet = await client.patch(
        f"{api}/settings",
        json={"quiet_start": "22:30", "laptop_greeting_enabled": False},
        headers=headers,
    )
    export = await client.get(f"{api}/me/export", headers=headers)
    activity = await client.get(
        f"{api}/activity?actor=user&from=2020-01-01T00:00:00Z", headers=headers
    )
    job_service.clean_up(db_session)
    runs = await client.get(f"{api}/jobs/runs", headers=headers)
    refused = await client.request("DELETE", f"{api}/me", json={"confirm": "no"}, headers=headers)
    deleted = await client.request(
        "DELETE", f"{api}/me", json={"confirm": "DELETE"}, headers=headers
    )

    assert renamed.json()["timezone"] == "Asia/Kolkata"
    assert bad_zone.status_code == 422
    assert quiet.json()["quiet_start"] == "22:30:00"
    assert quiet.json()["laptop_greeting_enabled"] is False
    assert export.status_code == 200
    assert activity.json()["total"] >= 1
    assert runs.json()["items"][0]["job_name"] == "retention-cleanup"
    assert (refused.status_code, deleted.status_code) == (422, 204)
