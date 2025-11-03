# Bayo Backend

## 📁 프로젝트 폴더 구조
backend/
├── app/
│   ├── __init__.py
│   │
│   ├── main.py                      # 🚀 FastAPI 진입점 — 라우터 등록, 서버 초기화
│   ├── pose_ws.py                   # 🧠 WebSocket: 실시간 포즈 수신·저장·피드백 전송
│   │                                #  - 1초마다 parquet 저장
│   │                                #  - process_after_save()로 즉시 분석
│   │                                #  - 거리 기반 "좋아요/나빠요" + 각도별 세부 피드백
│   │
│   ├── pose_analysis/               # 🧩 포즈 분석 파이프라인 (핵심 분석 엔진)
│   │   ├── __init__.py
│   │   │
│   │   ├── normalize.py             # (1) 좌표 정규화 — 중심점 기준 좌표/스케일 보정
│   │   ├── angles.py                # (2) 각도 계산 — 관절별 벡터 및 끼인각 산출
│   │   ├── similarity.py            # (3) 유사도 계산 — Mahalanobis distance 기반
│   │   ├── pipeline.py              # (4) 통합 실행 (normalize → angles → similarity)
│   │   │                            #      • process_after_save(): async 즉시처리 버전
│   │   │                            #      • 실시간 WebSocket 호출용으로 최적화됨
│   │   │
│   │   ├── feedback_engine.py       # (5) 피드백 분석 — 각도 편차(z-score) 기반 부위별 코칭
│   │   │                            #      • analyze_pose_frame(): θ, μ, σ 비교 후 가장 벗어난 관절 반환
│   │   │
│   │   └── pose_templates.json      # 📚 포즈별 기준 템플릿(μ, σ)
│   └── routers/                     # 🌐 REST API 라우터 (웹 페이지별 endpoint)
│       ├── __init__.py
│       ├── home.py                  # 홈 화면용: 요가 포즈 요약 / 추천 목록 제공
│       ├── video.py                 # 비디오 분석 페이지: 점수 기록 / 상세 세션 저장
│       └── mypage.py                # 마이페이지: 사용자별 세션 로그, 평균 점수 조회
│
├── pose_data/                       # 📦 실시간 수집 데이터 저장소 (세션별 구조)
│   └── raw/
│       └── {user_id}/
│           └── {connect_time}/
│               ├── score_log.csv                    # ✅ 세션 중 실시간 피드백 로그
│               ├── session_summary.json             # ✅ 세션 종료 후 요약 저장 (평균 점수, 프레임 수 등)
│               │
│               ├── 20251103_150200.parquet          # (임시) 원본 포즈 데이터
│               ├── 20251103_150200_aligned.parquet  # normalize 결과
│               ├── 20251103_150200_angles.parquet   # 각도 계산 결과
│               └── (세션 종료 시 자동 삭제됨)
│
├── requirements.txt                 # 📦 Python 의존성 목록 (fastapi, mediapipe, pyarrow 등)
├── .env                             # 🔐 환경 변수 (API 키, 포트 등)
└── README.md                        # 📖 프로젝트 설명 및 실행 가이드


## 🎈 패키지 설치
pip install -r requirements.txt

## 🧨 서버 실행
cd Backend
uvicorn app.main:app --reload

## .env 설정
notion : Bayo Account > Supabase 연결에 있습니다.