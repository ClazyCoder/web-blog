# 데이터베이스 운영 가이드

## 지원 DB

Docker Compose는 PostgreSQL 18을 사용합니다. 서버를 직접 실행할 때는 `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`이 모두 설정되어 있으면 해당 값으로 PostgreSQL에 접속합니다. 그 외에는 `DATABASE_URL`을 사용합니다.

애플리케이션의 기본 접속 주소는 `sqlite+aiosqlite:///./blog.db`입니다. Alembic을 실행하려면 접속 정보를 [서버 환경 변수](./README.md#환경-변수)에 명시해야 합니다.

> [!WARNING]
> 새 설치에는 PostgreSQL을 사용하세요. SQLite 3.45.3의 빈 DB에서 전체 마이그레이션을 실행하면 [`03944ec69ea4`](./blog/versions/03944ec69ea4_add_is_secret_to_posts.py)의 `ALTER COLUMN is_secret SET NOT NULL` 단계에서 실패합니다. SQLite 테스트는 모델에서 직접 테이블을 생성합니다. 기존 SQLite DB의 스냅샷 생성과 복구는 [백업 가이드](../docs/BACKUPS.md)를 참고하세요.

PostgreSQL 접속 정보를 개별 변수로 지정할 때의 예시입니다.

```env
DB_HOST=localhost
DB_PORT=5432
DB_USER=blog_user
DB_PASSWORD=change-me
DB_NAME=blog_db
```

## 스키마 개요

| 테이블 | 주요 데이터 |
| --- | --- |
| [`posts`](./models/post.py) | 제목, 본문, 슬러그, 요약, 태그, 카테고리, 발행 상태, 비밀글 여부, 조회수, `thumbnail_source` |
| [`images`](./models/image.py) | 저장 키, 원래 파일명, 용량, MIME 유형, 크기, 대체 텍스트, 캡션, 연결된 글과 임시·MCP 관리 여부 |
| [`icons`](./models/icon.py) | 등록 아이콘의 ID, 이름, MIME 유형, 고유 파일명(`storage_key`)과 SHA-256 |
| `mcp_requests`, `mcp_audit`, `mcp_oauth` | 변경 제안, 처리 이력, OAuth 연결 정보 |

### 이미지와 글 연결

- 업로드 직후에는 `images.is_temporary=true`, `post_id=NULL`입니다. 글을 저장하면 본문에 사용한 이미지가 `posts.id`에 연결됩니다.
- 일반 편집기에서 이미지를 본문에서 제거하거나 글을 삭제하면 해당 이미지가 다시 임시 상태로 돌아갑니다.
- 자동 정리는 생성 후 24시간이 지난 미연결 임시 이미지의 파일을 지우고 `deleted_at`을 기록합니다. 삭제 처리 후 7일이 지난 레코드는 영구 삭제합니다. `mcp_managed=true`인 이미지는 두 정리 작업에서 모두 제외됩니다.

### 아이콘 저장소 이전

`posts.thumbnail_source`는 자동 선택일 때 `NULL`, 등록 아이콘일 때 `icon:7`과 같은 값을 저장합니다. [기본 아이콘과 본문 이미지](./README.md#글-썸네일과-아이콘)도 선택할 수 있습니다.

1. 업데이트 전 기존 DB와 본문 업로드를 백업합니다. 이미 아이콘 파일을 사용하는 설치라면 아이콘 디렉터리도 함께 보관합니다.
2. Compose에서는 `icon_files:/app/icon-files` 영구 볼륨을 연결합니다. 직접 실행할 때는 마이그레이션과 서버가 동일한 `ICON_DIR`을 사용하고 해당 경로에 쓸 수 있는지 확인합니다.
3. [`e4ac0b8d87f1`](./blog/versions/e4ac0b8d87f1_icon_volume.py)은 기존 `icons.data`를 파일로 저장하고 다시 읽어 SHA-256을 확인한 뒤 바이너리 열을 제거합니다. 아이콘 ID와 기존 글의 참조는 유지합니다.
4. **관리 → 아이콘**과 기존 글 목록에서 이미지가 열리는지 확인합니다. 이후에는 DB와 본문 이미지, 아이콘 파일을 같은 스냅샷으로 백업합니다.

## 마이그레이션

Docker Compose는 [서버 시작 스크립트](./entrypoint.sh)에서 `alembic upgrade head`를 실행합니다. 직접 실행할 때는 [개발 환경](./README.md#빠른-시작)을 준비한 뒤 저장소 루트에서 다음 명령을 실행합니다.

```bash
cd server
uv run alembic current
uv run alembic upgrade head
uv run alembic current
```

모델 변경에 따른 새 리비전은 `server/`에서 생성합니다. 생성된 SQL과 데이터 이전 절차를 검토하고 별도 DB에서 적용해 보세요.

```bash
uv run alembic revision --autogenerate -m "describe changes"
```

## 백업과 복구

`/admin?tab=backups`에서 만든 ZIP에는 PostgreSQL의 `database.dump` 또는 SQLite의 `database.sqlite3`와 본문 이미지, 등록 아이콘, `manifest.json`이 들어갑니다. ZIP을 열면 비밀글과 MCP 관련 데이터에도 접근할 수 있으므로 보관 위치의 접근 권한을 제한하세요.

예약 설정과 마지막 실행 결과는 백업 폴더의 `.web-blog-backup.json`에 저장됩니다. 스냅샷 목록은 각 ZIP의 매니페스트에서 읽습니다. 복구할 때는 [새 환경에서 복구 시험](../docs/BACKUPS.md#새-환경에서-postgresql-복구-시험) 절차를 따르세요. `.env`와 Redis 상태는 별도로 관리합니다.
