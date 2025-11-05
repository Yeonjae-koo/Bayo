"""
similarity.py
- 정렬된 포즈(_aligned.parquet)를 기준으로 포즈별 템플릿(pose_templates.json 내부 {pose_name})과 비교
- Mahalanobis-like distance (작을수록 유사)
- 출력: 프레임별 distance, 평균 distance, 상위 N z-score, μ/σ 포함
"""

import json
from pathlib import Path
import numpy as np
import os
import pandas as pd
from app.pose_analysis.angles import compute_angles_one, _row_to_xyz_any, ANGLE_NAMES

# ---------------- 설정 ----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_PATH = os.path.join(BASE_DIR, "pose_templates.json")

if not os.path.exists(TEMPLATE_PATH):
    # /backend/pose_analysis/... 으로 잘못 잡혔을 때, app 포함 경로 재검색
    candidate = os.path.join(os.path.dirname(BASE_DIR), "app", "pose_analysis", "pose_templates.json")
    if os.path.exists(candidate):
        TEMPLATE_PATH = candidate
    else:
        # 그래도 없으면 backend 루트 기준으로 마지막 시도
        alt = os.path.join(os.path.dirname(os.path.dirname(BASE_DIR)), "app", "pose_analysis", "pose_templates.json")
        if os.path.exists(alt):
            TEMPLATE_PATH = alt

print(f"[INFO] TEMPLATE_PATH resolved to: {TEMPLATE_PATH}")

# ---------------- 핵심 함수 ----------------
def compare_with_template(aligned_path: str, pose_name: str,
                          sigma_floor: float = 5.0,
                          sigma_scale: float = 1.0,
                          topN: int = 20):
    """
    입력:
        aligned_path : 정렬된 포즈 파일 경로 (_aligned.parquet)
        pose_name    : 비교할 자세 이름 (예: "할라사나")
    출력:
        result = {
            "mean_distance": float,
            "frame_scores": [ {frame, distance}, ... ],
            "top_z_scores": [ {frame, angle, z}, ... ],
            "mu": list,               # 템플릿 평균 각도 (추가)
            "sigma_diag": list,       # 템플릿 표준편차 (추가)
            "pose_templates": dict,   # 전체 템플릿 (추가)
            "template_file": str
        }
    """

    # ---------------- 템플릿 로드 ----------------
    tpl_path = Path(TEMPLATE_PATH)
    if not tpl_path.exists():
        raise FileNotFoundError(f"pose_templates.json not found: {tpl_path}")


    all_tpl = json.loads(tpl_path.read_text(encoding="utf-8"))
    if pose_name not in all_tpl:
        raise KeyError(f"Pose '{pose_name}' not found in pose_templates.json")

    tpl = all_tpl[pose_name]

    # 템플릿에서 각도 정보 로드
    tpl_names = tpl.get("angle_names", [])
    mu = np.array(tpl["mu"], dtype=np.float32)
    sigma = np.array(tpl["sigma_diag"], dtype=np.float32)

    # ANGLE_NAMES 순서에 맞게 정렬 및 누락 각도 보정
    mu_dict = dict(zip(tpl_names, mu))
    sigma_dict = dict(zip(tpl_names, sigma))

    aligned_mu, aligned_sigma = [], []
    for name in ANGLE_NAMES:
        if name in mu_dict:
            aligned_mu.append(mu_dict[name])
            aligned_sigma.append(sigma_dict[name])
        else:
            print(f"[INFO] '{name}' not found in template → 기본값 사용 (mu=120, sigma=10)")
            aligned_mu.append(120.0)
            aligned_sigma.append(10.0)

    mu = np.array(aligned_mu, dtype=np.float32)
    sigma = np.array(aligned_sigma, dtype=np.float32)
    sigma = np.maximum(sigma * sigma_scale, sigma_floor)

    # ---------------- 입력 파일 로드 ----------------
    p = Path(aligned_path)
    if not p.exists():
        raise FileNotFoundError(f"Aligned file not found: {aligned_path}")

    df = pd.read_parquet(p, engine="pyarrow")

    # ---------------- 프레임별 각도 계산 ----------------
    T, K = len(df), len(ANGLE_NAMES)
    theta = np.zeros((T, K), np.float32)
    for t in range(T):
        xyz = _row_to_xyz_any(df.iloc[t])
        theta[t] = compute_angles_one(xyz)

    # ---------------- 거리 계산 ----------------
    Z = (theta - mu[None, :]) / sigma[None, :]
    d = np.sqrt(np.sum(Z * Z, axis=1))  # Mahalanobis-like distance
    mean_d = float(np.mean(d))

    # 프레임별 거리 정보 저장
    frame_scores = [{"frame": int(i), "distance": float(v)} for i, v in enumerate(d)]

    # ---------------- 상위 N 프레임 z-score ----------------
    top_idx = np.argsort(d)[:max(1, topN)]
    z_rows = []
    for i in top_idx:
        for k, name in enumerate(ANGLE_NAMES):
            z_rows.append({
                "frame": int(i),
                "angle": name,
                "z": float(Z[i, k])
            })

    # ---------------- 결과 ----------------
    result = {
        "mean_distance": mean_d,
        "frame_scores": frame_scores,
        "top_z_scores": z_rows,
        "mu": mu.tolist(),             
        "sigma_diag": sigma.tolist(), 
        "pose_templates": all_tpl, 
        "template_file": str(tpl_path),
    }

    print(f"[OK] Pose '{pose_name}' → Template block loaded from pose_templates.json | mean_d={mean_d:.2f}")
    return result


# ---------------- 테스트 실행 ----------------
if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--pose", required=True, help="비교할 포즈 이름 (예: 할라사나)")
    ap.add_argument("--aligned", required=True, help="정렬된 Parquet 파일 경로 (_aligned.parquet)")
    ap.add_argument("--sigma_floor", type=float, default=5.0)
    ap.add_argument("--sigma_scale", type=float, default=1.0)
    ap.add_argument("--topN", type=int, default=20)
    args = ap.parse_args()

    result = compare_with_template(
        aligned_path=args.aligned,
        pose_name=args.pose,
        sigma_floor=args.sigma_floor,
        sigma_scale=args.sigma_scale,
        topN=args.topN
    )

    print("\n결과 요약:")
    print(f"평균 거리: {result['mean_distance']:.2f}")
    print(f"템플릿 파일: {result['template_file']}")
