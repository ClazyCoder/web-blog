# ============================================
# FastAPI Server with uv
# ============================================
FROM python:3.12-slim-trixie

WORKDIR /app

# Use pg_dump from the server's PostgreSQL major release.
RUN set -eu; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates curl gpg; \
    key=/etc/apt/keyrings/postgresql.asc; \
    curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc -o "$key"; \
    test "$(gpg --batch --show-keys --with-colons "$key" | awk -F: '/^fpr:/{print $10; exit}')" = B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8; \
    echo "deb [signed-by=$key] https://apt.postgresql.org/pub/repos/apt trixie-pgdg main" > /etc/apt/sources.list.d/pgdg.list; \
    apt-get update; \
    apt-get install -y --no-install-recommends libpq-dev postgresql-client-18; \
    rm -rf /var/lib/apt/lists/*
ENV PATH="/usr/lib/postgresql/18/bin:${PATH}"
RUN pg_dump --version

# uv 설치
RUN pip install --no-cache-dir uv

# 의존성 파일 먼저 복사 (캐시 활용)
COPY pyproject.toml uv.lock ./

# 의존성 설치
RUN uv sync --frozen --no-dev

# 소스 코드 복사
COPY . .

# uploads 디렉토리 생성
RUN mkdir -p uploads/images

# entrypoint 실행 권한 부여
RUN chmod +x entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["./entrypoint.sh"]
