# extract_stable_segments.py
import numpy as np
import pandas as pd
import json
from pathlib import Path
import argparse

def ema(x, alpha=0.3):
    """NaN 보존형 EMA. 유효값만 업데이트."""
    y = np.copy(x).astype(np.float32)
    prev = np.nan
    for i in range(len(y)):
        v = y[i]
        if np.isfinite(v):
            prev = v if not np.isfinite(prev) else (alpha * v + (1 - alpha) * prev)
            y[i] = prev
        else:
            y[i] = np.nan
    return y

def frame_valid_mask(angles, min_valid_ratio=0.7):
    """프레임별 유효 각도 비율로 valid mask 생성."""
    K = angles.shape[1]
    valid_counts = np.sum(np.isfinite(angles), axis=1)
    return (valid_counts >= (min_valid_ratio * K))

def speed_score(angles, ema_alpha=0.3):
    """
    각속도 기반 스코어: sqrt(mean((Δθ)^2 across K))
    낮을수록 안정. NaN-safe.
    """
    # Δθ
    diff = np.diff(angles, axis=0)
    # 프레임 정렬: 맨 앞에 NaN 한 줄 추가해 길이 T 맞춤
    diff = np.vstack([np.full((1, angles.shape[1]), np.nan, dtype=np.float32), diff])
    # 프레임별 K차원 L2: nanmean으로 채널 평균
    sq = diff ** 2
    s = np.sqrt(np.nanmean(sq, axis=1))
    # EMA로 약간 평활
    s = ema(s, alpha=ema_alpha)
    return s

