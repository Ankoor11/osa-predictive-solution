"""
Actigraphy Integration Module for OSA Predictive Solution
Uses OpenCV for real-time motion detection and activity level estimation.
No model training required – uses classical computer vision techniques.
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class ActigraphyMetrics:
    """Container for actigraphy-derived metrics."""
    timestamp: datetime
    motion_intensity: float        # 0-1 normalised
    activity_count: int            # Moving pixels detected
    movement_direction: str        # left | right | up | down | static
    acceleration: float            # Rate-of-change in motion intensity
    energy_expenditure_proxy: float
    sleep_disruption_score: float  # 0-1


class MotionDetector:
    """
    Real-time motion detection using background subtraction + optical flow.
    Optimised for wearable / overhead camera feeds.
    """

    def __init__(self, history_length: int = 30, threshold: int = 25) -> None:
        self.history_length = history_length
        self.threshold = threshold
        self.frame_buffer: deque = deque(maxlen=history_length)
        self.motion_history: deque = deque(maxlen=history_length)

        # KNN background subtractor
        self.bg_subtractor = cv2.createBackgroundSubtractorKNN(
            detectShadows=True,
            dist2Threshold=400
        )

        self.prev_frame: Optional[np.ndarray] = None
        self.motion_magnitude_history: deque = deque(maxlen=history_length)

    # ------------------------------------------------------------------
    def detect_motion(
        self, frame: np.ndarray
    ) -> Tuple[np.ndarray, float, Dict]:
        """
        Detect motion in *frame* using background subtraction + optical flow.

        Returns
        -------
        fg_mask         : binary foreground mask
        motion_intensity: 0-1 normalised proportion of moving pixels
        details         : dictionary with extra metrics
        """
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
        blurred = cv2.GaussianBlur(gray, (5, 5), 1.5)

        fg_mask = self.bg_subtractor.apply(blurred)

        # Morphological cleanup
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel, iterations=2)
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, kernel, iterations=2)

        motion_pixels = cv2.countNonZero(fg_mask)
        total_pixels = fg_mask.shape[0] * fg_mask.shape[1]
        motion_intensity = min(motion_pixels / total_pixels * 10, 1.0)

        flow_details = self._analyze_optical_flow(blurred) if self.prev_frame is not None else {}

        self.prev_frame = blurred
        self.motion_history.append(motion_intensity)
        self.motion_magnitude_history.append(motion_pixels)

        details = {
            "motion_pixels": motion_pixels,
            "total_pixels": total_pixels,
            "motion_intensity": motion_intensity,
            **flow_details,
        }
        return fg_mask, motion_intensity, details

    # ------------------------------------------------------------------
    def _analyze_optical_flow(self, current_frame: np.ndarray) -> Dict:
        if self.prev_frame is None:
            return {}

        flow = cv2.calcOpticalFlowFarneback(
            self.prev_frame, current_frame,
            None,
            pyr_scale=0.5, levels=3, winsize=15,
            iterations=3, poly_n=5, poly_sigma=1.2,
            flags=0,
        )
        mag, ang = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        mean_magnitude = float(np.mean(mag))
        dominant_angle = float(np.median(ang[mag > np.percentile(mag, 50)]))

        return {
            "mean_flow_magnitude": mean_magnitude,
            "dominant_angle": dominant_angle,
            "motion_direction": self._angle_to_direction(dominant_angle),
        }

    # ------------------------------------------------------------------
    @staticmethod
    def _angle_to_direction(angle: float) -> str:
        deg = np.degrees(angle) % 360
        if deg < 45 or deg >= 315:
            return "right"
        elif 45 <= deg < 135:
            return "down"
        elif 135 <= deg < 225:
            return "left"
        return "up"


class ActigraphyAnalyzer:
    """
    High-level actigraphy analyzer combining multiple motion detection
    methods to generate clinically-relevant features for OSA prediction.
    """

    def __init__(self, sampling_rate: int = 30, window_size: int = 60) -> None:
        self.sampling_rate = sampling_rate
        self.window_size = window_size
        self.samples_per_window = sampling_rate * window_size

        self.motion_detector = MotionDetector()
        self.metrics_history: deque = deque(maxlen=self.samples_per_window)
        self.acceleration_history: deque = deque(maxlen=self.samples_per_window)

    # ------------------------------------------------------------------
    def process_frame(
        self,
        frame: np.ndarray,
        timestamp: Optional[datetime] = None,
    ) -> ActigraphyMetrics:
        if timestamp is None:
            timestamp = datetime.now()

        _fg_mask, motion_intensity, flow_details = self.motion_detector.detect_motion(frame)

        # Acceleration = change in motion intensity
        prev_intensity = self.metrics_history[-1].motion_intensity if self.metrics_history else 0.0
        acceleration = abs(motion_intensity - prev_intensity)
        self.acceleration_history.append(acceleration)

        energy_proxy = motion_intensity * 0.7 + min(acceleration * 5, 1.0) * 0.3
        sleep_disruption = self._calculate_sleep_disruption(motion_intensity, acceleration, flow_details)

        metrics = ActigraphyMetrics(
            timestamp=timestamp,
            motion_intensity=motion_intensity,
            activity_count=flow_details.get("motion_pixels", 0),
            movement_direction=flow_details.get("motion_direction", "static"),
            acceleration=acceleration,
            energy_expenditure_proxy=energy_proxy,
            sleep_disruption_score=sleep_disruption,
        )
        self.metrics_history.append(metrics)
        return metrics

    # ------------------------------------------------------------------
    @staticmethod
    def _calculate_sleep_disruption(
        motion_intensity: float,
        acceleration: float,
        _flow_details: Dict,
    ) -> float:
        accel_comp = min(acceleration * 2, 1.0)
        return min(accel_comp * 0.6 + motion_intensity * 0.4, 1.0)

    # ------------------------------------------------------------------
    def get_window_statistics(self) -> Dict:
        if not self.metrics_history:
            return self._empty_statistics()

        intensities = [m.motion_intensity for m in self.metrics_history]
        accelerations = list(self.acceleration_history)
        disruptions = [m.sleep_disruption_score for m in self.metrics_history]
        activity_counts = [m.activity_count for m in self.metrics_history]

        return {
            "mean_motion_intensity": float(np.mean(intensities)),
            "std_motion_intensity":  float(np.std(intensities)),
            "max_motion_intensity":  float(np.max(intensities)),
            "min_motion_intensity":  float(np.min(intensities)),
            "mean_acceleration":     float(np.mean(accelerations)) if accelerations else 0.0,
            "max_acceleration":      float(np.max(accelerations)) if accelerations else 0.0,
            "acceleration_peaks":    self._count_peaks(accelerations),
            "mean_disruption_score": float(np.mean(disruptions)),
            "max_disruption_score":  float(np.max(disruptions)),
            "disruption_above_threshold": sum(1 for d in disruptions if d > 0.6),
            "mean_activity_count":   float(np.mean(activity_counts)),
            "activity_variability":  float(np.std(activity_counts)),
            "samples_collected":     len(self.metrics_history),
            "timestamp":             datetime.now().isoformat(),
        }

    # ------------------------------------------------------------------
    @staticmethod
    def _empty_statistics() -> Dict:
        return {
            "mean_motion_intensity": 0.0, "std_motion_intensity": 0.0,
            "max_motion_intensity": 0.0,  "min_motion_intensity": 0.0,
            "mean_acceleration": 0.0,     "max_acceleration": 0.0,
            "acceleration_peaks": 0,
            "mean_disruption_score": 0.0, "max_disruption_score": 0.0,
            "disruption_above_threshold": 0,
            "mean_activity_count": 0.0,   "activity_variability": 0.0,
            "samples_collected": 0,       "timestamp": datetime.now().isoformat(),
        }

    # ------------------------------------------------------------------
    @staticmethod
    def _count_peaks(data: List[float], threshold: float = 0.7) -> int:
        if len(data) < 3:
            return 0
        return sum(
            1 for i in range(1, len(data) - 1)
            if data[i] > data[i - 1] and data[i] > data[i + 1] and data[i] > threshold
        )

    # ------------------------------------------------------------------
    def reset(self) -> None:
        """Clear all history buffers."""
        self.motion_detector = MotionDetector()
        self.metrics_history.clear()
        self.acceleration_history.clear()
