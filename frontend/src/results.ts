export type Language = "en" | "hi" | "hinglish";

export type Split = "tune" | "test" | "redteam";

export type DetectorStatus = "ran" | "not_run";

export type IdentifierType =
  | "AADHAAR"
  | "PAN"
  | "PHONE"
  | "UPI"
  | "BANK_ACCOUNT"
  | "IFSC"
  | "EMAIL";

export interface TypeScore {
  identifier_type: IdentifierType;
  gold: number;
  caught: number;
  supported: boolean;
  recall: number | null;
}

export interface LanguageScore {
  language: Language;
  gold: number;
  caught: number;
  recall: number | null;
}

export interface DetectorResult {
  name: string;
  status: DetectorStatus;
  reason: string | null;
  by_type: TypeScore[];
  by_language: LanguageScore[];
  recall: number | null;
  recall_any_type: number | null;
  recall_supported_types: number | null;
  precision: number | null;
  false_alarms: number;
  clean_messages_flagged: number;
  latency_ms_p50: number | null;
  latency_ms_p95: number | null;
  cost_per_1000_usd: number | null;
}

export interface BenchmarkResults {
  generated_at: string;
  split: Split;
  sample_count: number;
  dataset_sha256: string;
  detectors: DetectorResult[];
}
