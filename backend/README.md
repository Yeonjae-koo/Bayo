# Bayo Backend

## 📁 프로젝트 폴더 구조
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                      # FastAPI 진입점 (라우터 등록 등)
│   ├── pose_ws.py                   # 🧠 WebSocket 실시간 포즈 수신 & 피드백 전송
│   │
│   ├── pose_analysis/               # 🧩 포즈 분석 파이프라인
│   │   ├── __init__.py
│   │   ├── normalize.py             # (1) 정규화 모듈 — 좌표 중심화 및 스케일링
│   │   ├── angles.py                # (2) 각도 계산 — 관절별 벡터, 끼인각 계산
│   │   ├── similarity.py            # (3) 템플릿과 유사도 비교 (Mahalanobis distance)
│   │   ├── pipeline.py              # (4) 위 세 단계 통합 실행 (process_after_save)
│   │   ├── templates/
│   │       └── 할라사나.json       # 🧘 포즈별 템플릿 데이터 (각도 평균, 분산 등)
│   │
│   └── routers/                    # 페이지별 라우터 폴더
│       ├── __init__.py
│       ├── home.py                 # 홈 (요약정보 + 간단한 요가동작 조회)
│       ├── video.py                # 비디오 페이지 (상세조회 + 점수 저장)  
│       └── mypage.py               # 마이페이지 (사용자별 점수 기록 조회)
│
├── pose_data/                       # 📦 실시간 수집 데이터 저장소
│   └── raw/
│       └── {user_id}/
│           └── {connect_time}/
│               ├── score_log.csv                    # 점수 로그 (front에 전달되는 로그 저장)
│               ├── session_summary.json             # 세션 로그 (자세 판단 후 8초 평균 점수 및 세션 기록 저장)
│               ├── 이하 세션 종료시 삭제──────────────────
│               ├── 20251031_104219.parquet          # 원본 수신 프레임
│               ├── 20251031_104219_aligned.parquet  # normalize 결과
│               └── 20251031_104219_angles.parquet   # 각도 계산 결과
└── README.md


## 🎈 패키지 설치
pip install -r requirements.txt

## 🧨 서버 실행
cd Backend
uvicorn app.main:app --reload

## .env 설정
notion : Bayo Account > Supabase 연결에 있습니다.