# Bayo
주의 : mediapipe 라이브러리를 사용하실 때는 파이썬 3.11 이하의 버전을 사용해주세요. 
그 이상의 버전 사용시 mediapipe가 제대로 설치되지 않거나 작동하지 않을 수 있습니다.


<<data_process>>
trimncrop.py : bayo_data/json 폴더의 json을 읽어와 bayo_data/mp4에 있는 영상의 길이를 트리밍하고 영상의 외곽 공간을 크롭하는 코드(영상 전처리 하는 코드)입니다. 결과물은 tnc 폴더에 저장됩니다.
skele_make3d.py : 전처리된 영상으로부터 스켈레톤을 추출해 parquet파일로 저장하는 코드에 대한 파일입니다. 결과물은 skeleton 폴더에 저장됩니다.

<<feature_extract>>
align_pose3d.py : 영상들이 다양한 각도에서 촬영돼었으므로 skeleton 파일들을 방향정렬하는 코드입니다. 이를 통해 촬영각도가 달라도 관절각을 일정하게 유지할 수 있습니다. 결과물은 norm 폴더에 저장됩니다.
pose_templates.py : 방향 정렬된 skeleton 파일들의 관절 각도를 추출하고 요가 자세가 유지되는 구간의 프레임들만 따와서 그것을 바탕으로 자세이름, 각 관절각의 중앙값, MAD(중앙값 절대 편차) 등이 들어있는 json파일(pose_templates_v2.json)을 ai 폴더에 저장합니다.   

<<pose_evaluation>>
compare_file_template.py : 요가 자세들에 대한 관절각을 정리해놓은 json파일인 pose_templates_v2.json의 정보를 읽어서 입력된 데이터(방향정렬까지 끝난 parquet 형식의 데이터여야 합니다.)와 유사도를 평가하여 같은 폴더의 compare_socres_(자세이름).csv로 프레임별로 d값을 저장합니다. d값이란 각 자세의 관절각의 평균과 표준편차로 z점수를 낸 후, 모든 관절각에 대한 z점수의 제곱합의 제곱근을 계산한 것입니다. d값이 4이하이면 해당 자세에 해당한다고 볼 수 있습니다.


자세 템플릿 생성을 위한 실행 순서는 trimncrop.py -> skele_make3d.py -> align_pose3d.py -> pose_templates.py -> compare_file_template.py입니다.

만약 이미 만들어진 템플릿 파일(pose_templates_v2.json)을 사용하실 경우 실시간으로 입력되는 데이터랑 비교만 하신다면 입력되는 데이터를 align_pose3d.py로 방향 정렬한 뒤 바로 pose_evaluation.py를 실행하시면 됩니다.
