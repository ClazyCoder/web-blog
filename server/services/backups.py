"""Backup schedules and job ownership are shared through the mounted backup directory."""

import asyncio
import logging
import os
import tempfile
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from filelock import FileLock, Timeout
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncEngine

from services import backup_archive as archive
from services.icon_storage import icon_directory

logger = logging.getLogger(__name__)


class Schedule(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    enabled: bool = False
    frequency: Literal["hourly", "daily", "weekly"] = "daily"
    hour: int = Field(3, ge=0, le=23)
    minute: int = Field(0, ge=0, le=59)
    weekday: int = Field(0, ge=0, le=6)
    keep_last: int | None = Field(None, ge=1, le=365)


class RunResult(BaseModel):
    at: AwareDatetime
    trigger: archive.Trigger
    success: bool
    message: str


class State(BaseModel):
    settings: Schedule = Field(default_factory=Schedule)
    next_run_at: AwareDatetime | None = None
    last_run: RunResult | None = None


class Overview(State):
    timezone: str
    running: bool
    snapshots: list[archive.Snapshot]


def next_run(settings: Schedule, now: datetime, zone: ZoneInfo) -> datetime | None:
    """First strictly future local slot. Skip nonexistent times and run repeated slots once."""
    if not settings.enabled:
        return None
    local = now.astimezone(zone).replace(tzinfo=None, fold=0)
    slot = local.replace(minute=settings.minute, second=0, microsecond=0)
    step = timedelta(hours=1)
    if settings.frequency != "hourly":
        slot = slot.replace(hour=settings.hour)
        step = timedelta(days=1)
    if settings.frequency == "weekly":
        slot += timedelta(days=(settings.weekday - local.weekday()) % 7)
        step = timedelta(weeks=1)
    while True:
        instant = slot.replace(tzinfo=zone).astimezone(UTC)
        if instant > now and instant.astimezone(zone).replace(tzinfo=None) == slot:
            return instant
        slot += step


class BackupManager:
    def __init__(self, directory: Path, engine: AsyncEngine, uploads: Path, timezone: str):
        self.directory = directory
        self.engine = engine
        self.uploads = uploads
        self.timezone = timezone
        self._state_path = directory / ".web-blog-backup.json"
        self._worker: asyncio.Task | None = None

    def _prepare(self) -> None:
        root = self.directory.resolve()
        images = (self.uploads / "images").resolve()
        icons = icon_directory().resolve()
        if (self.directory.is_symlink() or self.directory.is_junction()
                or root.is_relative_to(images) or images.is_relative_to(root)
                or root.is_relative_to(icons) or icons.is_relative_to(root)):
            raise ValueError("Backups require a dedicated directory")
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _lock(self) -> FileLock:
        self._prepare()
        path = self.directory / ".web-blog-backup.lock"
        if path.is_symlink() or path.is_junction():
            raise ValueError("Invalid lock path")
        # Every caller uses a separate non-reentrant handle, including other worker processes.
        return FileLock(path, timeout=0, thread_local=False, mode=0o600,
                        fallback_to_soft=False, preserve_lock_file=True)

    def _load(self) -> State:
        if self._state_path.is_symlink():
            raise ValueError("Invalid backup settings path")
        try:
            return State.model_validate_json(self._state_path.read_bytes())
        except FileNotFoundError:
            return State()

    def _save(self, state: State) -> None:
        out = tempfile.NamedTemporaryFile(dir=self.directory, prefix=".schedule-", delete=False)
        temp = Path(out.name)
        try:
            with out:
                out.write(state.model_dump_json().encode())
                out.flush()
                os.fsync(out.fileno())
            temp.replace(self._state_path)
        finally:
            temp.unlink(missing_ok=True)

    def overview(self) -> Overview:
        try:
            with self._lock():
                state = self._load()
                running = False
        except Timeout:
            state = self._load()
            running = True
        return Overview(**state.model_dump(), timezone=self.timezone, running=running,
                        snapshots=archive.list_snapshots(self.directory))

    def configure(self, settings: Schedule) -> None:
        with self._lock():
            state = self._load()
            state.settings = settings
            state.next_run_at = next_run(settings, datetime.now(UTC), ZoneInfo(self.timezone))
            self._save(state)

    def remove(self, filename: str) -> None:
        with self._lock():
            archive.delete_snapshot(self.directory, filename)

    def _claim(self, trigger: archive.Trigger) -> tuple[FileLock, State] | None:
        lock = self._lock()
        lock.acquire()
        try:
            state = self._load()
            if trigger == "scheduled":
                if not self._due(state):
                    lock.release()
                    return None
                # Claim this slot durably before the dump can consume the remaining space.
                # Other workers must not repeat it if writing the final result fails.
                state.next_run_at = next_run(state.settings, datetime.now(UTC), ZoneInfo(self.timezone))
                self._save(state)
            return lock, state
        except BaseException:
            lock.release()
            raise

    @staticmethod
    def _due(state: State) -> bool:
        return bool(state.settings.enabled and state.next_run_at and state.next_run_at <= datetime.now(UTC))

    async def start(self, trigger: archive.Trigger) -> None:
        # Reserve before returning HTTP 202. A second request cannot queue a duplicate job.
        claim = await asyncio.to_thread(self._claim, trigger)
        if claim is not None:
            lock, state = claim
            self._worker = asyncio.create_task(self._run(trigger, lock, state))

    def _prune(self, newest: archive.Snapshot, keep: int) -> None:
        # Never trade a known backup for an unchecked archive.
        archive.verify_snapshot(self.directory, newest.filename)
        older = [s for s in archive.list_snapshots(self.directory)
                 if s.valid and s.trigger == "scheduled" and s.filename != newest.filename
                 and s.created_at <= newest.created_at]
        for snapshot in older[keep - 1:]:
            archive.delete_snapshot(self.directory, snapshot.filename)

    async def _run(self, trigger: archive.Trigger, lock: FileLock, state: State) -> None:
        success = False
        message = "백업을 생성하지 못했습니다. 저장 공간과 DB 연결, 업로드 파일을 확인해 주세요."
        try:
            snapshot = await archive.create_snapshot(self.directory, self.engine, self.uploads, trigger, icon_directory())
            if trigger == "scheduled" and state.settings.keep_last is not None:
                message = "스냅샷 생성 후 무결성 검사 또는 보관 개수 정리에 실패했습니다."
                await asyncio.to_thread(self._prune, snapshot, state.settings.keep_last)
            success = True
            message = "백업을 완료했습니다."
        except Exception as exc:
            # Never send command lines, paths or database exceptions to clients or logs.
            logger.error("backup_job_failed trigger=%s error=%s", trigger, type(exc).__name__)
        finally:
            try:
                now = datetime.now(UTC)
                if trigger == "scheduled":
                    state.next_run_at = next_run(state.settings, now, ZoneInfo(self.timezone))
                state.last_run = RunResult(at=now, trigger=trigger, success=success, message=message)
                await asyncio.to_thread(self._save, state)
            except (OSError, ValueError, KeyError) as exc:
                logger.error("backup_state_write_failed error=%s", type(exc).__name__)
            finally:
                lock.release()

    async def tick(self) -> None:
        # An overdue slot is run once on startup, even if several intervals have passed.
        if await asyncio.to_thread(self._state_path.exists) and self._due(await asyncio.to_thread(self._load)):
            with suppress(Timeout):
                await self.start("scheduled")

    async def _poll(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception as exc:
                logger.error("backup_scheduler_failed error=%s", type(exc).__name__)
                await asyncio.sleep(300)
            else:
                await asyncio.sleep(20)

    @asynccontextmanager
    async def lifespan(self):
        scheduler = asyncio.create_task(self._poll())
        try:
            yield
        finally:
            scheduler.cancel()
            with suppress(asyncio.CancelledError):
                await scheduler
            if self._worker:
                await self._worker
