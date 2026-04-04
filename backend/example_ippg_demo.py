#!/usr/bin/env python3
"""
IPPG Demo — Simulated Heart Rate Monitoring Pipeline
=====================================================
Demonstrates the full IPPG signal processing pipeline using
synthetically generated PPG signals at various BPM rates.

Run from the ``backend/`` directory::

    python example_ippg_demo.py

No external services or camera required — everything is simulated.
"""

from __future__ import annotations

import json
import sys
import time

import numpy as np

# Allow running from the backend/ directory
sys.path.insert(0, ".")

from app.services.ippg_processor import (
    DEFAULT_FPS,
    IPPGProcessor,
    IPPGSignalBuffer,
)


# ── Helpers ──────────────────────────────────────────────────────────────────

def generate_ppg_signal(
    bpm: float,
    duration_sec: float = 10.0,
    fs: float = DEFAULT_FPS,
    dc_offset: float = 120.0,
    amplitude: float = 6.0,
    noise_std: float = 0.2,
) -> tuple:
    """Generate a synthetic PPG-like signal.

    Returns (timestamps, raw_signal).
    """
    n = int(fs * duration_sec)
    t = np.linspace(0, duration_sec, n, endpoint=False)
    freq = bpm / 60.0
    # Primary cardiac waveform
    heartbeat = amplitude * np.sin(2 * np.pi * freq * t)
    # Add a small harmonic for realism
    harmonic = (amplitude * 0.3) * np.sin(2 * np.pi * 2 * freq * t + 0.5)
    # Sensor noise
    noise = np.random.default_rng(42).normal(0, noise_std, n)
    # Slow baseline wandering (simulates light/motion drift)
    drift = 2.0 * np.sin(2 * np.pi * 0.1 * t)

    signal = dc_offset + heartbeat + harmonic + noise + drift
    return t, signal


def print_result(label: str, result: dict) -> None:
    """Pretty-print a pipeline result."""
    print(f"\n{'═' * 70}")
    print(f"  {label}")
    print(f"{'═' * 70}")
    print(f"  Status        : {result['status']}")
    print(f"  BPM           : {result['bpm']}")
    print(f"  FFT BPM       : {result['fft_bpm']}")
    print(f"  Confidence    : {result['confidence']:.3f}")
    print(f"  Signal Quality: {result['signal_quality']:.3f}")
    print(f"  Artifact Ratio: {result['artifact_ratio']:.3f}")
    print(f"  HRV RMSSD     : {result['hrv']['rmssd']:.2f} ms")
    print(f"  HRV SDNN      : {result['hrv']['sdnn']:.2f} ms")
    print(f"  HRV pNN50     : {result['hrv']['pnn50']:.2f} %")
    print(f"  Peaks detected: {len(result['time_series']['peaks'])}")
    print(f"  BPM series pts: {len(result['time_series']['bpm_series'])}")
    print(f"  RR intervals  : {len(result['time_series']['rr_intervals_ms'])}")
    print(f"{'─' * 70}")


# ── Scenario 1: Clean 72 BPM (typical resting HR) ───────────────────────────

def demo_clean_resting():
    t, signal = generate_ppg_signal(bpm=72.0, duration_sec=12.0)
    result = IPPGProcessor.process_buffer(t, signal)
    print_result("Scenario 1: Clean Resting Heart Rate (72 BPM)", result)
    return result


# ── Scenario 2: Elevated HR (100 BPM, light exercise) ───────────────────────

def demo_elevated_hr():
    t, signal = generate_ppg_signal(bpm=100.0, duration_sec=10.0)
    result = IPPGProcessor.process_buffer(t, signal)
    print_result("Scenario 2: Elevated Heart Rate (100 BPM)", result)
    return result


# ── Scenario 3: No finger (camera uncovered) ────────────────────────────────

def demo_no_finger():
    n = int(DEFAULT_FPS * 10)
    t = np.linspace(0, 10, n, endpoint=False)
    signal = np.random.default_rng(7).normal(3.0, 0.01, n)  # Near-dark
    result = IPPGProcessor.process_buffer(t, signal)
    print_result("Scenario 3: No Finger (Camera Uncovered)", result)
    return result


