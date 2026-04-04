import { useState, useEffect, useRef, useCallback } from 'react'
import {
    Camera, Activity, Download, Play, Square,
    AlertCircle, Smartphone
} from 'lucide-react'
import Papa from 'papaparse'
import Alert from '../components/common/Alert'
import { LineChart, Line, YAxis, ResponsiveContainer } from 'recharts'

export default function WebSensor() {
    const [isRecording, setIsRecording] = useState(false)
    const [hasPermission, setHasPermission] = useState(null)
    const [alerts, setAlerts] = useState([])
    const [dataPoints, setDataPoints] = useState([])
    const [hr, setHr] = useState(0)
    const [rr, setRr] = useState(0)

    // Real-time signal for chart
    const [signalData, setSignalData] = useState([])

    const videoRef = useRef(null)
    const canvasRef = useRef(null)
    const animFrameRef = useRef(null)
    const streamRef = useRef(null)

    // PPG calculation state
    const signalHistory = useRef([])
    const lastPeakTime = useRef(0)
    const accelRef = useRef({ x: 0, y: 0, z: 0 })
    const lastWriteTime = useRef(0)

    // Accel handler
    const handleMotion = useCallback((e) => {
        accelRef.current = {
            x: e.accelerationIncludingGravity?.x || 0,
            y: e.accelerationIncludingGravity?.y || 0,
            z: e.accelerationIncludingGravity?.z || 0
        }
    }, [])

    const startSensors = async () => {
        setAlerts([])
        try {
            // 1. Request Camera (try to get torch/flashlight if supported)
            const stream = await navigator.mediaDevices.getUserMedia({
                video: { facingMode: 'environment', width: { ideal: 320 }, height: { ideal: 240 } }
            })

            streamRef.current = stream
            if (videoRef.current) {
                videoRef.current.srcObject = stream
                videoRef.current.play()
            }

            // Aggressively attempt to turn on the device flash (torch)
            // Some mobile browsers restrict this unless explicitly applied without pre-checking capabilities
            const track = stream.getVideoTracks()[0]
            try {
                await track.applyConstraints({ advanced: [{ torch: true }] })
                setAlerts(prev => [...prev, { type: 'info', message: 'Flash activated for better PPG signal tracking.' }])
            } catch (err) {
                console.warn('Torch constraint ignored or not supported by this device/browser.', err)
            }

            // 2. Request Device Motion (iOS requires explicit permission)
            if (typeof DeviceMotionEvent !== 'undefined' && typeof DeviceMotionEvent.requestPermission === 'function') {
                const permission = await DeviceMotionEvent.requestPermission()
                if (permission === 'granted') {
                    window.addEventListener('devicemotion', handleMotion)
                } else {
                    setAlerts(prev => [...prev, { type: 'warning', message: 'Motion sensor permission denied.' }])
                }
            } else {
                window.addEventListener('devicemotion', handleMotion)
            }

            setHasPermission(true)
            setIsRecording(true)
            setDataPoints([])

            // Start processing loop
            processFrame()
        } catch (err) {
            console.error(err)
            setHasPermission(false)
            setAlerts(prev => [...prev, { type: 'danger', message: `Sensor access failed: ${err.message}` }])
        }
    }

    const stopSensors = useCallback(() => {
        setIsRecording(false)
        if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current)
        if (streamRef.current) {
            streamRef.current.getTracks().forEach(t => {
                // Turn off torch if it was on
                if (t.getConstraints().advanced?.[0]?.torch) {
                    t.applyConstraints({ advanced: [{ torch: false }] }).catch(() => { })
                }
                t.stop()
            })
            streamRef.current = null
        }
        window.removeEventListener('devicemotion', handleMotion)
        if (videoRef.current) videoRef.current.srcObject = null
    }, [handleMotion])

    useEffect(() => {
        return () => {
            stopSensors()
        }
    }, [stopSensors])

    const processFrame = () => {
        if (!videoRef.current || !canvasRef.current || videoRef.current.paused) {
            if (isRecording) animFrameRef.current = requestAnimationFrame(processFrame)
            return
        }

        const video = videoRef.current
        const canvas = canvasRef.current
        const ctx = canvas.getContext('2d', { willReadFrequently: true })

        // Draw small window to canvas
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
        const frame = ctx.getImageData(0, 0, canvas.width, canvas.height)

        // Calculate average RED channel value
        let rSum = 0
        const length = frame.data.length
        for (let i = 0; i < length; i += 4) {
            rSum += frame.data[i]
        }
        const rAvg = rSum / (length / 4)

        const now = performance.now()
        signalHistory.current.push({ time: now, val: rAvg })

        // Keep history around 150 frames (~5 seconds at 30fps)
        if (signalHistory.current.length > 150) {
            signalHistory.current.shift()
        }

        // Detect peaks using a simple SMA approach if we have enough points
        const N = signalHistory.current.length
        if (N > 10) {
            // Very basic peak detection: Compare current-1 against current and current-2
            const p1 = signalHistory.current[N - 3]?.val || 0
            const p2 = signalHistory.current[N - 2]?.val || 0
            const p3 = signalHistory.current[N - 1]?.val || 0

            // Is p2 a peak?
            if (p2 > p1 && p2 > p3) {
                // Validate it's a significant peak (threshold over local mean)
                const localMean = signalHistory.current.slice(-10).reduce((acc, s) => acc + s.val, 0) / 10
                if (p2 > localMean * 1.01) {
                    const peakTime = signalHistory.current[N - 2].time
                    if (lastPeakTime.current > 0) {
                        const rrInt = peakTime - lastPeakTime.current
                        // Valid resting RR typically between 400ms (150bpm) and 1500ms (40bpm)
                        if (rrInt > 400 && rrInt < 1500) {
                            setRr(rrInt)
                            setHr(Math.round(60000 / rrInt))
                        }
                    }
                    lastPeakTime.current = peakTime
                }
            }
        }

        // Update signal chart state (throttle UI updates to save CPU)
        if (N % 5 === 0) {
            setSignalData(signalHistory.current.slice(-50).map((s, i) => ({ idx: i, val: s.val })))
        }

        // Capture standard data frame once per second
        if (now - lastWriteTime.current > 1000) {
            // Need hr and rr to be calculated. If not, use last known or default
            const currentHr = hr || 60
            const currentRr = rr || 1000

            setDataPoints(prev => [...prev, {
                timestamp: new Date().toISOString(),
                heart_rate: currentHr,
                rr_interval: currentRr,
                accel_x: accelRef.current.x,
                accel_y: accelRef.current.y,
                accel_z: accelRef.current.z
            }])
            lastWriteTime.current = now
        }

        if (isRecording) {
            animFrameRef.current = requestAnimationFrame(processFrame)
        }
    }

    const downloadCSV = () => {
        if (dataPoints.length === 0) return
        const csv = Papa.unparse(dataPoints)
        const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
        const url = URL.createObjectURL(blob)
        const link = document.createElement('a')
        link.href = url
        link.download = `arogyaai_sensor_data_${new Date().getTime()}.csv`
        document.body.appendChild(link)
        link.click()
        document.body.removeChild(link)
    }

    return (
        <div className="animate-fade-in">
            <div className="page-header">
                <h1 className="page-title">Live Sensor Collection</h1>
                <p className="page-subtitle">Place your fingertip completely over the rear camera lens (and flash) to record PPG and Actigraphy.</p>
            </div>

            {alerts.map((a, i) => (
                <Alert key={i} type={a.type} style={{ marginBottom: 16 }}>{a.message}</Alert>
            ))}

            <div style={{ display: 'grid', gridTemplateColumns: 'minmax(300px, 1fr) 1fr', gap: 24, alignItems: 'start' }}>

                {/* Control Panel */}
                <div className="card">
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 20 }}>
                        <Camera size={18} color="var(--brand-500)" />
                        <div style={{ fontWeight: 700, fontSize: '1.05rem' }}>Camera & Motion</div>
                    </div>

                    <div style={{
                        position: 'relative',
                        width: '100%',
                        aspectRatio: '4/3',
                        background: '#000',
                        borderRadius: 'var(--radius-md)',
                        overflow: 'hidden',
                        marginBottom: 20,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center'
                    }}>
                        <video
                            ref={videoRef}
                            autoPlay
                            playsInline
                            muted
                            style={{ width: '100%', height: '100%', objectFit: 'cover', opacity: 0.5 }}
                        />
                        <canvas ref={canvasRef} width={50} height={50} style={{ display: 'none' }} />

                        {!isRecording && (
                            <div style={{ position: 'absolute', color: 'white', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
                                <Smartphone size={32} opacity={0.6} />
                                <span style={{ fontSize: '0.8rem', opacity: 0.8 }}>Ready to start</span>
                            </div>
                        )}
                    </div>

                    <div style={{ display: 'flex', gap: 12 }}>
                        {!isRecording ? (
                            <button className="btn btn-primary" style={{ flex: 1 }} onClick={startSensors}>
                                <Play size={16} /> Start Recording
                            </button>
                        ) : (
                            <button className="btn btn-danger" style={{ flex: 1 }} onClick={stopSensors}>
                                <Square size={16} /> Stop Recording
                            </button>
                        )}

                        <button
                            className="btn btn-secondary"
                            onClick={downloadCSV}
                            disabled={dataPoints.length === 0}
                        >
                            <Download size={16} /> Export CSV
                        </button>
                    </div>
                </div>

                {/* Live Metrics */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>

                    <div className="grid-cards grid-cards-2">
                        <div className="card" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: 32 }}>
                            <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', textTransform: 'uppercase', fontWeight: 600, letterSpacing: '0.05em' }}>
                                Estimated Heart Rate
                            </div>
                            <div style={{ fontSize: '3rem', fontWeight: 800, color: 'var(--brand-500)', lineHeight: 1.2 }}>
                                {isRecording ? hr : '--'}
                            </div>
                            <div style={{ fontSize: '0.8rem', color: 'var(--text-tertiary)' }}>BPM</div>
                        </div>

                        <div className="card" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: 32 }}>
                            <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', textTransform: 'uppercase', fontWeight: 600, letterSpacing: '0.05em' }}>
                                RR Interval
                            </div>
                            <div style={{ fontSize: '2.5rem', fontWeight: 800, color: 'var(--risk-low)', lineHeight: 1.2 }}>
                                {isRecording ? Math.round(rr) : '--'}
                            </div>
                            <div style={{ fontSize: '0.8rem', color: 'var(--text-tertiary)' }}>ms</div>
                        </div>
                    </div>

                    <div className="card">
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                                <Activity size={18} color="var(--risk-moderate)" />
                                <div style={{ fontWeight: 700 }}>PPG Signal (Red Channel)</div>
                            </div>
                            <div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)' }}>
                                Recorded Points: {dataPoints.length}
                            </div>
                        </div>

                        <div style={{ width: '100%', height: 180 }}>
                            <ResponsiveContainer>
                                <LineChart data={signalData} margin={{ top: 5, right: 5, bottom: 5, left: -20 }}>
                                    <YAxis domain={['auto', 'auto']} axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: 'var(--text-tertiary)' }} />
                                    <Line type="monotone" dataKey="val" stroke="var(--risk-high)" strokeWidth={2} dot={false} isAnimationActive={false} />
                                </LineChart>
                            </ResponsiveContainer>
                        </div>

                        <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: 16, lineHeight: 1.5 }}>
                            <strong>Tip:</strong> Ensure the room is well-lit or your flash is active. The signal shape will wave with each heartbeat. Maintain a steady grip on the device.
                        </div>
                    </div>

                </div>
            </div>
        </div>
    )
}
