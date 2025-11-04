# Bayo Backend

## 📁 프로젝트 폴더 구조
<span style="color:#2aa198;">```plaintext</span>
backend/
├── app/
│   ├── __init__.py
│   │
│   ├── main.py                      # FastAPI 진입점 — 라우터 등록 및 서버 초기화
│   ├── pose_ws.py                   # WebSocket: 실시간 포즈 수신·저장·피드백 전송
│   │                                #  - 1초마다 parquet 파일 저장
│   │                                #  - process_after_save()로 즉시 분석
│   │                                #  - 거리 기반 "좋아요/나빠요" 및 각도별 세부 피드백 처리
│   │
│   ├── pose_analysis/               # 포즈 분석 파이프라인 (핵심 분석 엔진)
│   │   ├── __init__.py
│   │   │
│   │   ├── normalize.py             # (1) 좌표 정규화 — 중심점 기준 좌표 및 스케일 보정
│   │   ├── angles.py                # (2) 각도 계산 — 관절별 벡터 및 끼인각 계산
│   │   ├── similarity.py            # (3) 유사도 계산 — Mahalanobis 거리 기반
│   │   ├── pipeline.py              # (4) 통합 실행 (normalize → angles → similarity)
│   │   │                            #     • process_after_save(): 비동기 즉시 처리용
│   │   │
│   │   ├── feedback_engine.py       # (5) 피드백 분석 — 각도 편차(z-score) 기반 부위별 코칭
│   │   │                            #     • analyze_pose_frame(): 기준에서 가장 벗어난 관절 분석
│   │   │
│   │   └── pose_templates.json      # 포즈별 기준 템플릿(평균 μ, 표준편차 σ)
│   │
│   └── routers/                     # REST API 라우터 (페이지별 엔드포인트)
│       ├── __init__.py
│       ├── home.py                  # 홈 화면용: 요가 포즈 요약 및 추천 목록 제공
│       ├── video.py                 # 비디오 분석 페이지: 점수 기록 및 세션 상세 저장
│       └── mypage.py                # 마이페이지: 사용자별 세션 로그, 평균 점수 조회
│
├── pose_data/                       # 실시간 수집 데이터 저장소 (세션별 구조)
│   └── raw/
│       └── {user_id}/
│           └── {connect_time}/
│               ├── score_log.csv                # 세션 중 실시간 피드백 로그
│               ├── session_summary.json         # 세션 종료 후 요약 저장 (평균 점수, 프레임 수 등)
│               │
│               ├── 20251103_150200.parquet          # 원본 포즈 데이터
│               ├── 20251103_150200_aligned.parquet  # 정규화 결과
│               ├── 20251103_150200_angles.parquet   # 각도 계산 결과
│               └── (세션 종료 시 임시 파일 자동 삭제)
│
├── requirements.txt                 # Python 의존성 목록 (fastapi, mediapipe, pyarrow 등)
├── .env                             # 환경 변수 (API 키, 포트 등)
└── README.md                        # 프로젝트 설명 및 실행 가이드
<span style="color:#2aa198;">```</span>

## 🎈 패키지 설치
pip install -r requirements.txt

## 🧨 서버 실행
cd Backend
uvicorn app.main:app --reload

## .env 설정
notion : Bayo Account > Supabase 연결에 있습니다.
