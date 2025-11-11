# Bayo Frontend
- - -
### 설치
cd frontend 하기

npm i react react-dom react-router-dom   //앱 런타임

npm i @supabase/supabase-js

npm i -D typescript vite @types/react @types/react-dom   //개발 도구 (Vite + TS)

npm i -D tailwindcss postcss autoprefixer  //스타일 (Tailwind + PostCSS)

npm install axios  //axios(프론트백 연동)

npm install react-youtube   //Youtube

npm install @mediapipe/pose @mediapipe/camera_utils     //mediapipe

npm i react-spinners --save  //로딩페이지


### 실행방법
npm run dev


* * *
```
src/
  App.tsx, main.tsx, App.css, index.css
  pages/
    LandingPage.tsx   // 로그인/랜딩
    HomePage.tsx      // 난이도/포즈 목록, 요약 카드
    VideoPage.tsx     // 포즈 상세, YouTube pane + 포즈 추적/피드백/점수 저장
    MyPage.tsx        // 나의 포즈 점수 목록(페이지네이션/삭제)
  layouts/
    HomeLayout.tsx    // 공통 레이아웃(보호된 섹션)
  routes/
    ProtectedRoute.tsx// 인증 보호(세션 없으면 랜딩으로 리다이렉트)
  components/
    YouTubePane.tsx   // 유튜브 재생/구간반복 제어
    Complete.tsx      // 완료 모달/섹션
    TopToast.tsx      // 상단 토스트
    loading.tsx       // 로딩 인디케이터
    Delete.tsx        // 점수 삭제 버튼
    pose_feedback.tsx // 관절 피드백 생성/발화(TTS)
  hooks/
    useSession.ts     // Supabase 세션 수화+구독
    usePoseStream.ts  // MediaPipe Pose + 카메라, WS 송수신/피드백 상태
  api/
    home.ts           // /poses, /users/{id}/summary
    video.ts          // /poses/{id}, /users/{id}/pose_scores(POST)
    mypage.ts         // /users/{id}/pose_scores(GET, DELETE)
    yogaCache.ts      // 세션스토리지 캐시(TTL=5분)
  lib/
    api.ts            // Axios 인스턴스
    supabase.ts       // Supabase 클라이언트
  utils/
    ensureProfileName.ts // 닉네임 보정
    ws.ts               // 현재 호스트 기준 ws/wss URL 생성
  styles/…             // 페이지/컴포넌트별 CSS
  types/mediapipe.d.ts  // Mediapipe 타입 보조

```
