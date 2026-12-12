# Web Blog Server

FastAPI와 SQLAlchemy로 글, 이미지, 아이콘과 백업을 관리합니다. Redis는 토큰 폐기 확인과 갱신, 조회수 중복 방지에 사용합니다. 관리자 인증은 JWT 쿠키 또는 Bearer 토큰을 사용합니다.

## 빠른 시작

Docker Compose로 실행하려면 [루트 설치 안내](../README.md#docker-compose로-시작하기)를 따르세요. 아래는 API 서버를 직접 실행하는 방법입니다.

1. Python 3.12 이상과 uv를 설치하고, 로컬에서 접속할 PostgreSQL DB와 Redis를 준비합니다. PostgreSQL 백업을 실행하려면 서버 버전과 호환되는 `pg_dump`가 `PATH`에 있어야 합니다.
2. 저장소 루트에서 다음 명령을 실행합니다.

   ```bash
   cd server
   cp .env.example .env
   uv sync
   ```

3. `server/.env`에서 `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`를 설정합니다. 예시의 SQLite 주소를 [로컬 PostgreSQL 접속 정보](#환경-변수)로 바꾸고 `REDIS_URL`을 확인합니다. 새 SQLite DB의 마이그레이션에는 [제한 사항](./README_DB.md#지원-db)이 있습니다.
4. `server/`에서 마이그레이션을 적용한 뒤 개발 서버를 시작합니다.

   ```bash
   uv run alembic upgrade head
   uv run python main.py
   ```

기본 주소는 `http://localhost:8000`입니다. 개발 모드에서는 [Swagger UI](http://localhost:8000/docs)를 이용할 수 있습니다. `ENV=production`에서는 `/docs`, `/redoc`, `/openapi.json`을 비활성화합니다.

> [!NOTE]
> 인증 쿠키에는 `Secure` 속성이 있습니다. 운영 환경에서는 HTTPS로 접속하세요. Redis에 연결할 수 없으면 로그인과 인증이 필요한 요청에 `503`을 반환합니다.

## API 개요

### 인증

| 메서드 | 경로 | 동작 |
|---|---|---|
| `POST` | `/api/auth/login` | 로그인 및 쿠키 발급 |
| `POST` | `/api/auth/refresh` | 리프레시 토큰으로 재발급(회전, IP당 분당 10회 제한) |
| `GET` | `/api/auth/me` | 현재 사용자 조회 |
| `POST` | `/api/auth/logout` | 로그아웃 + 블랙리스트 등록 |

### 게시글

| 메서드 | 경로 | 동작 |
|---|---|---|
| `GET` | `/api/posts` | 목록(검색/태그/상태/비밀글 필터) |
| `GET` | `/api/posts/tags` | 태그 집계/목록 |
| `GET` | `/api/posts/{post_id}` | 상세 조회 |
| `GET` | `/api/posts/slug/{slug}` | 슬러그 조회 |
| `GET` | `/api/posts/{post_id}/related` | 태그와 카테고리로 관련 공개 글을 최대 3개 조회합니다. 일치하는 글이 없으면 최신 글을 반환합니다. |
| `POST` | `/api/posts` | 생성(인증 필요) |
| `PUT` | `/api/posts/{post_id}` | 수정(인증 필요) |
| `DELETE` | `/api/posts/{post_id}` | 삭제(인증 필요) |
| `POST` | `/api/posts/{post_id}/view` | 조회수 증가 |

### 글 썸네일과 아이콘

글의 `thumbnail_source`는 자동 선택(`null`), 기본 아이콘(`builtin:cat`), 등록 아이콘(`icon:7`), 본문 이미지(`image:/uploads/images/example.gif`)를 지원합니다. 글 수정 시 필드를 생략하면 유효한 기존 선택을 유지합니다. 목록의 `thumbnail` 값은 표시할 이미지 URL이며 기본 아이콘은 클라이언트에서 렌더링합니다.

| 메서드 | 경로 | 동작 |
|---|---|---|
| `GET` | `/api/icons` | 등록 아이콘 및 사용 글 수 조회 |
| `POST` | `/api/icons` | 폼 필드 `name`과 `file`로 등록 |
| `PATCH` | `/api/icons/{icon_id}` | JSON 필드 `name`으로 이름 변경 |
| `DELETE` | `/api/icons/{icon_id}` | 미사용 아이콘 삭제. 초안을 포함해 사용 중이면 409 반환 |
| `GET`, `HEAD` | `/api/icons/{icon_id}/file` | 이미지 응답. 공개 글에서 사용하는 파일만 비로그인 조회 가능 |

아이콘 관리는 인증이 필요합니다. SVG는 128 KiB 이하의 그룹과 기본 도형만 허용합니다. PNG, JPEG, WebP, GIF는 최대 2048×2048이며 업로드 및 변환 결과 각각 2 MiB 이하로 제한합니다. 애니메이션은 GIF만 지원하며 120프레임, 전체 프레임 합계 1,600만 픽셀 이하여야 합니다. 본문 이미지의 업로드 한도는 파일당 5 MiB입니다.

등록한 SVG와 래스터 아이콘은 전용 디렉터리에 저장합니다. Docker Compose는 `icon_files:/app/icon-files` 영구 볼륨을 사용합니다. 로컬에서는 `ICON_DIR=icon-files`가 기본값입니다. DB의 `icons` 테이블은 이름, MIME 유형, 파일명(`storage_key`), 무결성 검사용 `sha256`을 관리합니다. PNG·JPEG·WebP는 PNG로 저장하고 GIF의 애니메이션은 유지합니다. [스냅샷](../docs/BACKUPS.md)에는 DB, 본문 업로드, 등록 아이콘 파일이 모두 포함됩니다.

> [!IMPORTANT]
> 기존 설치에서는 업데이트 전 DB와 업로드 파일을 백업하세요. `982bf9107dce`에서 도입된 아이콘의 DB 바이너리 데이터를 `e4ac0b8d87f1`이 개별 파일로 옮깁니다. 아이콘 ID와 글의 `icon:<id>` 참조는 유지됩니다. Docker 서버는 시작할 때 마이그레이션을 실행하므로 **먼저 쓰기 가능한 영구 볼륨을 연결하세요.** 로컬에서는 마이그레이션과 서버가 같은 `ICON_DIR`을 사용하도록 설정한 뒤 `uv run alembic upgrade head`를 실행하세요.

### 본문 이미지

| 메서드 | 경로 | 동작 |
|---|---|---|
| `POST` | `/api/upload/image` | 이미지 업로드(인증 필요, 5 MiB 스트리밍 제한 + 실제 이미지 포맷 검증) |
| `GET` | `/api/upload/temp/{filename}` | 접근 가능한 이미지의 메타데이터 조회 |
| `GET`, `HEAD` | `/uploads/images/{filename}` | 이미지 응답. 비로그인 사용자는 공개 글에 연결된 이미지만 조회 가능 |
| `DELETE` | `/api/upload/image/{filename}` | 이미지 삭제(인증 필요) |
| `GET` | `/api/upload/admin/orphans` | 미연결 이미지 통계(인증 필요) |
| `GET` | `/api/upload/admin/orphans/list` | 미연결 이미지 목록(인증 필요) |
| `POST` | `/api/upload/admin/cleanup` | 강제 정리(인증 필요) |

### 백업

모든 백업 API는 관리자 인증이 필요합니다. 파일명은 목록 응답의 `snapshots[].filename`을 사용합니다.

| 메서드 | 경로 | 동작 |
| --- | --- | --- |
| `GET` | `/api/backups` | 설정, 시간대, 다음 예약, 실행 상태, 마지막 결과와 스냅샷 목록 조회 |
| `PUT` | `/api/backups/settings` | 자동 백업 일정과 보관 개수 설정 |
| `POST` | `/api/backups` | 수동 백업 시작. 접수 시 `202` 반환 |
| `POST` | `/api/backups/{filename}/verify` | ZIP 구성과 파일별 SHA-256 검증. 불일치 시 `422` 반환 |
| `GET` | `/api/backups/{filename}/download` | ZIP 다운로드 |
| `DELETE` | `/api/backups/{filename}` | 해당 ZIP 영구 삭제. 성공 시 `204` 반환 |

`POST /api/backups`를 호출한 뒤 `GET /api/backups`의 `running`이 `false`가 되면 `last_run.success`와 `last_run.message`를 확인합니다. 백업 중에 추가 생성, 일정 변경 또는 삭제를 요청하면 `409`를 반환합니다.

다음은 매주 월요일 03시에 실행하고 최근 자동 백업 14개를 유지하는 `PUT /api/backups/settings` 요청 본문입니다.

```json
{
  "enabled": true,
  "frequency": "weekly",
  "weekday": 0,
  "hour": 3,
  "minute": 0,
  "keep_last": 14
}
```

- `frequency`는 `hourly`, `daily`, `weekly`를 허용합니다. 매시간은 분만, 매일은 시와 분을 사용합니다. 매주에는 요일도 지정합니다. 월요일은 `0`, 일요일은 `6`입니다.
- `keep_last`는 `1`~`365` 또는 무제한을 뜻하는 `null`입니다. 수동 백업은 자동 정리 대상에서 제외됩니다.
- 생략한 필드는 기본값으로 초기화됩니다. 자동 백업의 기본값은 꺼짐이며 시간대는 응답의 `timezone`에서 확인합니다.

[백업 가이드](../docs/BACKUPS.md)에서 스냅샷 형식과 별도 환경에서 복구하는 방법을 확인할 수 있습니다.

## 환경 변수

직접 실행하면 [server/.env.example](./.env.example)을 기준으로 설정합니다. 아래 예시에서 사용자 이름과 비밀값을 실제 로컬 환경에 맞게 교체하세요.

```env
ENV=development
SECRET_KEY=change-me
ADMIN_USERNAME=admin
ADMIN_PASSWORD=change-me
ADMIN_EMAIL=admin@example.com
DATABASE_URL=postgresql+asyncpg://blog_user:change-me@localhost:5432/blog_db
REDIS_URL=redis://localhost:6379/0
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
BASE_URL=http://localhost:8000
SITE_URL=http://localhost:5173
SITE_NAME=YSG Blog
BACKUP_DIR=./backups
ICON_DIR=./icon-files
TZ=Asia/Seoul
MCP_ENABLED=false
```

- `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`을 모두 지정하면 `DATABASE_URL`보다 우선합니다. `DB_PORT`의 기본값은 `5432`입니다.
- `ENV=production`에서는 `SITE_URL`이 필수입니다. 운영 사이트의 공개 주소를 지정하며 쿠키 인증 요청의 출처 검사에도 사용합니다.
- `BACKUP_DIR`과 `ICON_DIR`은 서로 다른 비공개 디렉터리로 지정합니다. Compose에서는 루트 `.env`의 `BACKUP_HOST_PATH`와 `TIMEZONE`을 사용합니다.

## 개발 명령어

```bash
uv sync --extra dev
uv run python -m pytest
```

PostgreSQL 동시성 테스트는 격리된 테스트 DB의 `MCP_TEST_POSTGRES_URL`이 설정된 경우 실행합니다. 자세한 내용은 [DB 운영 가이드](./README_DB.md)와 [MCP 검증 절차](../docs/MCP.md#자동-테스트)를 참고하세요.