def rolling_var_score(angles, win):
    """
    롤링 분산 기반 스코어: mean_t(var_t,k over window)
    낮을수록 안정. NaN-safe.
    """
    T, K = angles.shape
    out = np.full(T, np.nan, dtype=np.float32)
    # 각 채널별 롤링 분산 -> 프레임별 nanmean
    for t in range(T):
        a = max(0, t - win // 2)
        b = min(T, t + (win - win // 2))
        seg = angles[a:b]  # (w, K)
        if seg.shape[0] < 2:
            continue
        v = np.nanvar(seg, axis=0)
        out[t] = np.nanmean(v)
    return out

def contiguous_segments(mask):
    """True/1 연속 구간을 (start, end) 닫힌구간 형태로 반환. end는 포함 인덱스."""
    segs = []
    on = False
    s = 0
    for i, m in enumerate(mask.astype(bool)):
        if m and not on:
            on = True; s = i
        elif not m and on:
            on = False; segs.append((s, i - 1))
    if on:
        segs.append((s, len(mask) - 1))
    return segs

def filter_and_rank_segments(segs, score, min_len):
    """
    길이 필터 후 랭킹: (평균 score 오름차순, 길이 내림차순)
    """
    out = []
    for (a, b) in segs:
        L = b - a + 1
        if L < min_len:
            continue
        seg_score = np.nanmean(score[a:b+1])
        out.append((a, b, L, seg_score))
    out.sort(key=lambda x: (x[3], -x[2]))  # score asc, length desc
    return out

def process_file(path_angles, out_dir, fps=8.0, method="speed", pct=40,
                 win_sec=1.5, ema_alpha=0.3, min_dur_sec=1.5,
                 min_valid_ratio=0.7, topn=3):
    """
    path_angles: *_angles.npy 또는 *_angles.csv
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = path_angles.stem.replace("_angles", "")
    # 로드
    if path_angles.suffix == ".npy":
        angles = np.load(path_angles)  # (T, K)
        columns = None
    else:
        df = pd.read_csv(path_angles)
        columns = list(df.columns)
        angles = df.values.astype(np.float32)

    T, K = angles.shape
    valid = frame_valid_mask(angles, min_valid_ratio=min_valid_ratio)

    # 스코어 계산
    win = max(2, int(round(win_sec * fps)))
    if method == "speed":
        score = speed_score(angles, ema_alpha=ema_alpha)  # 낮을수록 안정
    else:
        score = rolling_var_score(angles, win=win)        # 낮을수록 안정

    # 유효 프레임만으로 임계치 계산 (백분위)
    score_for_thr = score[valid & np.isfinite(score)]
    if score_for_thr.size == 0:
        print(f"[WARN] {stem}: no valid frames for threshold; skipping.")
        return

    thr = np.nanpercentile(score_for_thr, pct)
    stable = (score <= thr) & valid & np.isfinite(score)

    # 런-렝스 필터
    min_len = max(1, int(round(min_dur_sec * fps)))
    segs_all = contiguous_segments(stable)
    segs_ranked = filter_and_rank_segments(segs_all, score, min_len=min_len)

    # 상위 N개만 채택 → 최종 마스크
    final_mask = np.zeros(T, dtype=np.uint8)
    chosen = segs_ranked[:topn]
    for (a, b, _, _) in chosen:
        final_mask[a:b+1] = 1

    # 저장
    # 프레임 단위 산출물
    np.save(out_dir / f"{stem}_angles_score.npy", score.astype(np.float32))
    np.save(out_dir / f"{stem}_angles_stable_mask.npy", final_mask)

    # 세그먼트 요약
    rows = []
    for (a, b, L, s) in chosen:
        rows.append({
            "clip": stem,
            "start": int(a),
            "end": int(b),
            "len": int(L),
            "start_s": round(a / fps, 3),
            "end_s": round(b / fps, 3),
            "mean_score": float(s)
        })
    # 파일 저장
    seg_csv = out_dir / f"{stem}_angles_segments.csv"
    seg_json = out_dir / f"{stem}_angles_segments.json"
    pd.DataFrame(rows).to_csv(seg_csv, index=False)
    with open(seg_json, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

    print(f"[OK] {stem}: {len(chosen)} segs, thr={thr:.4f} saved → {seg_csv.name}")

def process_dir(src_dir, out_dir, fps=8.0, method="speed", pct=40,
                win_sec=1.5, ema_alpha=0.3, min_dur_sec=1.5,
                min_valid_ratio=0.7, topn=3):
    src_dir = Path(src_dir); out_dir = Path(out_dir)
    files = sorted(list(src_dir.glob("*_angles.npy")) + list(src_dir.glob("*_angles.csv")))
    if not files:
        print(f"[WARN] no *_angles.npy/.csv found in {src_dir}")
        return
    for p in files:
        process_file(
            p, out_dir, fps=fps, method=method, pct=pct,
            win_sec=win_sec, ema_alpha=ema_alpha, min_dur_sec=min_dur_sec,
            min_valid_ratio=min_valid_ratio, topn=topn
        )

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=str, default="../angles", help="입력(각도) 폴더")
    ap.add_argument("--out", type=str, default="../stable", help="출력 폴더")
    ap.add_argument("--fps", type=float, default=8.0, help="프레임레이트")
    ap.add_argument("--method", choices=["speed","var"], default="speed",
                    help="안정도 스코어 방식: speed(각속도) / var(롤링 분산)")
    ap.add_argument("--pct", type=float, default=40.0, help="임계 백분위(낮을수록 더 엄격)")
    ap.add_argument("--win_sec", type=float, default=1.5, help="윈도우(초) - speed: EMA, var: 분산창")
    ap.add_argument("--ema_alpha", type=float, default=0.3, help="speed용 EMA 알파")
    ap.add_argument("--min_dur_sec", type=float, default=1.5, help="최소 유지 시간(초)")
    ap.add_argument("--min_valid_ratio", type=float, default=0.7, help="프레임 유효 각도 비율 임계")
    ap.add_argument("--topn", type=int, default=3, help="저장할 상위 세그먼트 개수")
    args = ap.parse_args()

    process_dir(
        args.src, args.out, fps=args.fps, method=args.method,
        pct=args.pct, win_sec=args.win_sec, ema_alpha=args.ema_alpha,
        min_dur_sec=args.min_dur_sec, min_valid_ratio=args.min_valid_ratio,
        topn=args.topn
    )

if __name__ == "__main__":
    main()
