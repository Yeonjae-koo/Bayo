"""
pipeline.py (async, realtime)
- WebSocket에서 1초마다 저장되는 parquet 파일을 즉시 처리
- 단계: normalize -> angles -> similarity
- 이벤트 루프를 막지 않도록 CPU/IO 작업은 asyncio.to_thread로 실행
"""

from __future__ import annotations
import os
import asyncio
from pathlib import Path
from typing import Callable, Dict, Any, Optional

import numpy as np
import pandas as pd

# 내부 모듈
from app.pose_analysis.normalize import process_pose_file as _normalize_file
from app.pose_analysis.angles import process_aligned_file as _angles_file
from app.pose_analysis.similarity import compare_with_template as _compare_tpl


# ---------------------------------------------------------
# 1) 단일 파일 즉시 처리 (저장 직후 호출)
# ---------------------------------------------------------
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
    """
    저장된 raw parquet 파일 1개를 즉시 처리.
    - normalize -> aligned_path
    - (opt) angles -> angles_path
    - (opt) similarity (pose_name 필요)

    Returns:
        {
          "aligned_path": str,
          "angles_path": Optional[str],
          "similarity": Optional[dict],  # compare_with_template 반환
        }
    """
    if not os.path.exists(parquet_path):
        return {"error": f"file not found: {parquet_path}"}

    # 1) normalize (sync 함수 -> thread에서 실행)
    aligned_path = await asyncio.to_thread(_normalize_file, parquet_path)
    if not aligned_path or not os.path.exists(aligned_path):
        return {"error": "normalize failed", "aligned_path": aligned_path}

    angles_path = None
    if compute_angles:
        angles_path = await asyncio.to_thread(_angles_file, aligned_path)
        if not angles_path or not os.path.exists(angles_path):
            return {
                "error": "angles failed",
                "aligned_path": aligned_path,
                "angles_path": angles_path,
            }

    sim_result = None
    if compute_similarity:
        if not pose_name:
            return {
                "error": "pose_name required for similarity",
                "aligned_path": aligned_path,
                "angles_path": angles_path,
            }
        # similarity는 aligned 기준(내부에서 각도 재계산)으로 비교
        sim_result = await asyncio.to_thread(
            _compare_tpl,
            aligned_path,
            pose_name,
            sigma_floor=sigma_floor,
            sigma_scale=sigma_scale,
            topN=topN,
        )

    return {
        "aligned_path": aligned_path,
        "angles_path": angles_path,
        "similarity": sim_result,
    }


# ---------------------------------------------------------
# 2) 디렉터리 감시형 처리 (선택) — 새 parquet를 자동 처리
#    (이미 pose_ws에서 저장 직후 경로를 알고 있으면 보통은 1)만 쓰면 됩니다)
# ---------------------------------------------------------
class RealtimePipelineWatcher:
    """
    특정 save_dir을 폴링하여 새로 생성되는 raw parquet 파일을 자동 처리.
    - *_aligned.parquet / *_angles.parquet 은 스킵
    - 이미 처리한 파일은 재처리하지 않음
    - on_result 콜백으로 결과 전달 (async 가능)
    """

    def __init__(
        self,
        save_dir: str,
        pose_name: Optional[str],
        *,
        poll_interval: float = 0.5,
        compute_angles: bool = True,
        compute_similarity: bool = True,
        sigma_floor: float = 5.0,
        sigma_scale: float = 1.0,
        topN: int = 20,
    ):
        self.save_dir = Path(save_dir)
        self.pose_name = pose_name
        self.poll_interval = poll_interval
        self.compute_angles = compute_angles
        self.compute_similarity = compute_similarity
        self.sigma_floor = sigma_floor
        self.sigma_scale = sigma_scale
        self.topN = topN

        self._processed: set[str] = set()
        self._task: Optional[asyncio.Task] = None
        self._running = False

    def _is_raw_parquet(self, p: Path) -> bool:
        return (
            p.suffix.lower() == ".parquet"
            and not p.name.endswith("_aligned.parquet")
            and not p.name.endswith("_angles.parquet")
        )

    async def start(self, on_result: Optional[Callable[[str, Dict[str, Any]], Any]] = None):
        """
        감시 시작. 새 파일 발견 시 process_after_save 실행.
        on_result(file_path, result_dict) 콜백은 sync/async 모두 지원.
        """
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run(on_result))

    async def stop(self):
        self._running = False
        if self._task:
            await asyncio.sleep(0)  # allow task to observe _running flag
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run(self, on_result: Optional[Callable[[str, Dict[str, Any]], Any]]):
        while self._running:
            try:
                if not self.save_dir.exists():
                    await asyncio.sleep(self.poll_interval)
                    continue

                for p in sorted(self.save_dir.glob("*.parquet")):
                    if not self._is_raw_parquet(p):
                        continue
                    if p.as_posix() in self._processed:
                        continue

                    res = await process_after_save(
                        p.as_posix(),
                        self.pose_name,
                        compute_angles=self.compute_angles,
                        compute_similarity=self.compute_similarity,
                        sigma_floor=self.sigma_floor,
                        sigma_scale=self.sigma_scale,
                        topN=self.topN,
                    )
                    self._processed.add(p.as_posix())

                    if on_result:
                        if asyncio.iscoroutinefunction(on_result):
                            await on_result(p.as_posix(), res)
                        else:
                            on_result(p.as_posix(), res)

            except Exception as e:
                # 에러는 로깅 후 계속 진행
                print(f"[Watcher ERROR] {e}")

            await asyncio.sleep(self.poll_interval)
