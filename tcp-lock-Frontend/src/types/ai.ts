export type FaceVerificationMode = 'FINGERPRINT_ONLY' | 'FINGERPRINT_AND_FACE' | 'ADAPTIVE_FACE_REQUIRED'
export type SourceType = 'VIDEO_SIMULATION' | 'SYNTHETIC_SIMULATION' | 'LIVE_CAMERA'
export type CameraSourceMode = 'video_file' | 'image_sequence' | 'synthetic_events' | 'webcam' | 'esp32_cam'

export interface AIConfigDTO {
  aiEnabled: boolean
  faceVerificationMode: FaceVerificationMode
  faceThreshold: number
  personConfidence: number
  loiteringSeconds: number
  tailgatingWindowSeconds: number
  idleFps: number
  activeFps: number
  evidenceEnabled: boolean
}

export interface AICameraDTO {
  cameraId: string
  name: string
  mode: CameraSourceMode | string
  sourceType: SourceType
  online: boolean
  paused: boolean
  speed: number
  captureFps: number
  bandwidthKbps?: number | null
  lastFrameAt?: string | null
  lastError?: string | null
  roi: [number, number, number, number]
  virtualLine: [[number, number], [number, number]]
}

export interface AITrackDTO {
  trackId: number
  bbox: [number, number, number, number]
  confidence: number
  state: string
  direction: string
  inRoi: boolean
  dwellSeconds: number
}

export interface AIAccessSessionDTO {
  sessionId: string
  triggerKind?: string
  expectedEntries: number
  actualEntries: number
  actualExits: number
  status: string
}

export interface AIMetricsDTO {
  workerState?: string
  runtimeName?: string
  cpuPercent: number
  ramMb: number
  captureFps: number
  inferenceFps: number
  latencyMs: number
  droppedFrames: number
  queueSize: number
  bandwidthKbps?: number | null
  recordedAt?: string
}

export interface FaceTemplateSummaryDTO {
  userId: string
  doorId: string
  sampleCount: number
  avgQuality: number
  updatedAt: string
}

export interface FaceEnrollmentDTO {
  id: string
  userId: string
  status: string
  reason?: string | null
  samplesCollected: number
  samplesTarget: number
  updatedAt: string
}

export interface FaceVerificationDTO {
  id: string
  userId?: string | null
  mode: string
  result: string
  similarity?: number | null
  threshold: number
  latencyMs: number
  sourceType: SourceType
  createdAt: string
}

export interface AIEventDTO {
  id: string
  kind: string
  severity: 'INFO' | 'WARN' | 'ALERT'
  sourceType: SourceType
  trackId?: number | null
  personCount?: number | null
  dwellSeconds?: number | null
  confidence?: number | null
  evidencePath?: string | null
  meta?: Record<string, unknown>
  occurredAt: string
}

export interface AIStatusDTO {
  doorId: string
  config: AIConfigDTO
  camera: AICameraDTO
  workerState: string
  runtimeName: string
  personCount: number
  tracks: AITrackDTO[]
  accessSession: AIAccessSessionDTO | null
  metrics: AIMetricsDTO | null
  faceTemplates: FaceTemplateSummaryDTO[]
  faceEnrollments: FaceEnrollmentDTO[]
  faceVerifications: FaceVerificationDTO[]
  events: AIEventDTO[]
}

export interface FaceEnrollResponse {
  sessionId: string
  status: string
  reason: string
  faceCount: number
  qualityScore: number
  latencyMs: number
}

export interface FaceVerifyTestResponse {
  matched: boolean
  reason: string
  similarity: number
  threshold: number
  latencyMs: number
}
