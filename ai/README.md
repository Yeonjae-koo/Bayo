# Bayo
주의 : mediapipe 라이브러리를 사용하실 때는 파이썬 3.11 이하의 버전을 사용해주세요. 
그 이상의 버전 사용시 mediapipe가 제대로 설치되지 않거나 작동하지 않을 수 있습니다.


bayo_data : 영상과 시연자의 정보에 대한 json파일과 시연영상 mp4 파일이 들어있습니다.
bayo_data/json : 시연자의 정보와 영상에 대한 정보가 들어있습니다.
bayo_data/mp4 : 영상이 들어있습니다.


data_process : bayo_data/mp4에 있는 영상의 길이를 트리밍하고 영상의 외곽 공간을 크롭하는 코드(영상 전처리 하는 코드), 스켈레톤을 추출해 parquet파일로 저장하는 코드에 대한 파일이 들어있습니다. 
그 외에 parquet파일을 csv로 변환하는 코드, 스켈레톤이 제대로 추출됐는지 확인하기 위한 시각화 생성 코드에 대한 파일도 들어 있습니다.
실행 순서는 : trimncrop.py -> skele_make3d.py입니다. (나머지 파일은 굳이 실행안하셔도 프로그램 작동에 지장없습니다.)

코드 실행결과 생성되는 tnc 폴더에는 영상 전처리된 영상(.mp4), skeleton 폴더에는 3d 스켈레톤 파일(.parquet)이 저장됩니다.

실행순서 trimncrop - skele_make3d - preprocess - compute_angles - extract_stable - build_templates
(25.10.28 오후 5:40 기준 preprocess까지 진행함)