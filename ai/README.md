# Bayo

> **요가 자세 인식 및 평가를 위한 3D Skeleton 기반 분석 파이프라인**

---

## ⚠️ 주의사항
`mediapipe` 라이브러리를 사용할 때는 **Python 3.11 이하 버전**을 권장합니다.  
그 이상의 버전에서는 `mediapipe`가 **정상적으로 설치되지 않거나 작동하지 않을 수 있습니다.**

---

## 📂 Directory Overview

### `data_process`
- **`trimncrop.py`**  
  `bayo_data/json` 폴더의 JSON을 읽고, `bayo_data/mp4`에 있는 영상을 **트리밍 및 크롭(전처리)** 합니다.  
  결과물은 `tnc` 폴더에 저장됩니다.

- **`skele_make3d.py`**  
  전처리된 영상으로부터 **3D 스켈레톤 데이터를 추출**하고, `.parquet` 파일로 저장합니다.  
  결과물은 `skeleton` 폴더에 저장됩니다.

---

### `feature_extract`
- **`align_pose3d.py`**  
  서로 다른 각도에서 촬영된 스켈레톤 데이터를 **방향 정렬(normalization)** 합니다.  
  이를 통해 촬영각도와 관계없이 일관된 관절각을 유지할 수 있습니다.  
  결과물은 `norm` 폴더에 저장됩니다.

- **`pose_templates.py`**  
  방향 정렬된 스켈레톤으로부터 **요가 자세의 안정 구간**을 추출하여  
  각 자세별 **관절각의 중앙값(Median)**, **MAD(중앙값 절대 편차)** 등을 계산한  
  템플릿 파일(`pose_templates_v2.json`)을 `ai` 폴더에 저장합니다.

---

### `pose_evaluation`
- **`compare_file_template.py`**  
  템플릿 파일(`pose_templates_v2.json`)을 읽어, 입력된 데이터(`.parquet`, 방향 정렬 완료 상태)를  
  각 자세 템플릿과 비교하여 **프레임 단위 유사도(d값)** 를 계산합니다.  
  결과물은 `compare_scores_(자세이름).csv`로 저장됩니다.

  - `d` 값은 각 관절각의 z-score를 계산하고,  
    모든 z-score의 제곱합의 제곱근으로 정의됩니다.  
  - 일반적으로 `d ≤ 4`이면 해당 자세로 판정할 수 있습니다.

---

## ▶️ 실행 순서
자세 템플릿 생성을 위한 기본 실행 순서는 다음과 같습니다:

trimncrop.py → skele_make3d.py → align_pose3d.py → pose_templates.py → compare_file_template.py

---

## 💡 템플릿 파일 활용 (실시간 비교용)
이미 만들어진 템플릿 파일(`pose_templates_v2.json`)이 있을 경우,  
실시간 입력 데이터와 비교만 수행하려면 다음 두 단계만 진행하면 됩니다:

(비교할 파일 기준)
1️⃣ align_pose3d.py → 방향 정렬 수행

    python feature_extract/pose_templates.py --pose "(자세이름)" --in_glob "(방향정렬된 파일 경로)" 

2️⃣ pose_evaluation.py → 유사도 계산

    python pose_evaluation/compare_file_template.py --pose "(자세이름)" --out_csv "(저장할 파일이름).csv"

---

## 📘 참고
- 스켈레톤 추출 및 정렬 과정은 `MediaPipe`의 BlazePose를 기반으로 합니다.



