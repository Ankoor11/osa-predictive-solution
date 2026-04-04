This directory holds trained model artefacts.

Required files
--------------
ts_model.pkl    - Trained time-series classifier (XGBoost / sklearn pipeline).
                  Train using ArogyaAI_OSA_DL_Pipeline.ipynb and save with:
                      import joblib
                      joblib.dump(ts_model, "backend/models/ts_model.pkl")

The static model lives in ../model_artifacts/ (already trained):
  xgboost_model.pkl
  label_encoders.pkl
  model_metadata.json
