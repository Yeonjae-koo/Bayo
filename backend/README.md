# Bayo Backend

## 📁 프로젝트 폴더 구조
Backend/
app/
├── main.py                     # FastAPI 진입점
├── db.py                       # DB 연결 모듈 (get_conn)
├── routers/                    # 페이지별 라우터 폴더
│   ├── home.py                 # 홈 (요약정보 + 간단한 요가동작 조회)
│   ├── video.py                # 비디오 페이지 (상세조회 + 점수 저장)
│   ├── mypage.py               # 마이페이지 (사용자별 점수 기록 조회)
├── __init__.py


## 🎈 패키지 설치
pip install -r requirements.txt

## 🧨 서버 실행
cd Backend
uvicorn app.main:app --reload

## .env 설정
노션 Bayo Account > Supabase 연결에 있습니다.