# <img src="./client/public/forest-cat.svg" width="36" height="36" alt=""> Web Blog

React와 FastAPI로 만든 개인 블로그입니다. 마크다운으로 글을 쓰고, 본문 이미지나 직접 등록한 아이콘을 썸네일로 선택할 수 있습니다. 관리자 화면에서 글과 파일을 ZIP 하나로 백업하고 MCP를 통해 들어온 변경 제안을 검토합니다.

[설치](#docker-compose로-시작하기) · [첫 백업](#첫-백업-만들기) · [복구 가이드](./docs/BACKUPS.md) · [MCP와 OAuth](./docs/MCP.md) · [프런트엔드](./client/README.md) · [서버 API](./server/README.md) · [DB 관리](./server/README_DB.md)

## 주요 기능

- **글쓰기** — 실시간 미리보기, 이미지 업로드와 붙여넣기(파일당 5 MiB), 코드 하이라이트, KaTeX 수식, Mermaid 다이어그램을 지원합니다. 초안으로 저장하거나 비밀글로 발행할 수 있습니다.
- **읽기** — 포레스트 테마에서 검색과 태그 필터로 글을 찾습니다. 상세 화면에는 목차와 읽기 진행률이 표시되며, 코드 블록은 복사하거나 긴 줄에 자동 줄바꿈을 적용할 수 있습니다.
- **썸네일** — 작성·수정 화면에서 자동 선택, 본문 이미지, 기본 픽셀 아이콘 7종, 등록한 아이콘 중 하나를 고릅니다. 홈과 전체 글 목록에서 GIF가 재생됩니다.
- **관리** — 연결되지 않은 이미지 정리, 아이콘 관리, 예약 백업을 지원합니다. MCP를 켜면 AI가 제안한 글·이미지 변경과 SVG 등록을 관리자가 건별로 승인할 수 있습니다.

## Docker Compose로 시작하기

> [!IMPORTANT]
> **기존 설치를 업데이트할 때**는 DB와 업로드 파일을 먼저 백업하고 기존 `.env`를 유지하세요. `icon_files:/app/icon-files` 볼륨이 연결되는지 확인하세요. 서버가 시작되면 [아이콘 마이그레이션](./server/README_DB.md#아이콘-저장소-이전)이 DB의 아이콘을 `icon_files` 볼륨으로 옮깁니다. 기존 아이콘 ID와 글 연결은 유지됩니다.

새로 설치할 때는 저장소 루트에서 환경 변수 예시를 복사합니다.

```bash
cp .env.example .env
```

[루트 환경 변수 예시](./.env.example)를 참고해 `.env`의 필수값을 설정합니다.

| 필수 변수 | 설정 방법 |
| --- | --- |
| `SITE_URL` | 브라우저에서 사용할 공개 주소를 지정합니다. 예를 들어 `https://blog.example.com`을 사용합니다. |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | 관리자 로그인 계정과 비밀번호를 설정합니다. |
| `SECRET_KEY` | JWT 서명에 사용할 고유한 비밀키를 설정합니다. |
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD` | DB와 Redis에 서로 다른 비밀번호를 설정합니다. |

예시 비밀번호와 비밀키를 교체한 뒤 구성을 확인하고 실행합니다.

```bash
docker compose config -q
docker compose up -d --build
docker compose ps
```

- 기본 접속 주소는 [http://localhost:8080](http://localhost:8080)입니다. 운영 환경에서는 HTTPS로 연결한 `SITE_URL`의 `/login`에서 로그인합니다.
- nginx가 `/api/` 요청을 FastAPI에 전달합니다. Compose에서는 서버의 `8000` 포트를 호스트에 공개하지 않으며 `ENV=production`으로 실행해 API 문서를 비활성화합니다.

## 저장소와 백업

| 데이터 | Compose 저장소 | 컨테이너 경로 |
| --- | --- | --- |
| PostgreSQL 18 | `pgdata` 볼륨 | `/var/lib/postgresql/data/pgdata` |
| Redis | `redisdata` 볼륨 | `/data` |
| 본문 이미지 | `uploads` 볼륨 | `/app/uploads/images` |
| 등록 아이콘 | `icon_files` 볼륨 | `/app/icon-files` |
| 스냅샷과 예약 설정 | `BACKUP_HOST_PATH` 바인드 마운트 | `/app/backups` |

백업은 기본적으로 호스트의 `./backups`에 저장합니다. 다른 디스크에 저장하려면 루트 `.env`에서 서버가 쓸 수 있는 전용 폴더와 시간대를 지정합니다. 실행 중에 경로를 바꾼 경우 `docker compose up -d server`로 마운트를 반영합니다.

```env
BACKUP_HOST_PATH=/mnt/backup/web-blog
TIMEZONE=Asia/Seoul
```

### 첫 백업 만들기

1. **관리 → 백업**(`/admin?tab=backups`)에서 **지금 백업**을 누릅니다. DB, 본문 이미지, 등록 아이콘과 `manifest.json`이 ZIP 하나에 저장됩니다.
2. 목록에서 글·이미지·아이콘 수를 확인하고 **무결성 검사**를 실행합니다. 각 스냅샷을 다운로드하거나 삭제할 수 있습니다. 삭제하면 호스트의 ZIP도 지워집니다.
3. 예약하려면 **자동 백업**을 켜고 매시간·매일·매주 중 주기와 시각을 선택합니다. **설정 저장** 후 다음 실행 시각을 확인합니다.

자동 백업은 기본적으로 꺼져 있으며 보관 개수는 무제한입니다. 최근 14개로 제한하면 새 자동 백업의 무결성을 확인한 뒤 14개를 초과한 자동 백업을 오래된 순서로 삭제합니다. 수동 백업은 유지됩니다.

다른 설치로 옮길 때는 이 블로그에서 만든 ZIP을 **원래 파일명 그대로** 백업 폴더에 넣고 **새로고침**을 누릅니다. 목록은 ZIP 안의 정보를 읽어 구성합니다. 기존 Bash 스크립트로 만든 별도 형식의 백업은 자동 인식하지 않습니다.

> [!WARNING]
> ZIP은 암호화되지 않으며 비밀글과 MCP 데이터가 포함될 수 있습니다. 웹에서 직접 접근할 수 없는 곳에 보관하세요. `.env`와 Redis 상태는 포함되지 않습니다. 기존 백업 작업을 중단하기 전에 [별도 환경에서 복구를 시험하세요](./docs/BACKUPS.md#새-환경에서-postgresql-복구-시험).

## 썸네일과 아이콘

자동 선택은 글에 연결된 이미지 중 가장 먼저 업로드한 파일을 사용합니다. 이미지가 없으면 태그에 맞는 기본 아이콘을 표시합니다. 본문에 여러 이미지가 있으면 에디터의 **썸네일**에서 원하는 이미지를 직접 지정할 수 있습니다.

**관리 → 아이콘**(`/admin?tab=icons`)에서 SVG, PNG, JPEG, WebP, GIF를 등록하고 이름과 사용 글 수를 확인합니다. 초안이나 발행한 글에서 사용 중인 아이콘은 해당 글의 썸네일을 교체한 뒤 삭제할 수 있습니다. [MCP로 SVG 등록을 제안하는 방법](./docs/MCP.md#아이콘과-대표-이미지)도 제공합니다.

## 배포 설정

- `BIND_ADDRESS`는 호스트에서 8080 포트를 열 주소입니다. 기본값은 `0.0.0.0`입니다.
- `POSTGRES_DB`와 `POSTGRES_USER`의 기본값은 각각 `blog_db`와 `blog_user`입니다.
- `SITE_NAME`과 `ADMIN_EMAIL`은 프런트엔드 빌드에 포함됩니다. 변경한 뒤에는 `docker compose up -d --build`로 다시 빌드합니다.
- `MCP_ENABLED`의 기본값은 `false`입니다. 이미지, 아이콘, 백업 관리는 MCP를 꺼도 사용할 수 있습니다.

### Cloudflare Tunnel

`CF_TRUSTED_PROXY`는 다음 세 가지 값을 지원합니다.

| 값 | 의미 |
| --- | --- |
| `unix:` | TCP로 전달된 Cloudflare 헤더를 신뢰하지 않음(기본값) |
| `auto` | nginx 컨테이너의 IPv4 기본 게이트웨이만 신뢰 |
| 단일 IP | 지정한 프록시 IP 하나만 신뢰 |

같은 호스트에서 호스트 네트워크 모드로 cloudflared를 실행하는 경우 아래와 같이 설정합니다.

```env
SITE_URL=https://blog.example.com
BIND_ADDRESS=127.0.0.1
CF_TRUSTED_PROXY=auto
```

Cloudflare Tunnel의 대상 주소는 `http://127.0.0.1:8080`으로 설정합니다. `auto`는 nginx 컨테이너의 IPv4 기본 게이트웨이를 감지해 해당 IP만 신뢰합니다. 감지에 실패하면 nginx가 시작되지 않습니다.

다른 호스트나 브리지 네트워크에서 cloudflared를 실행하거나 별도 리버스 프록시를 사용하면 Docker 네트워크와 nginx 로그에서 직접 연결된 프록시의 IP를 확인한 뒤 `CF_TRUSTED_PROXY`에 지정합니다. 전체 사설 대역, Cloudflare 전체 CIDR, `0.0.0.0/0`, `*`는 지정하지 마세요.

## 로컬 개발

`server/`는 Python 3.12 이상과 uv로 실행하며 FastAPI, SQLAlchemy, Alembic을 사용합니다. `client/`는 React 19, TypeScript, Vite, Tailwind CSS로 구성되며 Docker 빌드는 Node.js 22를 사용합니다.

PostgreSQL과 Redis를 준비하고 [서버 설정](./server/README.md#빠른-시작)에 따라 `server/.env`를 작성합니다. 로컬 PostgreSQL 백업에는 서버 버전과 호환되는 `pg_dump`가 필요합니다.

저장소 루트에서 터미널 두 개를 열고 각각 실행합니다.

```bash
# 서버 · http://localhost:8000
cd server
uv sync
uv run alembic upgrade head
uv run python main.py
```

```bash
# 클라이언트 · http://localhost:5173
cd client
cp .env.example .env.local
npm ci
npm run dev
```

[서버 테스트와 API](./server/README.md) · [클라이언트 빌드와 검사](./client/README.md) · [데이터베이스와 마이그레이션](./server/README_DB.md)
