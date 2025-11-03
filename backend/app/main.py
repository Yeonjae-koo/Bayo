from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

# 각 페이지별 라우터 임포트
from app.routers import home, video, mypage
from app import ws_pose

# FastAPI 기본 설정
app = FastAPI(
    title="BAYO API",
    version="1.0.0",
    description="🐥안녕하BAYO🐣나는BAYO이건독스다BAYO🐤"
)

origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    # 필요 시 추가: 실제 배포 도메인 등
]

# CORS 설정
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # 개발 중 전체 허용
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 페이지별 라우터 등록
app.include_router(home.router)
app.include_router(video.router)
app.include_router(mypage.router)
app.include_router(ws_pose.router)

# ws-test용
"""print("🧩 Registered routes:")
for route in app.routes:
    # WebSocketRoute는 .methods 속성이 없음 → 예외처리 필요
    methods = getattr(route, "methods", None)
    if methods:
        print(route.path, methods)
    else:
        print(route.path, "[WebSocket]")"""

# Redirect
@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/docs")

# Health Check
@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok"}
