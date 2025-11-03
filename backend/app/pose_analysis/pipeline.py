"""
pipeline.py (async, realtime)
- WebSocket에서 1초마다 저장되는 parquet 파일을 즉시 처리
- 단계: normalize -> angles -> similarity
- 이벤트 루프를 막지 않도록 CPU/IO 작업은 asyncio.to_thread로 실행
"""

from __future__ import annotations
import os
import asyncio
from typing import Dict, Any, Optional

import numpy as np
import pandas as pd

# 내부 모듈
from app.pose_analysis.normalize import process_pose_file as _normalize_file
from app.pose_analysis.angles import process_aligned_file as _angles_file
from app.pose_analysis.similarity import compare_with_template as _compare_tpl

async def process_after_save(
    parquet_path: str,
    pose_name: Optional[str] = None,
    *,
    compute_angles: bool = True,
    compute_similarity: bool = True,
    sigma_floor: float = 5.0,
    sigma_scale: float = 1.0,
    topN: int = 20,
) -> Dict[str, Any]:
    """저장된 parquet 파일 1개 즉시 처리"""
    if not os.path.exists(parquet_path):
        return {"error": f"file not found: {parquet_path}"}

    aligned_path = await asyncio.to_thread(_normalize_file, parquet_path)
    if not aligned_path or not os.path.exists(aligned_path):
        return {"error": "normalize failed", "aligned_path": aligned_path}

    angles_path, theta_mean = None, None
    if compute_angles:
        angles_path = await asyncio.to_thread(_angles_file, aligned_path)
        if angles_path and os.path.exists(angles_path):
            df_angles = pd.read_parquet(angles_path)
            theta_mean = df_angles.mean(axis=0).to_numpy()
        else:
            print(f"[WARN] angles file not found: {angles_path}")

    sim_result, mu, sigma_diag = None, None, None
    if compute_similarity and pose_name:
        sim_result = await asyncio.to_thread(
            _compare_tpl,
            aligned_path,
            pose_name,
            sigma_floor=sigma_floor,
            sigma_scale=sigma_scale,
            topN=topN,
        )
        if isinstance(sim_result, dict):
            mu = np.array(sim_result.get("mu")) if sim_result.get("mu") is not None else None
            sigma_diag = np.array(sim_result.get("sigma_diag")) if sim_result.get("sigma_diag") is not None else None

    return {
        "aligned_path": aligned_path,
        "angles_path": angles_path,
        "angles": theta_mean.tolist() if theta_mean is not None else None,
        "similarity": sim_result,
        "mu": mu.tolist() if isinstance(mu, np.ndarray) else mu,
        "sigma_diag": sigma_diag.tolist() if isinstance(sigma_diag, np.ndarray) else sigma_diag,
    }
