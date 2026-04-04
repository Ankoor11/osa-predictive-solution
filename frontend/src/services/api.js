import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ? `${import.meta.env.VITE_API_BASE_URL}/api/v1` : '/api/v1',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Request interceptor
api.interceptors.request.use(
  (config) => config,
  (error) => Promise.reject(error)
)

// Response interceptor
api.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const message = error.response?.data?.detail || error.message || 'Something went wrong'
    return Promise.reject(new Error(message))
  }
)

export const predictStatic = (data) => api.post('/predict-static', data)
export const predictTimeSeries = (data) => api.post('/predict-timeseries', data)
export const getExplanations = (params) => api.get('/explain', { params })

// WebSocket connection for real-time streaming
export function createStreamConnection(onMessage, onError, endpoint = '/ws/stream', sessionId = 'default') {
  const baseWsUrl = import.meta.env.VITE_WS_URL || `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`

  // If baseWsUrl already includes the path (from old .env), use it, otherwise append endpoint 
  let wsUrl = baseWsUrl.includes('/ws/stream') && endpoint === '/ws/stream'
    ? `${baseWsUrl}?session_id=${sessionId}`
    : `${baseWsUrl.replace(/\/ws\/stream$/, '')}${endpoint}?session_id=${sessionId}`

  const ws = new WebSocket(wsUrl)

  ws.onopen = () => console.log('[WS] Connected')
  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      onMessage(data)
    } catch {
      onMessage(event.data)
    }
  }
  ws.onerror = (err) => {
    console.error('[WS] Error:', err)
    onError?.(err)
  }
  ws.onclose = () => console.log('[WS] Disconnected')

  return ws
}

export default api
