import { useState, useRef, useCallback } from 'react'

// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
//  Constants
// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

const MIN_BPM = 40          // Below this is physiologically impossible
const MAX_BPM = 120         // For resting/seated OSA screening
const MIN_RR_MS = 60000 / MAX_BPM  // 500 ms
const MAX_RR_MS = 60000 / MIN_BPM  // 1500 ms

// Moving-average window sizes (in samples, at ~30 fps)
const DETREND_WINDOW = 30   // ~1 second — removes baseline drift
const SMOOTH_WINDOW = 5     // ~167ms — removes high-frequency noise

// Peak detection
const ADAPTIVE_THRESHOLD_FRACTION = 0.3  // peak must exceed 30% of recent amplitude

// Ectopic beat rejection
const RR_DEVIATION_LIMIT = 0.25   // reject if RR deviates >25% from rolling median

// Rolling BPM smoothing
const BPM_MEDIAN_WINDOW = 5

// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
//  Lightweight DFT for frequency-domain HRV metrics
// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

function computeDFT(magnitudes, sampleRateHz) {
  const N = magnitudes.length
  if (N === 0) return { lf: 0, hf: 0 }

  let lfPower = 0
  let hfPower = 0

  for (let k = 1; k < N / 2; k++) {
    let re = 0
    let im = 0
    const freq = (k * sampleRateHz) / N

    if (freq > 0.5) break

    for (let n = 0; n < N; n++) {
      const angle = (2 * Math.PI * k * n) / N
      re += magnitudes[n] * Math.cos(angle)
      im -= magnitudes[n] * Math.sin(angle)
    }

    const power = (re * re + im * im) / (N * N)

    if (freq >= 0.04 && freq < 0.15) {
      lfPower += power
    } else if (freq >= 0.15 && freq <= 0.4) {
      hfPower += power
    }
  }

  return { lf: lfPower, hf: hfPower }
}

// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
//  Utility: compute median of an array
// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

