"""
feedback_engine.py
- 템플릿(μ, σ)과 현재 프레임 각도(theta)를 비교
- 각도 차이(diff)와 z-score 계산
- 가장 벗어난 관절 1개를 찾아 피드백용 데이터 반환
"""

import numpy as np
from app.pose_analysis.angles import ANGLE_NAMES


def compute_angle_differences(current_angles: np.ndarray,
                              mu: np.ndarray,
                              sigma: np.ndarray):
    """
    각도 차이 및 z-score 계산
    current_angles: np.array (K,) 현재 프레임의 각도 벡터
    mu, sigma: np.array (K,) 템플릿 평균과 표준편차
    """
    diff = current_angles - mu
    z = diff / (sigma + 1e-6)
    return diff, z


def select_worst_angle(diff: np.ndarray, z: np.ndarray):
    """
    가장 벗어난 관절(절대 z-score 최대)을 선택하고 피드백 정보 구성
    반환:
      {
        "angle_name": str,
        "diff": float,
        "z": float,
        "severity": str,
        "direction": str
      }
    """
    # z-score 절댓값이 가장 큰 인덱스 선택
    idx = int(np.argmax(np.abs(z)))
    name = ANGLE_NAMES[idx]

    diff_val = float(diff[idx])
    z_val = float(z[idx])
    abs_z = abs(z_val)

    # 강도 단계 (z-score 기준)
    if abs_z < 1.0:
        severity = "green"
    elif abs_z < 2.0:
        severity = "yellow"
    else:
        severity = "red"

    # diff < 0 → 너무 굽힘 → 덜 굽혀야 함("less")
    # diff > 0 → 덜 굽힘 → 더 굽혀야 함("more")
    direction = "less" if diff_val < 0 else "more"

    return {
        "angle_name": name,
        "diff": round(diff_val, 2),
        "z": round(z_val, 2),
        "severity": severity,
        "direction": direction
    }


def analyze_pose_frame(theta: np.ndarray,
                       mu: np.ndarray,
                       sigma: np.ndarray):
    """
    하나의 프레임(또는 평균 프레임)에 대한 피드백 분석
    """
    diff, z = compute_angle_differences(theta, mu, sigma)
    return select_worst_angle(diff, z)
