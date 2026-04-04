import { useState, useRef, useCallback, useEffect } from 'react'

/**
 * Finger-presence detection thresholds.
 * Mobile mode (finger on rear camera + flash): red channel is saturated (~180–250).
 * Desktop mode (face via webcam): we skip strict finger checks and rely on
 * downstream SQI / peak-quality gating.
 */
const FINGER_THRESHOLDS = {
  mobile: {
    minIntensity: 100,   // below this → no finger (ambient light is typically <80)
    maxIntensity: 252,   // above this → too much pressure / saturated
    minVariance: 0.3,    // pulsatile signal must have measurable AC component
    calibrationFrames: 45, // ~1.5 s at 30 fps before we start judging
  },
  desktop: {
    minIntensity: 5,     // very permissive — face always has some red
    maxIntensity: 255,
    minVariance: 0.05,
    calibrationFrames: 60,
  },
}

export default function usePPGSensor() {
  const [isRecording, setIsRecording] = useState(false)
  const [error, setError] = useState(null)
  const [liveSignal, setLiveSignal] = useState([])
  const [signalQuality, setSignalQuality] = useState('CALIBRATING')
  const [fingerDetected, setFingerDetected] = useState(false)

  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const streamRef = useRef(null)
  const animFrameRef = useRef(null)

  // Callback to emit raw values to the parent processor
  const onFrameCallback = useRef(null)

  // Capture mode ('mobile' | 'desktop')
  const modeRef = useRef('mobile')

  // Ring buffer for recent rMean values (used for variance calculation)
  const recentValuesRef = useRef([])
  const frameCountRef = useRef(0)

  // Actigraphy state
  const accelRef = useRef({ x: 0, y: 0, z: 0 })
  const handleMotion = useCallback((e) => {
    accelRef.current = {
      x: e.accelerationIncludingGravity?.x || 0,
      y: e.accelerationIncludingGravity?.y || 0,
      z: e.accelerationIncludingGravity?.z || 0
    }
  }, [])

  // Auto-attach stream when videoRef becomes available
  useEffect(() => {
    if (isRecording && videoRef.current && streamRef.current) {
      if (videoRef.current.srcObject !== streamRef.current) {
        videoRef.current.srcObject = streamRef.current
        videoRef.current.setAttribute('playsinline', 'true')
        videoRef.current.play().catch(e => console.error("Play failed on auto-attach:", e))
      }
    }
  })

  const startCamera = useCallback(async (mode, onFrame) => {
    setError(null)
    onFrameCallback.current = onFrame
    modeRef.current = mode || 'mobile'
    setSignalQuality('CALIBRATING')
    setFingerDetected(false)
    recentValuesRef.current = []
    frameCountRef.current = 0

    try {
      const isMobile = mode === 'mobile'
      const constraints = {
        video: {
          facingMode: isMobile ? 'environment' : 'user',
          width: { ideal: 320 },
          height: { ideal: 240 }
        }
      }

      const stream = await navigator.mediaDevices.getUserMedia(constraints)
      streamRef.current = stream

      if (videoRef.current) {
        videoRef.current.srcObject = stream
        videoRef.current.setAttribute('playsinline', 'true')
        videoRef.current.play().catch(e => console.error("Play failed:", e))
      }

      // Try turning on Torch if mobile mode
      if (isMobile) {
        const track = stream.getVideoTracks()[0]
        try {
          await track.applyConstraints({ advanced: [{ torch: true }] })
        } catch (err) {
          console.warn('Torch not supported or ignored by device', err)
        }
      }

      // Device motion tracking
      if (typeof DeviceMotionEvent !== 'undefined' && typeof DeviceMotionEvent.requestPermission === 'function') {
        const permission = await DeviceMotionEvent.requestPermission()
        if (permission === 'granted') {
          window.addEventListener('devicemotion', handleMotion)
        }
      } else {
        window.addEventListener('devicemotion', handleMotion)
      }

      setIsRecording(true)
      processFrame()

    } catch (err) {
      console.error('Camera access failed', err)
      setError(err.message)
      setIsRecording(false)
    }
  }, [])

  const stopCamera = useCallback(() => {
    setIsRecording(false)
    setFingerDetected(false)
    if (animFrameRef.current) {
      cancelAnimationFrame(animFrameRef.current)
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => {
        if (t.getConstraints().advanced?.[0]?.torch) {
          t.applyConstraints({ advanced: [{ torch: false }] }).catch(() => {})
        }
        t.stop()
      })
      streamRef.current = null
    }
    window.removeEventListener('devicemotion', handleMotion)
    if (videoRef.current) {
      videoRef.current.srcObject = null
    }
  }, [handleMotion])

  // ─── Finger Presence Validation ────────────────────────────────────────────
  const validateFingerPresence = (rMean, recentValues) => {
    const thresholds = FINGER_THRESHOLDS[modeRef.current] || FINGER_THRESHOLDS.mobile

    // Still calibrating — not enough frames yet
    if (recentValues.length < thresholds.calibrationFrames) {
      return { status: 'CALIBRATING', detected: false }
    }

    // Check 1: Mean intensity too low → no finger / nothing covering camera
    if (rMean < thresholds.minIntensity) {
      return { status: 'NO_FINGER', detected: false }
    }

    // Check 2: Saturated → pressing too hard
    if (rMean > thresholds.maxIntensity) {
      return { status: 'SATURATED', detected: false }
    }

    // Check 3: Pulsatile variance over last N frames
    const window = recentValues.slice(-60)  // ~2 seconds
    const mean = window.reduce((a, b) => a + b, 0) / window.length
    const variance = window.reduce((a, v) => a + (v - mean) ** 2, 0) / window.length

    if (variance < thresholds.minVariance) {
      return { status: 'NO_FINGER', detected: false }
    }

    // Check 4: Signal quality grading based on amplitude
    const min = Math.min(...window)
    const max = Math.max(...window)
    const amplitude = max - min

    if (amplitude < 0.5) {
      return { status: 'POOR', detected: false }
    } else if (amplitude < 2.0) {
      return { status: 'FAIR', detected: true }
    } else {
      return { status: 'GOOD', detected: true }
    }
  }

  // ─── Frame Processing Loop ────────────────────────────────────────────────
  const processFrame = () => {
    if (!videoRef.current || !canvasRef.current || videoRef.current.paused) {
      if (isRecording || streamRef.current) {
        animFrameRef.current = requestAnimationFrame(processFrame)
      }
      return
    }

    const video = videoRef.current
    const canvas = canvasRef.current
    const ctx = canvas.getContext('2d', { willReadFrequently: true })

    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
    const frame = ctx.getImageData(0, 0, canvas.width, canvas.height)

    // Extract mean red channel intensity from centre region (avoid edges)
    const w = canvas.width
    const h = canvas.height
    const marginX = Math.floor(w * 0.2)
    const marginY = Math.floor(h * 0.2)

    let rSum = 0
    let pixelCount = 0

    for (let y = marginY; y < h - marginY; y++) {
      for (let x = marginX; x < w - marginX; x++) {
        const idx = (y * w + x) * 4
        rSum += frame.data[idx]  // Red channel
        pixelCount++
      }
    }

    const rMean = pixelCount > 0 ? rSum / pixelCount : 0
    const time = performance.now()

    frameCountRef.current++

    // Update ring buffer (keep last 150 frames = ~5 s at 30 fps)
    recentValuesRef.current.push(rMean)
    if (recentValuesRef.current.length > 150) {
      recentValuesRef.current.shift()
    }

    // ─── Finger validation gate ────────────────────────────────────────
    const { status, detected } = validateFingerPresence(rMean, recentValuesRef.current)
    setFingerDetected(detected)
    setSignalQuality(status)

    // ═══════════════════════════════════════════════════════════════════
    //  CRITICAL GATE: Only forward frame data to the HRV processor
    //  if a valid finger/tissue signal is detected.
    //  Without this, noise gets interpreted as heartbeats.
    // ═══════════════════════════════════════════════════════════════════
    if (detected && onFrameCallback.current) {
      onFrameCallback.current({ time, value: rMean })
    }

    // Update live signal for charting (always, so the user can see what's happening)
    setLiveSignal(prev => {
      const next = [...prev, { time, value: rMean }]
      if (next.length > 150) next.shift()
      return next
    })

    if (streamRef.current) {
      animFrameRef.current = requestAnimationFrame(processFrame)
    }
  }

  return {
    isRecording,
    error,
    liveSignal,
    signalQuality,
    fingerDetected,
    startCamera,
    stopCamera,
    videoRef,
    canvasRef,
    currentAccel: accelRef.current
  }
}
