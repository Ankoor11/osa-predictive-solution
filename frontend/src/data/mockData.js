// ── Mock Data for development ─────────────────────────────────

export const mockDashboardData = {
  riskScore: 72,
  riskLevel: 'high',
  summary: 'Elevated risk detected due to high BMI (31.2), irregular HRV patterns, and frequent snoring episodes (5+ nights/week).',
  lastAnalysis: '2026-04-03T23:45:00Z',
  trendData: [
    { date: 'Mar 28', score: 45 },
    { date: 'Mar 29', score: 48 },
    { date: 'Mar 30', score: 52 },
    { date: 'Mar 31', score: 58 },
    { date: 'Apr 01', score: 63 },
    { date: 'Apr 02', score: 68 },
    { date: 'Apr 03', score: 72 },
  ],
  quickStats: [
    { label: 'Avg Heart Rate', value: '78 bpm', trend: 'up' },
    { label: 'HRV Index', value: '32 ms', trend: 'down' },
    { label: 'Sleep Duration', value: '5.8 hrs', trend: 'down' },
    { label: 'Snoring Nights', value: '5/7', trend: 'up' },
  ],
}

export const mockStaticPrediction = {
  riskScore: 72,
  riskLevel: 'high',
  explanation: 'Based on your profile, you have a high probability of Obstructive Sleep Apnea. Key contributing factors include elevated BMI, frequent snoring, and reduced sleep efficiency.',
  featureImportance: [
    { feature: 'BMI', importance: 0.28, direction: 'risk' },
    { feature: 'Snoring Frequency', importance: 0.22, direction: 'risk' },
    { feature: 'Neck Circumference', importance: 0.15, direction: 'risk' },
    { feature: 'Sleep Duration', importance: 0.12, direction: 'protective' },
    { feature: 'Age', importance: 0.09, direction: 'risk' },
    { feature: 'HRV', importance: 0.08, direction: 'risk' },
    { feature: 'Exercise Frequency', importance: 0.04, direction: 'protective' },
    { feature: 'Alcohol Intake', importance: 0.02, direction: 'risk' },
  ],
}

export const mockTimeSeriesPrediction = {
  overallRisk: 68,
  riskLevel: 'high',
  timeStepPredictions: [],
  insights: [
    'Detected 3 potential apnea events between 2:00 AM and 4:00 AM',
    'Heart rate variability dropped significantly during sleep',
    'Movement patterns suggest restless sleep in early hours',
  ],
}

// Generate mock time-series CSV data
export function generateMockTimeSeriesData(durationMinutes = 480) {
  const data = []
  const startTime = new Date('2026-04-03T22:00:00Z')

  for (let i = 0; i < durationMinutes; i++) {
    const timestamp = new Date(startTime.getTime() + i * 60000)
    const hour = timestamp.getHours()
    const isDeepSleep = hour >= 0 && hour <= 4

    // Simulate realistic patterns
    const baseHR = isDeepSleep ? 58 : 68
    const hrVariation = Math.sin(i / 30) * 5 + (Math.random() - 0.5) * 8
    const heart_rate = Math.round(baseHR + hrVariation)

    const baseRR = isDeepSleep ? 920 : 850
    const rrVariation = Math.sin(i / 20) * 40 + (Math.random() - 0.5) * 60
    const rr_interval = Math.round(baseRR + rrVariation)

    // Simulate movement (low during sleep, occasional bursts)
    const isMoving = Math.random() < (isDeepSleep ? 0.05 : 0.15)
    const movementScale = isMoving ? Math.random() * 2 : Math.random() * 0.1

    data.push({
      timestamp: timestamp.toISOString(),
      heart_rate,
      rr_interval,
      accel_x: +(movementScale * (Math.random() - 0.5) * 2).toFixed(3),
      accel_y: +(movementScale * (Math.random() - 0.5) * 2).toFixed(3),
      accel_z: +(9.81 + movementScale * (Math.random() - 0.5)).toFixed(3),
    })
  }

  return data
}

