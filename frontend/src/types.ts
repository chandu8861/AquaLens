export interface User {
  id: number;
  email: string;
  full_name: string;
  role: "admin" | "researcher" | "citizen";
  is_active: boolean;
  scans_count?: number;
  created_at?: string;
}

export interface Triage {
  severity: string;
  executive_summary?: string;
  empirical_citations?: string[];
  immediate_public_health_actions?: string[];
  likely_contamination_drivers?: string[];
  recommended_lab_followup?: string[];
  civic_escalation_required?: boolean;
  civic_escalation_letter?: { subject: string; target_authority: string; formal_body: string };
  uncertainty_and_limitations?: string;
}

export interface InspectionRecord {
  id: string;
  user_id: number | null;
  source_origin?: string;
  source_name?: string;
  water_type: string;
  latitude: number | null;
  longitude: number | null;
  location_label: string;
  image_path?: string | null;
  overlay_path?: string | null;
  image_sha256?: string;
  cv_metrics: Record<string, unknown>;
  tabular_inputs: Record<string, number>;
  ml_output: Record<string, unknown>;
  regulatory_output: Record<string, unknown>;
  fusion_score: number;
  severity: string;
  data_completeness: number;
  triage: Triage;
  model_used: string;
  payload_hash?: string;
  previous_hash?: string;
  record_hash?: string;
  created_at?: string;
  fusion?: {
    water_risk_index: number; severity: string; mode?: string; mode_label?: string; warnings?: string[];
    safety_overrides?: string[]; ml_risk_score?: number; visual_ml_risk_score?: number | null;
    vlm_visual_risk_score?: number | null; optical_risk_score?: number | null;
    agreement_boost?: boolean; fusion_weights?: Record<string, number>; chemical_completeness_pct?: number;
  };
  triage_meta?: Record<string, unknown>;
}

export type Page =
  | "landing"
  | "scanner"
  | "batch"
  | "map"
  | "record"
  | "simulator"
  | "civic"
  | "guide"
  | "sdg"
  | "admin-overview"
  | "admin-console"
  | "admin-ai"
  | "admin-playground"
  | "admin-arena"
  | "admin-users"
  | "admin-policies"
  | "admin-audit";

export const SEVERITY_COLORS: Record<string, string> = {
  SAFE: "#10B981",
  ADVISORY: "#F59E0B",
  WARNING: "#F97316",
  CRITICAL: "#EF4444",
};

export const PARAM_FIELDS: { key: string; label: string; unit: string; min: number; max: number; step: number; core?: boolean; hint?: string }[] = [
  { key: "ph", label: "pH", unit: "", min: 0, max: 14, step: 0.1, core: true },
  { key: "Turbidity", label: "Turbidity", unit: "NTU", min: 0, max: 500, step: 0.1, core: true },
  { key: "Solids", label: "TDS / Solids", unit: "mg/L", min: 0, max: 5000, step: 1, core: true },
  { key: "Hardness", label: "Hardness", unit: "mg/L CaCO₃", min: 0, max: 2000, step: 1, core: true },
  { key: "Chloramines", label: "Chloramines / Chlorine", unit: "mg/L", min: 0, max: 20, step: 0.1, core: true },
  { key: "Sulfate", label: "Sulfate", unit: "mg/L", min: 0, max: 2000, step: 1, core: true },
  { key: "Conductivity", label: "Conductivity", unit: "µS/cm", min: 0, max: 5000, step: 1, core: true },
  { key: "Organic_carbon", label: "Organic Carbon", unit: "mg/L", min: 0, max: 50, step: 0.1, core: true },
  { key: "Trihalomethanes", label: "Trihalomethanes", unit: "µg/L", min: 0, max: 500, step: 1, core: true },
  { key: "Nitrate", label: "Nitrate", unit: "mg/L", min: 0, max: 200, step: 0.1 },
  { key: "Fluoride", label: "Fluoride", unit: "mg/L", min: 0, max: 10, step: 0.05 },
  { key: "Chloride", label: "Chloride", unit: "mg/L", min: 0, max: 3000, step: 1 },
  { key: "Dissolved_Oxygen", label: "Dissolved Oxygen", unit: "mg/L", min: 0, max: 20, step: 0.1 },
  { key: "Iron", label: "Iron", unit: "mg/L", min: 0, max: 10, step: 0.05 },
  { key: "Arsenic", label: "Arsenic", unit: "mg/L", min: 0, max: 1, step: 0.001 },
  { key: "Water_Temp_C", label: "Water Temp", unit: "°C", min: 0, max: 60, step: 0.5 },
];
