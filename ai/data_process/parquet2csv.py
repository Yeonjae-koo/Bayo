import pandas as pd
import os
from pathlib import Path
import sys

def convert_parquet_to_csv(parquet_file_path: str, csv_file_path: str = None, **kwargs):
    """
    [단일 파일 변환 함수 (Worker)]
    Parquet 파일을 읽어서 CSV 파일로 저장합니다. (원본 함수)

    :param parquet_file_path: 입력 Parquet 파일 경로.
    :param csv_file_path: 출력 CSV 파일 경로. None이면 Parquet 파일명에서 확장자만 변경하여 사용합니다.
    :param kwargs: pandas.DataFrame.to_csv()에 전달할 추가 인자 (예: sep=',', encoding='utf-8', index=False).
    """
    try:
        # 1. Parquet 파일 읽기
        df = pd.read_parquet(parquet_file_path)

        # 2. 출력 CSV 파일 경로 설정
        if csv_file_path is None:
            p = Path(parquet_file_path)
            csv_file_path = p.with_suffix('.csv').as_posix()
            
        # 3. CSV 파일로 저장
        # 기본 인자를 kwargs로 덮어씌웁니다.
        default_kwargs = {'index': False, 'encoding': 'utf-8'}
        final_kwargs = {**default_kwargs, **kwargs}
        
        df.to_csv(csv_file_path, **final_kwargs)

        # (루프 내에서 호출되므로 print 구문 단순화)
        print(f"  ✅ [변환 완료] {Path(parquet_file_path).name} -> {Path(csv_file_path).name}")

    except FileNotFoundError:
        print(f"  ❌ [오류] 파일을 찾을 수 없습니다: {parquet_file_path}")
    except Exception as e:
        print(f"  ❌ [오류] {Path(parquet_file_path).name} 변환 중 오류: {e}")

# --- [추가된 함수] ---
def convert_all_parquets_in_folder(folder_path: str, recursive: bool = False, **kwargs):
    """
    [폴더 일괄 변환 함수 (Orchestrator)]
    지정된 폴더 내의 모든 .parquet 파일을 .csv 파일로 변환합니다.

    :param folder_path: Parquet 파일이 있는 폴더 경로.
    :param recursive: 하위 폴더까지 모두 검색할지 여부 (기본값: False).
    :param kwargs: pandas.DataFrame.to_csv()에 전달할 추가 인자 (예: index=False).
    """
    print(f"--- 📂 폴더 탐색 시작 ---")
    print(f"대상 폴더: {folder_path}")
    p = Path(folder_path)

    if not p.is_dir():
        print(f"❌ 오류: '{folder_path}'는 유효한 폴더가 아닙니다.")
        sys.exit(1)

    # 1. Parquet 파일 검색
    if recursive:
        print("... (하위 폴더 포함하여 *.parquet 검색 중)")
        parquet_files = list(p.rglob("*.parquet"))
    else:
        print("... (현재 폴더에서 *.parquet 검색 중)")
        parquet_files = list(p.glob("*.parquet")) # .glob()은 현재 폴더만 검색

    if not parquet_files:
        print("ℹ️ 변환할 .parquet 파일을 찾지 못했습니다.")
        print("--- 작업 종료 ---")
        return

    print(f"총 {len(parquet_files)}개의 .parquet 파일을 찾았습니다. 변환을 시작합니다.")

    # 2. 각 파일을 순회하며 변환 함수 호출
    for parquet_file in parquet_files:
        # 기존 단일 파일 변환 함수(convert_parquet_to_csv)를 재사용합니다.
        # csv_file_path를 None으로 두면 자동으로 .csv로 이름이 바뀝니다.
        convert_parquet_to_csv(
            parquet_file_path=str(parquet_file),
            csv_file_path=None,
            **kwargs  # index=False, encoding='utf-8' 등이 여기서 전달됨
        )
    
    print("--- 🎉 모든 작업 완료 ---")


# --- 사용 예시 (폴더를 지정하도록 수정됨) ---
if __name__ == '__main__':
    
    # ⭐⭐⭐ 변환할 Parquet 파일이 있는 '폴더' 경로를 지정 ⭐⭐⭐
    # (사용자 예시 경로에서 파일명을 제외한 폴더 경로)
    TARGET_FOLDER = 'D:/Bayo/ai/skeleton3d' 

    # 2. 폴더 내 모든 Parquet 파일 변환 실행
    # (기본값: 하위 폴더 미포함, index=False, encoding='utf-8')
    convert_all_parquets_in_folder(TARGET_FOLDER)
    
    # 3. (옵션) 하위 폴더까지 모두 검색하고 싶다면 recursive=True 사용
    # convert_all_parquets_in_folder(
    #     TARGET_FOLDER, 
    #     recursive=True
    # )
    
    # 4. (옵션) CSV 저장 시 인덱스도 포함하고 싶다면 index=True 사용
    # convert_all_parquets_in_folder(
    #     TARGET_FOLDER, 
    #     index=True
    # )