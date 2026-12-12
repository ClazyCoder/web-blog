# 블로그 백업과 복구

**관리 → 백업**(`/admin?tab=backups`)에서 **지금 백업**을 실행합니다. 완료된 ZIP 한 개에 블로그 DB와 업로드 이미지, 등록 아이콘 파일이 들어갑니다. 기존 Bash 작업을 중단하기 전에 첫 스냅샷의 무결성을 확인하고 별도 환경에서 복구를 시험하세요.

> [!IMPORTANT]
> 기존 설치를 업데이트하기 전에는 현재 사용 중인 방법으로 DB와 업로드 파일을 백업하세요. [마이그레이션 `e4ac0b8d87f1`](../server/README.md#글-썸네일과-아이콘)이 DB에 저장된 아이콘을 파일로 옮깁니다. Docker에서는 서버를 시작하기 전에 `icon_files:/app/icon-files` 영구 볼륨을 연결해야 합니다.

## 저장 위치

Docker Compose는 호스트의 `./backups`를 서버 컨테이너의 `/app/backups`에 바인드 마운트합니다. 실행 중인 블로그에서 다른 디스크를 사용하려면 루트 `.env`에 전용 폴더를 지정하고 서버를 다시 생성합니다.

```env
BACKUP_HOST_PATH=/mnt/backup/web-blog
TIMEZONE=Asia/Seoul
```

```bash
docker compose up -d --build --no-deps --force-recreate server
```

폴더에는 서버의 읽기·쓰기·삭제 권한이 필요합니다. 외장 디스크나 NAS의 마운트 상태를 확인하고 임시 DB 덤프와 완성될 ZIP을 함께 저장할 공간을 확보하세요. 설치별로 폴더를 분리하고 웹 공개 경로와 `uploads`, `icon-files` 밖에 두세요.

Docker 없이 실행할 때는 서버의 `BACKUP_DIR`과 `TZ`를 사용합니다. 기본 저장 위치는 서버 작업 디렉터리 아래 `backups`입니다. PostgreSQL은 서버의 실행 경로에 DB 버전과 호환되는 `pg_dump`가 필요합니다.

## 예약과 보관

- 자동 백업은 기본적으로 꺼져 있습니다. 매시간·매일·매주 중 주기와 실행 시각을 선택하고 저장한 뒤 화면의 시간대와 다음 실행 시각을 확인합니다. 서버가 중단되어 놓친 예약은 재시작 시 한 번 보충합니다.
- 기본 보관 개수는 무제한이며 1~365개로 제한할 수 있습니다. 예를 들어 매일 03시, 최근 14개로 설정하면 새 자동 백업의 무결성을 확인한 뒤 오래된 자동 스냅샷을 정리합니다. 수동 백업, 메타데이터를 읽을 수 없는 파일, 다른 형식의 파일은 자동 정리에서 제외됩니다.
- 목록에서 스냅샷별로 무결성 검사, 다운로드, 영구 삭제를 할 수 있습니다. 삭제하면 마운트한 호스트의 파일도 지워집니다. 중요한 사본은 별도 저장소에도 보관하세요.
- 예약 설정과 마지막 실행 결과는 같은 폴더의 `.web-blog-backup.json`에 저장됩니다. 새 설치에서 이전 일정까지 이어받을 필요가 없다면 ZIP만 원래 이름 그대로 복사하고 목록을 새로고침하세요. 이전 자동 스냅샷도 새 폴더의 보관 정책에 포함됩니다.

## 스냅샷 형식

파일명은 `web-blog-YYYYMMDDTHHMMSSZ-<12자리 16진수>.zip`이며 시각은 UTC입니다. 목록은 폴더의 ZIP에서 메타데이터를 읽으므로 기존 DB 없이도 다시 구성됩니다. 별도 Bash 스크립트로 만든 임의 형식의 백업은 자동 인식되지 않습니다.

| ZIP 안의 경로 | 내용 |
| --- | --- |
| `manifest.json` | 형식 버전, 사이트명, 생성 시각과 방식, DB 종류, 글·이미지·아이콘 수, 파일별 크기와 SHA-256 |
| `database.dump` 또는 `database.sqlite3` | PostgreSQL 사용자 지정 형식 덤프 또는 SQLite 데이터베이스 사본. 글, 초안, 비밀글, 등록 아이콘 정보, MCP 관련 데이터 포함 |
| `uploads/images/` | 업로드한 이미지 원본과 GIF, 미연결 파일 등 |
| `icon-files/<storage_key>` | DB에 등록된 아이콘 파일. 파일명은 소문자 16진수 32자리와 확장자 `.svg`, `.png`, `.gif`로 구성 |

목록의 글·이미지 수는 소프트 삭제한 레코드를 제외합니다. 파일 수와 이미지 수는 다를 수 있습니다. 삭제되지 않은 이미지나 등록 아이콘 파일이 누락되면 스냅샷 생성을 중단합니다. 본문 이미지는 DB에 기록된 파일 크기, 아이콘은 SHA-256과 비교합니다. 목록을 불러올 때는 메타데이터만 읽으며, 무결성 검사를 실행하면 ZIP 안의 모든 파일을 매니페스트의 해시와 대조합니다.

> [!WARNING]
> ZIP은 암호화되지 않으며 비공개 데이터가 담겨 있습니다. 백업 경로와 다운로드한 파일의 접근 권한을 제한하세요. 체크섬만으로 생성자를 인증할 수 없으므로 출처가 확실한 백업만 복구하세요. 서버 설정과 비밀값이 담긴 `.env`는 따로 보관해야 합니다. Redis 캐시와 세션 관련 상태는 ZIP에 포함되지 않습니다.

## 새 환경에서 PostgreSQL 복구 시험

복구는 관리 화면 밖에서 진행합니다. 다음 예시는 Linux의 Bash, Docker Compose와 `unzip`을 사용합니다. 별도 체크아웃의 저장소 루트에서 복구용 `.env`를 준비하고 `snapshot`을 실제 파일 경로로 바꾸세요. [새 Compose 프로젝트](https://docs.docker.com/compose/how-tos/project-name/)에서 빈 DB와 새 `uploads`, `icon_files` 볼륨을 사용하며 웹 포트는 열지 않습니다.

```bash
(
  set -euo pipefail
  umask 077
  snapshot=/mnt/backup/web-blog/web-blog-20261213T030000Z-aabbccddeeff.zip
  test -f "$snapshot"
  project="web-blog-recovery-$(date +%s)-$$"
  dc=(docker compose -p "$project" -f docker-compose.yaml)
  BACKUP_HOST_PATH="$(mktemp -d)"
  export BACKUP_HOST_PATH
  printf '복구 프로젝트 %s\n작업 폴더 %s\n' "$project" "$BACKUP_HOST_PATH"
  cp "$snapshot" "$BACKUP_HOST_PATH/"
  name="$(basename "$snapshot")"
  "${dc[@]}" build server
  "${dc[@]}" run --rm -T --no-deps --entrypoint /app/.venv/bin/python server - "$name" <<'PY'
import json, shutil, sys, zipfile
from pathlib import Path
from services.backup_archive import verify_snapshot

root = Path("/app/backups")
verify_snapshot(root, sys.argv[1])
folders = {"uploads/images": Path("/app/uploads/images"), "icon-files": Path("/app/icon-files")}
for folder in folders.values():
    folder.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(root / sys.argv[1]) as archive:
    archive.getinfo("database.dump")
    manifest = json.loads(archive.read("manifest.json"))
    print({key: manifest[key] for key in ("post_count", "image_count", "icon_count")})
    for entry in archive.infolist():
        folder, _, name = entry.filename.rpartition("/")
        if folder in folders and not entry.is_dir():
            with archive.open(entry) as source, (folders[folder] / name).open("xb") as dest:
                shutil.copyfileobj(source, dest)
PY
  "${dc[@]}" up -d --wait db
  unzip -p "$BACKUP_HOST_PATH/$name" database.dump |
    "${dc[@]}" exec -T db sh -c 'pg_restore --single-transaction --no-owner --no-acl -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
  "${dc[@]}" exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
SELECT (SELECT count(*) FROM posts WHERE deleted_at IS NULL) AS posts,
       (SELECT count(*) FROM images WHERE deleted_at IS NULL) AS images,
       (SELECT count(*) FROM icons) AS icons;
SQL
)
```

[pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html)는 한 트랜잭션으로 실행하며 원본의 소유자와 권한 설정은 복원하지 않습니다. 출력된 수치를 매니페스트와 대조하고, 새 환경에서 글과 이미지, 아이콘이 열리는지 확인하세요. 시험 후에도 복구 프로젝트의 DB와 볼륨, 작업 폴더의 ZIP 사본은 남습니다. 운영 전환 전에는 새 인증 키와 비밀번호를 설정하고 MCP 연결과 권한을 검토하세요.

SQLite 백업은 새 로컬 서버의 빈 데이터 경로에 `database.sqlite3`와 `uploads/images/`를 복사한 뒤 `DATABASE_URL`을 해당 SQLite 파일로 지정합니다. `icon-files/`의 내용은 해당 서버의 `ICON_DIR`에 파일명 그대로 복사합니다. 두 방식 모두 서버 시작 전에 [마이그레이션 절차](../server/README_DB.md)를 확인하세요.
