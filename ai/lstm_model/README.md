 project/
  data/
    parquet/                # 원본 3D skeleton
    features_raw/           # 정규화된 xyz, mask
    features/               # 관절각/각속/대칭 시퀀스
    splits/                 # LOSO/각도 홀드아웃 인덱스
  artifacts/
    train_set.npz
    val_set.npz
    checkpoints/
      model_best.pth
  src/
    preprocess.py
    featurize.py
    augment.py
    dataset.py
    model_lstm.py
    train_lstm.py
    baseline_dtw.py
    infer_realtime.py
  configs/
    default.yaml
  README.md