// Generate live streaming data point
export function generateLiveDataPoint(prevPoint) {
  const now = new Date()
  const baseHR = prevPoint?.heart_rate || 65
  const drift = (Math.random() - 0.5) * 4
  const heart_rate = Math.max(50, Math.min(110, Math.round(baseHR + drift)))

  const baseRR = prevPoint?.rr_interval || 900
  const rrDrift = (Math.random() - 0.5) * 30
  const rr_interval = Math.max(600, Math.min(1200, Math.round(baseRR + rrDrift)))

  const isMoving = Math.random() < 0.1
  const scale = isMoving ? Math.random() * 1.5 : 0.05

  // Simulate occasional irregular events
  const irregularHR = Math.random() < 0.05
  const apneaEvent = Math.random() < 0.03

  return {
    timestamp: now.toISOString(),
    heart_rate: irregularHR ? heart_rate + Math.round((Math.random() - 0.5) * 20) : heart_rate,
    rr_interval: apneaEvent ? rr_interval + 200 : rr_interval,
    accel_x: +(scale * (Math.random() - 0.5) * 2).toFixed(3),
    accel_y: +(scale * (Math.random() - 0.5) * 2).toFixed(3),
    accel_z: +(9.81 + scale * (Math.random() - 0.5)).toFixed(3),
    alerts: [
      ...(irregularHR ? [{ type: 'warning', message: 'Irregular heart rate detected' }] : []),
      ...(apneaEvent ? [{ type: 'danger', message: 'Possible apnea event — prolonged RR interval' }] : []),
    ],
    riskScore: Math.max(0, Math.min(100, 45 + (irregularHR ? 20 : 0) + (apneaEvent ? 25 : 0) + Math.round((Math.random() - 0.5) * 10))),
  }
}

export const mockExplanations = {
  shapValues: [
    { feature: 'BMI', value: 31.2, shap: 0.35, direction: 'risk' },
    { feature: 'Snoring Frequency', value: 5, shap: 0.28, direction: 'risk' },
    { feature: 'Neck Circumference', value: 42, shap: 0.18, direction: 'risk' },
    { feature: 'Heart Rate Variability', value: 32, shap: 0.15, direction: 'risk' },
    { feature: 'Sleep Duration', value: 5.8, shap: -0.12, direction: 'protective' },
    { feature: 'Age', value: 48, shap: 0.10, direction: 'risk' },
    { feature: 'Exercise Days/Week', value: 2, shap: -0.08, direction: 'protective' },
    { feature: 'Daytime Sleepiness', value: 14, shap: 0.07, direction: 'risk' },
    { feature: 'Alcohol Drinks/Week', value: 8, shap: 0.05, direction: 'risk' },
    { feature: 'Caffeine Cups/Day', value: 3, shap: 0.03, direction: 'risk' },
  ],
  timeSeriesExplanation: {
    riskySegments: [
      { start: 120, end: 180, severity: 'high', label: 'Apnea cluster detected' },
      { start: 280, end: 310, severity: 'moderate', label: 'HRV irregularity' },
      { start: 380, end: 420, severity: 'high', label: 'Extended low-oxygen pattern' },
    ],
  },
  counterfactual: {
    currentBMI: 31.2,
    currentRisk: 72,
    scenarios: [
      { bmi: 30, risk: 65 },
      { bmi: 28, risk: 52 },
      { bmi: 26, risk: 38 },
      { bmi: 25, risk: 30 },
      { bmi: 24, risk: 24 },
      { bmi: 22, risk: 18 },
    ],
  },
}

export const mockRecommendations = {
  riskLevel: 'high',
  categories: [
    {
      title: 'Sleep Hygiene',
      icon: 'moon',
      items: [
        { text: 'Maintain a consistent sleep schedule — go to bed and wake up at the same time daily', priority: 'high' },
        { text: 'Elevate your head 30–45° with a wedge pillow to reduce airway obstruction', priority: 'high' },
        { text: 'Sleep on your side instead of your back to keep airways open', priority: 'medium' },
        { text: 'Keep your bedroom temperature between 18–20°C for optimal sleep', priority: 'low' },
      ],
    },
    {
      title: 'Lifestyle Changes',
      icon: 'activity',
      items: [
        { text: 'Target BMI reduction from 31.2 to below 25 — even a 10% weight loss can significantly reduce OSA severity', priority: 'high' },
        { text: 'Increase exercise to 150+ minutes per week of moderate aerobic activity', priority: 'high' },
        { text: 'Reduce alcohol consumption, especially within 3 hours of bedtime', priority: 'medium' },
        { text: 'Quit smoking — it increases upper airway inflammation and fluid retention', priority: 'medium' },
      ],
    },
    {
      title: 'Medical Attention',
      icon: 'stethoscope',
      items: [
        { text: 'Schedule a consultation with a sleep medicine specialist', priority: 'high' },
        { text: 'Consider a polysomnography (overnight sleep study) for definitive diagnosis', priority: 'high' },
        { text: 'Discuss CPAP therapy options if OSA is confirmed', priority: 'medium' },
        { text: 'Monitor blood pressure — OSA is linked to hypertension', priority: 'medium' },
      ],
    },
    {
      title: 'Daily Monitoring',
      icon: 'watch',
      items: [
        { text: 'Continue wearing your health tracker during sleep for continuous data', priority: 'medium' },
        { text: 'Log daytime sleepiness levels using the Epworth Sleepiness Scale', priority: 'low' },
        { text: 'Track snoring patterns with a bedside app or partner observations', priority: 'low' },
      ],
    },
  ],
}
