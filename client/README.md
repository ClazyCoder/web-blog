# Web Blog Client

React 19, TypeScript, Vite로 만든 블로그 프런트엔드입니다. 글 읽기와 작성, 이미지·아이콘 관리, 백업 설정을 지원합니다.

## 주요 기능

- 게시글 목록/상세/검색/태그 필터
- 상세 화면의 읽기 진행률, 데스크톱·모바일 목차, 코드 복사와 긴 줄 자동 줄바꿈
- 마크다운 에디터(미리보기, 코드 하이라이트, 수식/다이어그램 지원)
- 이미지 업로드(드래그앤드롭, 붙여넣기, 파일 선택)
- 포레스트 테마, 홈과 전체 글의 왼쪽 썸네일에서 GIF 재생 및 이미지 확대
- 에디터에서 자동 선택, 본문 이미지, 기본·등록 아이콘 선택. 선택한 본문 이미지를 본문에서 빼면 자동 선택으로 저장됩니다.
- 인증 흐름(로그인, 만료 시 자동 토큰 갱신, 보호 라우트)
- 관리자 페이지에서 미연결 이미지 정리, 아이콘 관리, 스냅샷 생성과 예약 설정

## 라우팅

- `/` 홈
- `/board` 게시글 목록
- `/board/:id` 게시글 상세
- `/editor`, `/editor/:id` 글 작성/수정
- `/login` 로그인
- `/admin` 관리자 및 MCP 승인 요청
- `/admin?tab=images` 미연결 이미지 조회 및 정리
- `/admin?tab=icons` 아이콘 등록, 이름 변경, 사용 횟수 확인 및 삭제
- `/admin?tab=backups` 백업 일정과 보관 개수 설정, 스냅샷 생성·검증·다운로드·삭제
- `/unauthorized` 접근 거부

아이콘과 백업 탭은 MCP가 비활성화된 환경에서도 사용할 수 있습니다. 백업 저장 위치는 [서버의 마운트 설정](../docs/BACKUPS.md#저장-위치)에서 지정합니다. 화면의 **새로고침**을 누르면 서버가 해당 폴더에서 스냅샷 정보를 다시 읽습니다.

## 시작하기

[개발용 API 서버](../server/README.md#빠른-시작)를 준비한 뒤 저장소 루트에서 실행합니다.

```bash
cd client
npm ci
cp .env.example .env.local
npm run dev
```

개발 서버 주소는 `http://localhost:5173`입니다.

## 스크립트

```bash
npm run dev      # 개발 서버
npm run build    # 프로덕션 빌드
npm run preview  # 빌드 결과 확인
npm run lint     # ESLint
npm run icons    # 사이트 아이콘 재생성 (ImageMagick 7 필요)
```

사이트 로고를 변경할 때는 `public/forest-cat.svg`를 수정한 뒤 `npm run icons`를 실행합니다. 파비콘, 모바일 홈 화면 아이콘, Windows 앱 아이콘과 타일, 기본 공유 이미지가 함께 갱신됩니다. 생성된 파일도 저장소에 포함하므로 일반 빌드에는 ImageMagick이 필요하지 않습니다.

## 환경 변수

```env
VITE_API_URL=http://localhost:8000
VITE_SITE_NAME=YSG Blog
VITE_ADMIN_EMAIL=admin@example.com
```

> [!TIP]
> Docker Compose 배포 시에는 nginx가 `/api`를 백엔드로 프록시하므로, 브라우저에서 직접 API 주소를 의식하지 않아도 동작합니다.

## 디렉토리 개요

```text
client/
├─ src/components/   # UI 컴포넌트
├─ src/context/      # 인증 상태 관리
├─ src/layouts/      # 페이지 레이아웃
├─ src/routes/       # 페이지 라우트
├─ src/utils/        # API 클라이언트, 파서 등
└─ src/hooks/        # 커스텀 훅
```
