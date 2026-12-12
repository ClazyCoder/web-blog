import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from filelock import Timeout

from main import app
from services import backup_archive
from services.backups import BackupManager, Schedule, next_run

BASE = "/api/backups"
SEOUL = ZoneInfo("Asia/Seoul")


@pytest.fixture
def manager(api, tmp_path, monkeypatch):
    manager = BackupManager(tmp_path / "backups", api.sessions.kw["bind"], tmp_path, "Asia/Seoul")
    monkeypatch.setattr(app.state, "backups", manager)
    return manager


def test_calendar_in_server_timezone():
    # Monday 12:30 local time
    now = datetime(2026, 5, 4, 3, 30, tzinfo=UTC)
    assert next_run(Schedule(), now, SEOUL) is None
    assert next_run(Schedule(enabled=True, frequency="hourly", minute=30), now, SEOUL) == now + timedelta(hours=1)
    assert next_run(Schedule(enabled=True), now, SEOUL) == now + timedelta(hours=14, minutes=30)
    assert next_run(Schedule(enabled=True, frequency="weekly", weekday=0, hour=12, minute=30),
                    now, SEOUL) == now + timedelta(weeks=1)
    assert next_run(Schedule(enabled=True, frequency="weekly", weekday=4, hour=12, minute=30),
                    now, SEOUL) == now + timedelta(days=4)


def test_dst_skips_missing_and_repeated_local_slots():
    ny = ZoneInfo("America/New_York")
    hourly = Schedule(enabled=True, frequency="hourly")
    assert next_run(hourly, datetime(2026, 3, 8, 6, tzinfo=UTC), ny) == datetime(2026, 3, 8, 7, tzinfo=UTC)
    assert next_run(hourly, datetime(2026, 11, 1, 5, tzinfo=UTC), ny) == datetime(2026, 11, 1, 7, tzinfo=UTC)


def test_admin_required_and_cookie_origin_protected(api, manager):
    for method, path in (
        ("GET", ""), ("PUT", "/settings"), ("POST", ""), ("POST", "/x/verify"),
        ("GET", "/x/download"), ("DELETE", "/x"),
    ):
        assert api.request(method, BASE + path, json={}).status_code == 401
    api.cookies.set("access_token", api.admin_headers["Authorization"].split()[1])
    assert api.post(BASE, headers={"Origin": "https://other.example"}).status_code == 403
    assert not manager.directory.exists()


def test_schedule_settings_persist_and_reject_invalid_values(api, manager):
    def configure(**body):
        return api.put(BASE + "/settings", headers=api.admin_headers, json=body)

    assert not api.get(BASE, headers=api.admin_headers).json()["settings"]["enabled"]
    for invalid in ({"hour": 24}, {"minute": -1}, {"weekday": 7}, {"enabled": "true"}, {"keep_last": 0},
                    {"keep_last": 366}, {"frequency": "never"}, {"directory": "elsewhere"}):
        assert configure(**invalid).status_code == 422
    saved = configure(enabled=True, frequency="weekly", hour=23, minute=22, weekday=5, keep_last=7)
    assert saved.status_code == 200
    new = BackupManager(manager.directory, manager.engine, manager.uploads, manager.timezone)
    assert new.overview().model_dump(mode="json") == saved.json()
    due = new.overview().next_run_at.astimezone(SEOUL)
    assert (due.weekday(), due.hour, due.minute) == (5, 23, 22)
    assert configure(enabled=False).json()["next_run_at"] is None


def test_manual_api_lifecycle_and_collision(api, manager, monkeypatch):
    original = backup_archive.create_snapshot

    async def scenario():
        release = asyncio.Event()

        async def paused(*args):
            await release.wait()
            return await original(*args)

        monkeypatch.setattr(backup_archive, "create_snapshot", paused)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://testserver",
                                     headers=api.admin_headers) as client:
            assert (await client.post(BASE)).status_code == 202
            try:
                assert (await client.get(BASE)).json()["running"]
                assert (await client.post(BASE)).status_code == 409
                assert (await client.put(BASE + "/settings", json={})).status_code == 409
                assert (await client.delete(BASE + "/anything")).status_code == 409
                other = BackupManager(manager.directory, manager.engine, manager.uploads, manager.timezone)
                with pytest.raises(Timeout):
                    await other.start("manual")
            finally:
                release.set()
                await manager._worker
            data = (await client.get(BASE)).json()
            assert data["last_run"]["success"] and not data["running"]
            item, = data["snapshots"]
            assert item["trigger"] == "manual" and item["valid"]
            path = BASE + "/" + item["filename"]
            stream = await client.get(path + "/download")
            assert stream.status_code == 200 and stream.headers["cache-control"] == "private, no-store"
            assert stream.content == (manager.directory / item["filename"]).read_bytes()
            assert stream.headers["content-disposition"].startswith("attachment;")
            assert (await client.post(path + "/verify")).json()["valid"]
            assert (await client.delete(path)).status_code == 204
            assert (await client.get(path + "/download")).status_code == 404
            assert (await client.get(BASE)).json()["snapshots"] == []

    asyncio.run(scenario())


