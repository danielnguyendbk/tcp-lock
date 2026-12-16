import type {
  AIConfigDTO,
  AIMetricsDTO,
  AIStatusDTO,
  CameraSourceMode,
  FaceEnrollResponse,
  FaceVerifyTestResponse,
} from '../types/ai'

async function aiRequest<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch('/api' + path, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-TCP-Lock-Request': 'web' },
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({})) as { detail?: unknown }
    throw new Error(typeof error.detail === 'string' ? error.detail : 'Không thể xử lý yêu cầu AI.')
  }
  return response.status === 204 ? undefined as T : await response.json() as T
}

function withDoor(base: string, doorId?: string) {
  const d = doorId || import.meta.env.VITE_TCP_LOCK_DOOR_ID
  return d ? `${base}?door_id=${encodeURIComponent(d)}` : base
}

export const aiApi = {
  getStatus: (doorId?: string) => aiRequest<AIStatusDTO>(withDoor('/ai/status', doorId)),
  updateConfig: (
    patch: Partial<AIConfigDTO> & { sourceMode?: CameraSourceMode | string; sourceUri?: string },
    doorId?: string,
  ) => aiRequest<void>(withDoor('/ai/config', doorId), 'PUT', patch),
  controlSimulation: (
    body: {
      action:
        | 'pause'
        | 'resume'
        | 'reset'
        | 'set_speed'
        | 'synthetic_event'
        | 'disconnect_camera'
        | 'reconnect_camera'
        | 'trigger_access_session'
      speed?: number
      eventKind?: string
      trackId?: number
      personCount?: number
      dwellSeconds?: number
      expectedEntries?: number
    },
    doorId?: string,
  ) => aiRequest<Record<string, unknown>>(withDoor('/ai/simulation/control', doorId), 'POST', body),
  enrollFace: (
    body: { userId: string; sampleKey?: string; fromCamera?: boolean; sampleIndex?: number },
    doorId?: string,
  ) => aiRequest<FaceEnrollResponse>(withDoor('/ai/face/enroll', doorId), 'POST', body),
  removeFace: (userId: string, doorId?: string) => aiRequest<void>(withDoor(`/ai/face/${userId}`, doorId), 'DELETE'),
  verifyFaceTest: (
    body: { userId: string; sampleKey?: string; fromCamera?: boolean },
    doorId?: string,
  ) => aiRequest<FaceVerifyTestResponse>(withDoor('/ai/face/verify-test', doorId), 'POST', body),
  getMetrics: (limit = 30, doorId?: string) =>
    aiRequest<AIMetricsDTO[]>(withDoor('/ai/metrics', doorId) + (doorId || import.meta.env.VITE_TCP_LOCK_DOOR_ID ? '&' : '?') + `limit=${limit}`),
}