function median(arr) {
  if (arr.length === 0) return 0
  const sorted = [...arr].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 !== 0 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
//  Moving-average helpers
// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

function movingAverage(buffer, windowSize) {
  // Returns the moving average of the last `windowSize` values in the buffer
  const start = Math.max(0, buffer.length - windowSize)
  const slice = buffer.slice(start)
  return slice.reduce((a, b) => a + b, 0) / slice.length
}

// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
//  Main Hook
// ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

export default function useHRVProcessor({ onWindowComplete, onRawRR }) {
  const [currentHR, setCurrentHR] = useState(0)
  const [currentRR, setCurrentRR] = useState(0)

  // ── Buffers ──
  const rawValues = useRef([])            // Raw intensity values
  const rawTimes = useRef([])             // Corresponding timestamps
  const detrendedBuffer = useRef([])      // Detrended (baseline-removed) values
  const smoothedBuffer = useRef([])       // Smoothed (detrended + low-pass) values
  const peakTimes = useRef([])            // Timestamps of valid peaks
  const rrBuffer = useRef([])             // RR intervals (ms) for current HRV window
  const recentRRs = useRef([])            // Last N RR intervals for ectopic rejection
  const recentBPMs = useRef([])           // Last N BPM values for median smoothing

  // ── Peak detection state ──
  const lastPeakTime = useRef(0)

  // ── HRV windowing ──
  const WINDOW_MS = 60000
  const lastWindowEmitTime = useRef(performance.now())

  // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  //  Process a single sample (called by usePPGSensor on each valid frame)
  // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  const processSample = useCallback(({ time, value }) => {

    // ── Step 1: Buffer raw sample ──
    rawValues.current.push(value)
    rawTimes.current.push(time)

    const maxBuf = 300  // ~10 seconds at 30fps
    if (rawValues.current.length > maxBuf) {
      rawValues.current.shift()
      rawTimes.current.shift()
    }

    const N = rawValues.current.length
    if (N < DETREND_WINDOW + SMOOTH_WINDOW + 3) return  // Need enough for filtering

    // ── Step 2: Detrend — subtract 1-second moving average (removes baseline drift) ──
    const baseline = movingAverage(rawValues.current, DETREND_WINDOW)
    const detrended = value - baseline
    detrendedBuffer.current.push(detrended)
    if (detrendedBuffer.current.length > maxBuf) {
      detrendedBuffer.current.shift()
    }

    // ── Step 3: Smooth — short moving average to remove high-freq noise ──
    const smoothed = movingAverage(detrendedBuffer.current, SMOOTH_WINDOW)
    smoothedBuffer.current.push(smoothed)
    if (smoothedBuffer.current.length > maxBuf) {
      smoothedBuffer.current.shift()
    }

    const S = smoothedBuffer.current.length
    if (S < 5) return

    // ── Step 4: Adaptive threshold from recent signal amplitude ──
    const recentWindow = smoothedBuffer.current.slice(-90)  // ~3 seconds
    const recentMin = Math.min(...recentWindow)
    const recentMax = Math.max(...recentWindow)
    const recentAmplitude = recentMax - recentMin

    // Threshold: peak must be above fraction of the amplitude relative to zero-line
    const threshold = ADAPTIVE_THRESHOLD_FRACTION * recentAmplitude

    // ── Step 5: 3-point local maximum detection on smoothed signal ──
    // Check if the sample 2 positions back is a peak
    // (we need 1 sample on each side to confirm)
    const idx = S - 2  // candidate is one step behind current
    if (idx < 1) return

    const v_prev = smoothedBuffer.current[idx - 1]
    const v_curr = smoothedBuffer.current[idx]
    const v_next = smoothedBuffer.current[idx + 1]  // this is the latest sample

    const isLocalMax = v_curr > v_prev && v_curr >= v_next
    const exceedsThreshold = v_curr > threshold

    if (!isLocalMax || !exceedsThreshold) return

    // Map the peak back to the original timestamp
    // smoothedBuffer lags behind rawTimes slightly due to detrending/smoothing
    const rawIdx = rawTimes.current.length - 2
    if (rawIdx < 0) return
    const peakTime = rawTimes.current[rawIdx]

    // ── Step 6: Refractory period (min RR = 500ms → max 120 BPM) ──
    if (peakTime - lastPeakTime.current < MIN_RR_MS) return

    if (lastPeakTime.current > 0) {
      const rr = peakTime - lastPeakTime.current

      // ── Step 7: Physiological RR bounds ──
      if (rr < MIN_RR_MS || rr > MAX_RR_MS) {
        lastPeakTime.current = peakTime
        return
      }

      // ── Step 8: Ectopic beat rejection ──
      if (recentRRs.current.length >= 3) {
        const medianRR = median(recentRRs.current)
        const deviation = Math.abs(rr - medianRR) / medianRR
        if (deviation > RR_DEVIATION_LIMIT) {
          lastPeakTime.current = peakTime
          return
        }
      }

      // ── Valid beat! ──
      const bpm = Math.round(60000 / rr)

      // Belt-and-suspenders BPM clamp
      if (bpm < MIN_BPM || bpm > MAX_BPM) {
        lastPeakTime.current = peakTime
        return
      }

      // Update rolling RR window
      recentRRs.current.push(rr)
      if (recentRRs.current.length > 8) recentRRs.current.shift()

      // Update rolling BPM for median smoothing
      recentBPMs.current.push(bpm)
      if (recentBPMs.current.length > BPM_MEDIAN_WINDOW) recentBPMs.current.shift()

      // Display MEDIAN of recent BPM values (smooth output)
      const smoothedBPM = Math.round(median(recentBPMs.current))

      setCurrentRR(Math.round(rr))
      setCurrentHR(smoothedBPM)

      peakTimes.current.push(peakTime)
      rrBuffer.current.push(rr)

      if (onRawRR) onRawRR({ timestamp: Date.now(), interval: rr })
    }

    lastPeakTime.current = peakTime

    // ── Step 9: Check if HRV window is complete (60s tumbling window) ──
    if (time - lastWindowEmitTime.current >= WINDOW_MS) {
      computeHRVMetrics()
      lastWindowEmitTime.current = time
      rrBuffer.current = []
    }
  }, [onRawRR])

  // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  //  HRV Metric Computation (runs every 60 s)
  // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  const computeHRVMetrics = () => {
    const rrs = rrBuffer.current
    if (rrs.length < 5) return

    let hrSum = 0
    let rrSum = 0
    let lastRR = rrs[0]
    let sqDiffSum = 0
    let nn50Count = 0

    for (let i = 0; i < rrs.length; i++) {
      const rr = rrs[i]
      rrSum += rr

      const bpm = 60000 / rr
      if (bpm >= MIN_BPM && bpm <= MAX_BPM) {
        hrSum += bpm
      }

      if (i > 0) {
        const diff = rr - lastRR
        sqDiffSum += (diff * diff)
        if (Math.abs(diff) > 50) {
          nn50Count++
        }
      }
      lastRR = rr
    }

    const mean_HR = Math.min(MAX_BPM, Math.round(hrSum / rrs.length))
    const meanRR = rrSum / rrs.length

    let varSum = 0
    for (let r of rrs) {
      varSum += Math.pow(r - meanRR, 2)
    }

    const SDNN = Math.sqrt(varSum / rrs.length)
    const RMSSD = Math.sqrt(sqDiffSum / (rrs.length - 1 || 1))
    const pNN50 = (nn50Count / (rrs.length - 1 || 1)) * 100

    // Frequency Domain
    const resampled = new Array(240).fill(meanRR)
    let currentMs = 0
    let rrIdx = 0

    for (let i = 0; i < 240; i++) {
      const targetMs = (i / 4.0) * 1000
      while (rrIdx < rrs.length - 1 && currentMs + rrs[rrIdx] < targetMs) {
        currentMs += rrs[rrIdx]
        rrIdx++
      }
      resampled[i] = rrs[rrIdx]
      resampled[i] -= meanRR
    }

    const { lf, hf } = computeDFT(resampled, 4.0)
    const LF_HF_ratio = hf > 0 ? lf / hf : 0

    const metrics = {
      timestamp_unix_ms: Date.now(),
      mean_HR,
      SDNN: Number(SDNN.toFixed(2)),
      RMSSD: Number(RMSSD.toFixed(2)),
      pNN50: Number(pNN50.toFixed(2)),
      LF_power: Number(lf.toFixed(4)),
      HF_power: Number(hf.toFixed(4)),
      LF_HF_ratio: Number(LF_HF_ratio.toFixed(2))
    }

    if (onWindowComplete) {
      onWindowComplete(metrics)
    }
  }

  // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  //  Reset
  // ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  const resetProcessor = useCallback(() => {
    rawValues.current = []
    rawTimes.current = []
    detrendedBuffer.current = []
    smoothedBuffer.current = []
    peakTimes.current = []
    rrBuffer.current = []
    recentRRs.current = []
    recentBPMs.current = []
    lastPeakTime.current = 0
    lastWindowEmitTime.current = performance.now()
    setCurrentHR(0)
    setCurrentRR(0)
  }, [])

  return {
    processSample,
    resetProcessor,
    currentHR,
    currentRR
  }
}
