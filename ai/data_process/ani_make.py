import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from pathlib import Path
import sys

# --- [1] 사용자 설정: CSV 파일이 있는 폴더 ---
SRC_DIR = Path("D:/Bayo/ai/skeleton")
# ------------------------------------------

# MediaPipe Pose(33개 랜드마크)의 연결선 정의
POSE_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 7), (0, 4), (4, 5), (5, 6), (6, 8),
    (9, 10), (11, 12), (11, 13), (13, 15), (15, 17), (15, 19), (15, 21),
    (12, 14), (14, 16), (16, 18), (16, 20), (16, 22), (11, 23), (12, 24),
    (23, 24), (23, 25), (24, 26), (25, 27), (27, 29), (27, 31),
    (26, 28), (28, 30), (28, 32), (29, 31), (30, 32)
]
NUM_LANDMARKS = 33
VIS_THRESH = 0.5  # V(isibility) 값이 이보다 커야 그림

def load_data(csv_path):
    """CSV 파일을 읽고 X, Y, V 데이터를 Numpy 배열로 반환합니다."""
    try:
        data = pd.read_csv(csv_path)
    except FileNotFoundError:
        print(f"[ERROR] 파일을 찾을 수 없습니다: {csv_path}", file=sys.stderr)
        return None, None, None
    except Exception as e:
        print(f"[ERROR] CSV 읽기 실패: {e}", file=sys.stderr)
        return None, None, None

    # 필요한 컬럼 이름 생성 (x_0, y_0, v_0, ...)
    x_cols = [f'x_{i}' for i in range(NUM_LANDMARKS)]
    y_cols = [f'y_{i}' for i in range(NUM_LANDMARKS)]
    v_cols = [f'v_{i}' for i in range(NUM_LANDMARKS)]

    try:
        # 데이터프레임에서 필요한 열을 추출하여 Numpy 배열로 변환
        # .values: (num_frames, 33) 형태의 배열이 됨
        x_data = data[x_cols].values
        y_data = data[y_cols].values
        
        # v_ (visibility) 컬럼이 있는지 확인
        if all(col in data.columns for col in v_cols):
            v_data = data[v_cols].values
        else:
            print("[INFO] Visibility(v_) 컬럼을 찾을 수 없습니다. 모든 점을 표시합니다.")
            v_data = np.ones_like(x_data) # 모두 1 (보임)로 처리
            
        return x_data, y_data, v_data
        
    except KeyError as e:
        print(f"[ERROR] CSV에 필요한 컬럼이 없습니다: {e}", file=sys.stderr)
        print("CSV 헤더가 'x_0', 'y_0', 'v_0'... 형식인지 확인하세요.", file=sys.stderr)
        return None, None, None

def main():
    if not SRC_DIR.is_dir():
        print(f"[ERROR] 폴더를 찾을 수 없습니다: {SRC_DIR}", file=sys.stderr)
        sys.exit(1)

    # [중요] 요청대로 .csv 파일만 정확히 골라냅니다.
    csv_files = sorted(SRC_DIR.glob("*.csv"))
    
    if not csv_files:
        print(f"[ERROR] {SRC_DIR} 폴더에 .csv 파일이 없습니다.", file=sys.stderr)
        sys.exit(1)

    # --- 첫 번째 CSV 파일을 선택하여 애니메이션 실행 ---
    # 다른 파일을 보려면 [0] 대신 다른 인덱스를 사용하세요.
    target_csv = csv_files[0]
    print(f"[INFO] 애니메이션 대상 파일: {target_csv.name}")

    x_data, y_data, v_data = load_data(target_csv)
    if x_data is None:
        sys.exit(1)
        
    num_frames = len(x_data)
    print(f"[INFO] 총 {num_frames} 프레임 데이터를 로드했습니다.")

    # --- Matplotlib 애니메이션 설정 ---
    fig, ax = plt.subplots(figsize=(8, 8))
    
    # 관절(scatter)과 뼈대(line) 객체를 미리 생성
    # 관절: 파란색 점 ('b.')
    scatter = ax.scatter([], [], s=40, c='blue', zorder=2)
    # 뼈대: 붉은색 선 ('r-')
    lines = [ax.plot([], [], 'r-', linewidth=2, zorder=1)[0] for _ in POSE_CONNECTIONS]

    def init_animation():
        """애니메이션 시작 시 배경 초기화"""
        # 이미지/비디오 좌표계(Y축 하단이 1.0)에 맞춤
        ax.set_xlim(0.0, 1.0)
        ax.set_ylim(1.0, 0.0) # Y축을 뒤집습니다 (0이 위쪽)
        ax.set_aspect('equal')
        ax.set_title(f"Animating: {target_csv.name}")
        
        # 모든 객체 초기화
        scatter.set_offsets(np.empty((0, 2)))
        for line in lines:
            line.set_data([], [])
        return lines + [scatter]

    def update_animation(frame_index):
        """매 프레임마다 호출되는 함수"""
        
        # 현재 프레임의 x, y, v 데이터 (각각 33개 원소)
        frame_x = x_data[frame_index]
        frame_y = y_data[frame_index]
        frame_v = v_data[frame_index]

        # 1. 관절(Scatter) 업데이트
        # visibility가 VIS_THRESH보다 큰 점들의 (x, y) 좌표만 추출
        visible_mask = frame_v > VIS_THRESH
        visible_coords = np.stack([frame_x[visible_mask], frame_y[visible_mask]], axis=1)
        scatter.set_offsets(visible_coords)
        
        # 2. 뼈대(Lines) 업데이트
        for i, (start_idx, end_idx) in enumerate(POSE_CONNECTIONS):
            # 뼈대의 양쪽 끝점이 모두 보여야 함
            if frame_v[start_idx] > VIS_THRESH and frame_v[end_idx] > VIS_THRESH:
                x1, y1 = frame_x[start_idx], frame_y[start_idx]
                x2, y2 = frame_x[end_idx], frame_y[end_idx]
                lines[i].set_data([x1, x2], [y1, y2])
            else:
                lines[i].set_data([], []) # 안 보이면 숨김
        
        # 제목에 현재 프레임 번호 표시
        ax.set_title(f"Animating: {target_csv.name} (Frame: {frame_index+1}/{num_frames})")
        
        return lines + [scatter]

    # 애니메이션 생성
    ani = animation.FuncAnimation(
        fig=fig,
        func=update_animation,
        frames=num_frames,      # 총 프레임 수
        init_func=init_animation,
        interval=33,            # 프레임 간 간격 (ms) (약 30fps)
        blit=True               # 빠른 화면 갱신
    )

    # 애니메이션 창 표시
    try:
        plt.show()
    except Exception as e:
        print(f"[ERROR] 애니메이션 표시에 실패했습니다: {e}", file=sys.stderr)
        print("GUI 환경이 아닐 경우 (예: SSH 터미널) 이 오류가 발생할 수 있습니다.")

if __name__ == "__main__":
    main()