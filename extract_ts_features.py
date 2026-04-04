import argparse
import logging
import os
import sys
from typing import Optional

import pandas as pd

# Add backend directory to sys.path so we can import from app
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(SCRIPT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.utils.feature_extraction import extract_window_features
from app.core.config import settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

def extract_features_to_csv(input_csv: str, output_csv: str, window_size: Optional[int] = None, step: Optional[int] = None):
    if not os.path.exists(input_csv):
        logging.error(f"Input file not found: {input_csv}")
        return

    df = pd.read_csv(input_csv)
    
    required_cols = {'heart_rate', 'rr_interval', 'accel_x', 'accel_y', 'accel_z'}
    if not required_cols.issubset(df.columns):
        logging.error(f"Input CSV must contain columns: {required_cols}")
        return
        
    # Read timestamp if available to label the window
    has_time = 'timestamp' in df.columns

    if window_size is None:
        window_size = settings.window_size
    if step is None:
        step = settings.window_step
        
    logging.info(f"Loaded {len(df)} rows from {input_csv}")
    logging.info(f"Using sliding window: size={window_size}, step={step}")

    windows = []
    start = 0
    n = len(df)

    if n < window_size:
        # Dataset smaller than one window — treat the entire dataset as one window
        logging.warning(
            f"Data length ({n}) is smaller than window_size ({window_size}). "
            "Using the entire dataset as a single window."
        )
        windows.append(df)
    else:
        while start + window_size <= n:
            windows.append(df.iloc[start : start + window_size])
            start += step

        # Append a final partial window only if it has at least window_size//4 frames
        remaining = n - start
        if 0 < remaining >= max(1, window_size // 4):
            windows.append(df.iloc[start:n])

    extracted_data = []

    for i, win in enumerate(windows):
        try:
            feats = extract_window_features(
                heart_rates=win['heart_rate'].tolist(),
                rr_intervals=win['rr_interval'].tolist(),
                accel_x=win['accel_x'].tolist(),
                accel_y=win['accel_y'].tolist(),
                accel_z=win['accel_z'].tolist(),
                spike_threshold=settings.hr_spike_threshold,
            )
            
            # Add window timing/index metadata
            if has_time:
                # Use the starting timestamp of the window
                feats['window_start_time'] = win['timestamp'].iloc[0]
                feats['window_end_time'] = win['timestamp'].iloc[-1]
            feats['window_index'] = i
            
            extracted_data.append(feats)
        except Exception as e:
            logging.warning(f"Failed to extract features for window {i}: {e}")

    if not extracted_data:
        logging.error("No features could be extracted.")
        return

    out_df = pd.DataFrame(extracted_data)
    
    # Reorder columns to put window info first
    cols = out_df.columns.tolist()
    front_cols = [c for c in ['window_index', 'window_start_time', 'window_end_time'] if c in cols]
    other_cols = [c for c in cols if c not in front_cols]
    out_df = out_df[front_cols + other_cols]

    out_df.to_csv(output_csv, index=False)
    logging.info(f"Successfully extracted {len(out_df)} windowed features to {output_csv}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extract HRV and Actigraphy features from raw time-series data.")
    parser.add_argument("--input", type=str, default="backend/tests/sample_sleep_data.csv", help="Path to input raw CSV data")
    parser.add_argument("--output", type=str, default="extracted_ts_features.csv", help="Path to output extracted CSV data")
    parser.add_argument("--window", type=int, help="Override default window size (frames)")
    parser.add_argument("--step", type=int, help="Override default window step (frames)")
    
    args = parser.parse_args()
    
    extract_features_to_csv(args.input, args.output, args.window, args.step)
