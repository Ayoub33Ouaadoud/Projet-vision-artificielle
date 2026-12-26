export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  role: string;
}

export interface AuthResponse {
  access_token: string;
  expires_in: number;
  user: AuthUser;
}

export type InspectionKind = 'check-in' | 'check-out';
export type Severity = 'light' | 'moderate' | 'important' | 'critical';

export interface Health {
  status: string;
  model_status: string;
  model_weights: string | null;
}

export interface Vehicle {
  id: number;
  vehicle_uid: string;
  make: string | null;
  model: string | null;
  registration: string | null;
}

export interface Damage {
  id: number;
  predicted_class: string;
  corrected_class: string | null;
  predicted_severity: Severity;
  corrected_severity: Severity | null;
  confidence: number;
  area_ratio: number | null;
  component: string | null;
  zone: string | null;
  mask_json: string | null;
  bbox_json: string | null;
}

export interface Media {
  id: number;
  stored_name: string;
  media_type: 'image' | 'video';
  angle: string | null;
  analysis_status: string;
  annotated_name: string | null;
  damages: Damage[];
}

export interface Inspection {
  id: number;
  reference: string;
  vehicle_id: number;
  inspection_type: InspectionKind;
  inspected_at: string;
  status: string;
  human_validation_status: string;
  notes: string | null;
  media: Media[];
}

export interface Dashboard {
  vehicles: number;
  inspections: number;
  damages: number;
  damage_categories: Record<string, number>;
  severity_distribution: Record<string, number>;
  estimate_min_total: number;
  estimate_max_total: number;
  currency: string;
  estimates_are_demo_catalog: boolean;
  recent_inspections: Array<{ id: number; reference: string; inspection_type: InspectionKind; inspected_at: string; vehicle_uid: string }>;
}

export interface DamageAnalysis {
  status: string;
  message: string;
  media_id: number | null;
  inspection_id: number | null;
  annotated_url: string | null;
  damages: Array<Record<string, unknown>>;
}

export interface Estimate {
  currency: string;
  source: string;
  fictional_demo_prices: boolean;
  items: Array<{ damage_ids: number[]; part: string; operation: string; cost_min: number; cost_max: number; assumptions: string[]; source: string }>;
  unpriced_damage_ids: number[];
  total_min: number;
  total_max: number;
  disclaimer: string;
}
