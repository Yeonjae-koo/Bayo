from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse


# FastAPI 기본 설정
app = FastAPI(title="BAYO API", version="1.0.0")

#  CORS 설정
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 배포 후 도메인 지정
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Health Check
@app.get("/health")
def health_check():
    return {"status": "ok", "message": "BAYO Pose Server is running!"}

# Redirect 
@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/docs")