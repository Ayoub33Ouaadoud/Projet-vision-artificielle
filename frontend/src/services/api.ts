import type { Dashboard, DamageAnalysis, Estimate, Health, Inspection, InspectionKind, Vehicle } from '../types/api';

const configuredApiBase = import.meta.env.VITE_API_URL;
const API_BASE = configuredApiBase === undefined
  ? 'http://127.0.0.1:8000'
  : configuredApiBase.replace(/\/$/, '');

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  const authToken = window.sessionStorage.getItem('autoinspect.authToken');
  const apiKey = window.sessionStorage.getItem('autoinspect.apiKey');
  const token = authToken || apiKey;
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(body.detail || `Erreur API ${response.status}`);
  }
  return response.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
});

export const api = {
  base: API_BASE,
  health: () => request<Health>('/api/health'),
  dashboard: () => request<Dashboard>('/api/dashboard'),
  vehicles: () => request<Vehicle[]>('/api/vehicles'),
  inspections: (query = '') => request<Inspection[]>(`/api/inspections${query ? `?query=${encodeURIComponent(query)}` : ''}`),
  inspection: (id: number) => request<Inspection>(`/api/inspections/${id}`),
  createVehicle: (body: Pick<Vehicle, 'vehicle_uid' | 'make' | 'model' | 'registration'>) => request<Vehicle>('/api/vehicles', json(body)),
  createInspection: (vehicle_id: number, inspection_type: InspectionKind) => request<Inspection>('/api/inspections', json({ vehicle_id, inspection_type })),
  analyzeImage: (inspectionId: number, file: File, angle: string) => {
    const form = new FormData(); form.append('inspection_id', String(inspectionId)); form.append('angle', angle); form.append('file', file);
    return request<DamageAnalysis>('/api/analysis/image', { method: 'POST', body: form });
  },
  analyzeVideo: (inspectionId: number, file: File, interval: number) => {
    const form = new FormData(); form.append('inspection_id', String(inspectionId)); form.append('frame_interval_seconds', String(interval)); form.append('file', file);
    return request<{ job_id: string; status: string; message: string }>('/api/analysis/video', { method: 'POST', body: form });
  },
  analysis: (id: string | number) => request<Record<string, unknown>>(`/api/analysis/${id}`),
  estimate: (inspection_id: number) => request<Estimate>('/api/estimates', json({ inspection_id, currency: 'MAD' })),
  compare: (checkin_inspection_id: number, checkout_inspection_id: number) => request<Record<string, unknown>>('/api/inspections/compare', json({ checkin_inspection_id, checkout_inspection_id })),
  correctDamage: (id: number, body: object) => request<Record<string, unknown>>(`/api/damages/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  generateReport: (inspection_id: number) => request<{ id: number; url: string }>('/api/reports/generate', json({ inspection_id })),
  mediaUrl: (id: number, kind: 'original' | 'annotated') => `${API_BASE}/api/media/${id}?kind=${kind}`,
  reportUrl: (id: number) => `${API_BASE}/api/reports/${id}`,
  exportUrl: (inspectionId: number, format: 'json' | 'csv') => `${API_BASE}/api/inspections/${inspectionId}/export?format=${format}`,
  register: (full_name: string, email: string, password: string) => request<{ access_token: string; expires_in: number; user: { id: number; email: string; full_name: string; role: string } }>('/api/auth/register', json({ full_name, email, password })),
  login: (email: string, password: string) => request<{ access_token: string; expires_in: number; user: { id: number; email: string; full_name: string; role: string } }>('/api/auth/login', json({ email, password })),
  me: () => request<{ id: number; email: string; full_name: string; role: string }>('/api/auth/me'),
  logout: () => request<void>('/api/auth/logout', { method: 'POST' }),
  logoutAll: () => request<void>('/api/auth/logout-all', { method: 'POST' }),
  changePassword: (current_password: string, new_password: string) => request<{ detail: string }>('/api/auth/password', json({ current_password, new_password })),
};
