import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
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
export const getExplanations = (params) => api.get('/explanations', { params })

// WebSocket connection for real-time streaming
export function createStreamConnection(onMessage, onError) {
  const wsUrl = `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/ws/stream`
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
