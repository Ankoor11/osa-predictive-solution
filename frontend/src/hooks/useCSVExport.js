import { useState, useCallback } from 'react'
import Papa from 'papaparse'

export default function useCSVExport(sessionId) {
  const [hrvWindows, setHrvWindows] = useState([])
  const [rawRRIntervals, setRawRRIntervals] = useState([])
  const [tsRows, setTsRows] = useState([])

  const addHRVWindow = useCallback((metricsObject) => {
    setHrvWindows(prev => [...prev, metricsObject])
  }, [])

  const addRawRR = useCallback((rrTime) => {
    setRawRRIntervals(prev => [...prev, rrTime])
  }, [])

  const addTSRow = useCallback((row) => {
    setTsRows(prev => [...prev, row])
  }, [])

  const downloadHRVCSV = useCallback(() => {
    if (hrvWindows.length === 0) return
    const csv = Papa.unparse(hrvWindows)
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `hrv_metrics_${sessionId}.csv`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
  }, [hrvWindows, sessionId])

  const downloadRRCSV = useCallback(() => {
    if (rawRRIntervals.length === 0) return
    const csv = Papa.unparse(rawRRIntervals.map(rr => ({ 
      timestamp_ms: rr.timestamp, 
      rr_interval_ms: rr.interval,
      session_id: sessionId
    })))
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `rr_intervals_${sessionId}.csv`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
  }, [rawRRIntervals, sessionId])

  const downloadTSCSV = useCallback(() => {
    if (tsRows.length === 0) return
    const csv = Papa.unparse(tsRows)
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `osa_raw_ts_${sessionId}.csv`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
  }, [tsRows, sessionId])

  return {
    hrvWindows,
    rawRRIntervals,
    tsRows,
    addHRVWindow,
    addRawRR,
    addTSRow,
    downloadHRVCSV,
    downloadRRCSV,
    downloadTSCSV
  }
}
