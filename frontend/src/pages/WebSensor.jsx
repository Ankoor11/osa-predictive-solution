import { useState, useMemo } from 'react'

// Hooks
import usePPGSensor from '../hooks/usePPGSensor'
import useHRVProcessor from '../hooks/useHRVProcessor'
import useCSVExport from '../hooks/useCSVExport'
import { useEffect } from 'react'

// UI Components
import HRVSessionSetup from '../components/hrv/HRVSessionSetup'
import HRVLiveDashboard from '../components/hrv/HRVLiveDashboard'
import HRVExportPanel from '../components/hrv/HRVExportPanel'

export default function WebSensor() {
  const [sessionState, setSessionState] = useState('idle') // 'idle' | 'recording' | 'completed'

  // Generate a unique session ID once per mount/reset
  const sessionId = useMemo(() => `session_${Date.now()}`, [sessionState === 'idle'])

  const { 
    hrvWindows, rawRRIntervals, tsRows,
    addHRVWindow, addRawRR, addTSRow,
    downloadHRVCSV, downloadRRCSV, downloadTSCSV
  } = useCSVExport(sessionId)

  const { 
    processSample, resetProcessor, 
    currentHR, currentRR 
  } = useHRVProcessor({
    onWindowComplete: addHRVWindow,
    onRawRR: addRawRR
  })

  const { 
    isRecording, error, 
    liveSignal, signalQuality, fingerDetected,
    startCamera, stopCamera, 
    videoRef, canvasRef, currentAccel
  } = usePPGSensor()

  // 1-Second tick to gather Time-Series model data (HR, RR, Accel)
  // ONLY emit rows when we have a valid finger signal and real HR data.
  // Never fabricate fallback values — they poison the dataset.
  useEffect(() => {
    if (sessionState !== 'recording') return
    const interval = setInterval(() => {
      // Only record valid physiological data — never fake 60 BPM fallback
      if (fingerDetected && currentHR > 0) {
        addTSRow({
          timestamp: new Date().toISOString(),
          heart_rate: currentHR,
          rr_interval: currentRR || 0,
          accel_x: currentAccel?.x || 0,
          accel_y: currentAccel?.y || 0,
          accel_z: currentAccel?.z || 0
        })
      }
    }, 1000)
    return () => clearInterval(interval)
  }, [sessionState, currentHR, currentRR, currentAccel, addTSRow, fingerDetected])

  const handleStart = async (mode) => {
    resetProcessor()
    setSessionState('recording')
    // We pass the processSample function into startCamera to be called on every frame
    await startCamera(mode, processSample)
  }

  const handleStop = () => {
    stopCamera()
    setSessionState('completed')
  }

  const handleReset = () => {
    setSessionState('idle')
  }

  return (
    <div className="animate-fade-in">
      <div className="page-header" style={{ marginBottom: 32 }}>
        <h1 className="page-title">Live Sensor Collection</h1>
        <p className="page-subtitle">Browser-based optical heart rate and HRV monitoring</p>
      </div>

      {error && (
        <div style={{ padding: 16, background: 'rgba(239, 68, 68, 0.1)', color: 'var(--risk-high)', borderRadius: 8, marginBottom: 24 }}>
          <strong>Camera Error:</strong> {error}
        </div>
      )}

      {sessionState === 'idle' && (
        <HRVSessionSetup onStart={handleStart} />
      )}

      {sessionState === 'recording' && (
        <HRVLiveDashboard
          videoRef={videoRef}
          canvasRef={canvasRef}
          liveSignal={liveSignal}
          signalQuality={signalQuality}
          fingerDetected={fingerDetected}
          currentHR={currentHR}
          currentRR={currentRR}
          hrvWindows={hrvWindows}
          onStop={handleStop}
        />
      )}

      {sessionState === 'completed' && (
        <HRVExportPanel
          hrvWindows={hrvWindows}
          rawRRIntervals={rawRRIntervals}
          tsRows={tsRows}
          onDownloadHRV={downloadHRVCSV}
          onDownloadRR={downloadRRCSV}
          onDownloadTS={downloadTSCSV}
          onReset={handleReset}
        />
      )}
    </div>
  )
}
