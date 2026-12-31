export type IdentifierType =
  | "PAN"
  | "AADHAAR"
  | "PHONE"
  | "EMAIL"
  | "UPI"
  | "IFSC"
  | "ACCOUNT"
  | string;

export interface PlaygroundDetection {
  identifier_type: IdentifierType;
  start: number;
  end: number;
  token: string;
}

export interface PlaygroundResponse {
  masked_text: string;
  detections: PlaygroundDetection[];
  reply_masked: string | null;
  reply_restored: string | null;
  model_error: string | null;
}

export type PlaygroundResult =
  | { kind: "ok"; data: PlaygroundResponse }
  | { kind: "throttled" }
  | { kind: "error"; status: number };

function baseUrl(): string {
  return import.meta.env.VITE_API_URL ?? "http://localhost:8000";
}

export async function runPlayground(
  text: string,
  useModel: boolean,
): Promise<PlaygroundResult> {
  const response = await fetch(`${baseUrl()}/v1/playground/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, use_model: useModel }),
  });
  if (response.status === 429) {
    return { kind: "throttled" };
  }
  if (!response.ok) {
    return { kind: "error", status: response.status };
  }
  const data = (await response.json()) as PlaygroundResponse;
  return { kind: "ok", data };
}
