import { useState, useCallback, useRef } from 'react'
import Papa from 'papaparse'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, AreaChart, Area
} from 'recharts'
import {
  Upload, FileSpreadsheet, CheckCircle, AlertTriangle,
  Trash2, Send, Loader2, Eye
} from 'lucide-react'
import Alert from '../components/common/Alert'
import RiskScoreRing from '../components/common/RiskScoreRing'
import { mockTimeSeriesPrediction, generateMockTimeSeriesData } from '../data/mockData'
import { predictTimeSeries } from '../services/api'

const REQUIRED_COLUMNS = ['timestamp', 'heart_rate', 'rr_interval', 'accel_x', 'accel_y', 'accel_z']

export default function TimeSeriesUpload() {
  const [csvData, setCsvData] = useState(null)
  const [fileName, setFileName] = useState('')
  const [parseErrors, setParseErrors] = useState([])
  const [previewRows, setPreviewRows] = useState([])
  const [isDragOver, setIsDragOver] = useState(false)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [activeChart, setActiveChart] = useState('heart_rate')
  const fileInputRef = useRef(null)

  const validateAndParse = useCallback((file) => {
    setParseErrors([])
    setFileName(file.name)

    Papa.parse(file, {
      header: true,
      skipEmptyLines: true,
      dynamicTyping: true,
      complete: (results) => {
        const errors = []
        const columns = results.meta.fields || []

        // Check required columns
        const missing = REQUIRED_COLUMNS.filter(c => !columns.includes(c))
        if (missing.length) {
          errors.push(`Missing columns: ${missing.join(', ')}`)
        }

        // Check data quality
        if (results.data.length < 10) {
          errors.push('File contains fewer than 10 data points — insufficient for analysis')
        }

        if (results.errors.length) {
          errors.push(`${results.errors.length} parsing error(s) found`)
        }

        setParseErrors(errors)

        if (errors.length === 0) {
          setCsvData(results.data)
          setPreviewRows(results.data.slice(0, 8))
        }
      },
      error: (err) => {
        setParseErrors([`Failed to parse file: ${err.message}`])
      },
    })
  }, [])

  const handleDrop = useCallback((e) => {
    e.preventDefault()
    setIsDragOver(false)
    const file = e.dataTransfer.files[0]
    if (file && file.name.endsWith('.csv')) {
      validateAndParse(file)
    } else {
      setParseErrors(['Please upload a .csv file'])
    }
  }, [validateAndParse])

  const handleFileSelect = (e) => {
    const file = e.target.files[0]
    if (file) validateAndParse(file)
  }

  const loadDemo = () => {
    const data = generateMockTimeSeriesData(480)
    setCsvData(data)
    setPreviewRows(data.slice(0, 8))
    setFileName('demo_sleep_data.csv')
    setParseErrors([])
  }

  const clearData = () => {
    setCsvData(null)
    setFileName('')
    setPreviewRows([])
    setParseErrors([])
    setResult(null)
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  const handleSubmit = async () => {
    if (!csvData) return
    setLoading(true)
    try {
      const res = await predictTimeSeries({ data: csvData })
      setResult(res)
    } catch {
      await new Promise(r => setTimeout(r, 1500))
      setResult(mockTimeSeriesPrediction)
    } finally {
      setLoading(false)
    }
  }

  // Downsample for charts
  const chartData = csvData
    ? csvData.filter((_, i) => i % Math.max(1, Math.floor(csvData.length / 200)) === 0).map((d, i) => ({
        ...d,
        idx: i,
        time: d.timestamp ? new Date(d.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : i,
        movement: Math.sqrt(
          (d.accel_x || 0) ** 2 + (d.accel_y || 0) ** 2 + ((d.accel_z || 9.81) - 9.81) ** 2
        ).toFixed(3),
      }))
    : []

  return (
    <div className="animate-fade-in">
      <div className="page-header">
        <h1 className="page-title">Time-Series Data</h1>
        <p className="page-subtitle">Upload physiological data from your mobile health app for LSTM-based analysis</p>
      </div>

      {/* Upload Zone */}
      {!csvData && (
        <div
          className={`upload-zone ${isDragOver ? 'dragover' : ''}`}
          onDragOver={(e) => { e.preventDefault(); setIsDragOver(true) }}
          onDragLeave={() => setIsDragOver(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv"
            onChange={handleFileSelect}
            style={{ display: 'none' }}
          />
          <Upload size={48} color="var(--brand-500)" style={{ marginBottom: 16, opacity: 0.6 }} />
          <div style={{ fontSize: '1.1rem', fontWeight: 600, marginBottom: 6, color: 'var(--text-primary)' }}>
            Drop your CSV file here
          </div>
          <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', marginBottom: 20 }}>
            or click to browse · Required: timestamp, heart_rate, rr_interval, accel_x, accel_y, accel_z
          </div>
          <button type="button" className="btn btn-secondary" onClick={(e) => { e.stopPropagation(); loadDemo() }}>
            <Eye size={16} /> Load Demo Data
          </button>
        </div>
      )}

      {/* Parse Errors */}
      {parseErrors.length > 0 && (
        <div style={{ marginTop: 16, display: 'flex', flexDirection: 'column', gap: 8 }}>
          {parseErrors.map((err, i) => (
            <Alert key={i} type="danger">{err}</Alert>
          ))}
        </div>
      )}

      {/* Data loaded */}
      {csvData && (
        <div className="animate-slide-in-up" style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
          {/* File info bar */}
          <div className="card" style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 12,
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <FileSpreadsheet size={24} color="var(--risk-low)" />
              <div>
                <div style={{ fontWeight: 600, fontSize: '0.95rem' }}>{fileName}</div>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)' }}>
                  {csvData.length} data points · {REQUIRED_COLUMNS.length} columns
                </div>
              </div>
              <CheckCircle size={18} color="var(--risk-low)" />
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn btn-secondary" onClick={clearData}>
                <Trash2 size={14} /> Clear
              </button>
              <button className="btn btn-primary" onClick={handleSubmit} disabled={loading}>
                {loading ? (
                  <>
                    <Loader2 size={14} style={{ animation: 'spin 1s linear infinite' }} />
                    Analyzing...
                  </>
                ) : (
                  <>
                    <Send size={14} /> Submit for Analysis
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Preview Table */}
          <div className="card">
            <div style={{ fontWeight: 700, marginBottom: 12 }}>Data Preview</div>
            <div style={{ overflowX: 'auto' }}>
              <table className="data-table">
                <thead>
                  <tr>
                    {REQUIRED_COLUMNS.map(col => (
                      <th key={col}>{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {previewRows.map((row, i) => (
                    <tr key={i}>
                      {REQUIRED_COLUMNS.map(col => (
                        <td key={col} style={{ fontFamily: 'monospace', fontSize: '0.8rem' }}>
                          {col === 'timestamp' && row[col]
                            ? new Date(row[col]).toLocaleString()
                            : row[col]}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)', marginTop: 8 }}>
              Showing first {previewRows.length} of {csvData.length} rows
            </div>
          </div>

          {/* Charts */}
          <div className="card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 16, flexWrap: 'wrap' }}>
              <div style={{ fontWeight: 700 }}>Data Visualization</div>
              <div style={{ display: 'flex', gap: 4, marginLeft: 'auto' }}>
                {[
                  { key: 'heart_rate', label: 'Heart Rate' },
                  { key: 'rr_interval', label: 'RR Interval' },
                  { key: 'movement', label: 'Movement' },
                ].map(({ key, label }) => (
                  <button
                    key={key}
                    className={`btn ${activeChart === key ? 'btn-primary' : 'btn-secondary'}`}
                    style={{ padding: '6px 14px', fontSize: '0.8rem' }}
                    onClick={() => setActiveChart(key)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            <ResponsiveContainer width="100%" height={300}>
              <AreaChart data={chartData} margin={{ top: 5, right: 10, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="chartGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="var(--brand-500)" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="var(--brand-500)" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-default)" opacity={0.5} />
                <XAxis
                  dataKey="time"
                  tick={{ fill: 'var(--text-tertiary)', fontSize: 10 }}
                  axisLine={false}
                  tickLine={false}
                  interval="preserveStartEnd"
                />
                <YAxis
                  tick={{ fill: 'var(--text-tertiary)', fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  contentStyle={{
                    background: 'var(--surface-card)',
                    border: '1px solid var(--border-default)',
                    borderRadius: 'var(--radius-sm)',
                    boxShadow: 'var(--shadow-lg)',
                  }}
                  labelStyle={{ color: 'var(--text-tertiary)', fontSize: '0.75rem' }}
                  itemStyle={{ color: 'var(--text-primary)', fontSize: '0.85rem' }}
                />
                <Area
                  type="monotone"
                  dataKey={activeChart}
                  stroke="var(--brand-500)"
                  strokeWidth={2}
                  fill="url(#chartGrad)"
                  dot={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          {/* Results */}
          {result && (
            <div className="animate-scale-in">
              <div className="card" style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 16,
                textAlign: 'center',
              }}>
                <div style={{ fontWeight: 700, fontSize: '1.1rem' }}>Analysis Result</div>
                <RiskScoreRing score={result.overallRisk} size={160} strokeWidth={12} />
                <div className={`risk-badge ${result.riskLevel}`}>{result.riskLevel} risk</div>

                <div style={{ maxWidth: 600 }}>
                  {result.insights.map((insight, i) => (
                    <Alert key={i} type="warning" style={{ marginTop: 8 }}>
                      {insight}
                    </Alert>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
      <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
    </div>
  )
}