# ── Scenario 4: Noisy / invalid signal ──────────────────────────────────────

def demo_noisy():
    n = int(DEFAULT_FPS * 10)
    t = np.linspace(0, 10, n, endpoint=False)
    signal = 100.0 + np.random.default_rng(99).normal(0, 20.0, n)
    result = IPPGProcessor.process_buffer(t, signal)
    print_result("Scenario 4: Random Noise (No Periodic Structure)", result)
    return result


# ── Scenario 5: Motion artefacts ────────────────────────────────────────────

def demo_motion_artifacts():
    t, signal = generate_ppg_signal(bpm=68.0, duration_sec=10.0)
    rng = np.random.default_rng(123)
    spike_pos = rng.choice(len(signal), size=8, replace=False)
    signal[spike_pos] += rng.choice([-1, 1], size=8) * 60.0
    result = IPPGProcessor.process_buffer(t, signal)
    print_result("Scenario 5: Signal with Motion Artefacts", result)
    return result


# ── Scenario 6: Real-time streaming simulation ─────────────────────────────

def demo_streaming():
    print(f"\n{'═' * 70}")
    print("  Scenario 6: Real-Time Streaming Simulation")
    print(f"{'═' * 70}")

    buf = IPPGSignalBuffer(max_duration_sec=10.0)
    t, signal = generate_ppg_signal(bpm=78.0, duration_sec=15.0)

    ready_at = None
    for i in range(len(t)):
        buf.push(t[i], signal[i])

        if buf.duration_sec >= 8.0 and ready_at is None:
            ready_at = i
            print(f"\n  ✓ Buffer ready after {i} frames ({buf.duration_sec:.1f} sec)")

            timestamps, raw_signal = buf.snapshot()
            result = IPPGProcessor.process_buffer(timestamps, raw_signal)
            print(f"  Status: {result['status']}  |  BPM: {result['bpm']}  |  "
                  f"Confidence: {result['confidence']:.3f}")

    # Final processing
    timestamps, raw_signal = buf.snapshot()
    result = IPPGProcessor.process_buffer(timestamps, raw_signal)
    print(f"\n  Final buffer ({buf.length} samples, {buf.duration_sec:.1f}s):")
    print(f"  Status: {result['status']}  |  BPM: {result['bpm']}  |  "
          f"SQI: {result['signal_quality']:.3f}")
    print(f"{'─' * 70}")
    return result


# ── Scenario 7: JSON output example ─────────────────────────────────────────

def demo_json_output():
    t, signal = generate_ppg_signal(bpm=66.0, duration_sec=10.0)
    result = IPPGProcessor.process_buffer(t, signal)

    # Trim time_series for cleaner JSON display
    output = {k: v for k, v in result.items() if k != "time_series"}
    output["time_series"] = {
        "timestamps_count": len(result["time_series"]["timestamps"]),
        "raw_signal_count": len(result["time_series"]["raw_signal"]),
        "filtered_signal_count": len(result["time_series"]["filtered_signal"]),
        "peaks": result["time_series"]["peaks"],
        "bpm_series": result["time_series"]["bpm_series"][:5],  # First 5
        "rr_intervals_ms": result["time_series"]["rr_intervals_ms"][:5],  # First 5
    }

    print(f"\n{'═' * 70}")
    print("  Scenario 7: Example JSON Output (66 BPM)")
    print(f"{'═' * 70}")
    print(json.dumps(output, indent=2))
    print(f"{'─' * 70}")
    return result


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    print("\n" + "▓" * 70)
    print("  ArogyaAI — IPPG Heart Rate Monitoring Pipeline Demo")
    print("▓" * 70)

    demo_clean_resting()
    demo_elevated_hr()
    demo_no_finger()
    demo_noisy()
    demo_motion_artifacts()
    demo_streaming()
    demo_json_output()

    print(f"\n{'▓' * 70}")
    print("  All scenarios completed successfully ✓")
    print("▓" * 70 + "\n")


if __name__ == "__main__":
    main()