def test_bad_archives_are_visible_but_unrelated_files_are_protected(api, manager):
    manager.directory.mkdir()
    bad = manager.directory / "web-blog-20260202T000000Z-abcdef123456.zip"
    bad.write_bytes(b"partial")
    unrelated = manager.directory / "manual.zip"
    unrelated.write_bytes(b"unrelated")
    api.headers.update(api.admin_headers)
    row, = api.get(BASE).json()["snapshots"]
    assert row["filename"] == bad.name and not row["valid"]
    assert api.get(f"{BASE}/{bad.name}/download").status_code == 422
    assert api.post(f"{BASE}/{bad.name}/verify").status_code == 422
    for filename in (unrelated.name, ".web-blog-backup.json", ".web-blog-backup.lock", "..%5Cmanual.zip"):
        assert api.delete(f"{BASE}/{filename}").status_code == 404
    assert api.delete(f"{BASE}/{bad.name}").status_code == 204
    assert not bad.exists() and unrelated.read_bytes() == b"unrelated"


def overdue(manager):
    state = manager._load()
    state.next_run_at = datetime.now(UTC) - timedelta(days=5)
    manager._save(state)


def test_scheduled_catchup_prunes_only_after_success(manager, monkeypatch):
    async def scenario():
        await manager.tick()
        assert not manager.directory.exists()
        manager.configure(Schedule(enabled=True, keep_last=1))
        await manager.start("manual")
        await manager._worker
        manual = manager.overview().snapshots[0]
        overdue(manager)
        async with manager.lifespan():
            async with asyncio.timeout(5):
                while manager.overview().last_run.trigger == "manual":
                    await asyncio.sleep(.03)
        scheduled = manager.overview().snapshots[0]
        assert scheduled.trigger == "scheduled"
        assert manager.overview().next_run_at > datetime.now(UTC)
        await manager.tick()
        assert len(manager.overview().snapshots) == 2
        overdue(manager)
        with monkeypatch.context() as patch:
            async def failure(*args):
                raise RuntimeError("private DB path")
            patch.setattr(backup_archive, "create_snapshot", failure)
            await manager.tick()
            await manager._worker
        overview = manager.overview()
        assert not overview.last_run.success and "private DB path" not in overview.last_run.message
        assert overview.snapshots == [scheduled, manual]
        overdue(manager)
        await manager.tick()
        await manager._worker
        new = manager.overview()
        assert new.last_run.success and new.next_run_at > datetime.now(UTC)
        assert len(new.snapshots) == 2 and scheduled not in new.snapshots and manual in new.snapshots

    asyncio.run(scenario())


def test_misconfigured_backups_cannot_write_under_uploads(api, manager, monkeypatch):
    monkeypatch.setattr(app.state, "backups", BackupManager(manager.uploads / "images" / "backup",
                                                          manager.engine, manager.uploads, "Asia/Seoul"))
    assert api.post(BASE, headers=api.admin_headers).status_code == 503
    assert not (manager.uploads / "images" / "backup").exists()


def test_reserved_slot_is_not_repeated_if_result_write_fails(manager, monkeypatch):
    async def scenario():
        manager.configure(Schedule(enabled=True))
        overdue(manager)
        save = manager._save

        def fail_final_save(state):
            if state.last_run is not None:
                raise OSError("Disk full")
            save(state)

        monkeypatch.setattr(manager, "_save", fail_final_save)
        await manager.tick()
        await manager._worker
        restarted = BackupManager(manager.directory, manager.engine, manager.uploads, manager.timezone)
        await restarted.tick()
        assert restarted._worker is None
        assert restarted.overview().next_run_at > datetime.now(UTC)
        assert len(restarted.overview().snapshots) == 1

    asyncio.run(scenario())
