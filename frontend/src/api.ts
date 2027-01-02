export type IdentifierType =
  | "PAN"
  | "AADHAAR"
  | "PHONE"
  | "EMAIL"
  | "UPI"
  | "IFSC"
  | "BANK_ACCOUNT";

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

export type ThrottledReason = "rate_limited" | "daily_limit";

export type PlaygroundResult =
  | { kind: "ok"; data: PlaygroundResponse }
  | { kind: "throttled"; reason: ThrottledReason }
  | { kind: "error"; status: number }
  | { kind: "network_error" };

function baseUrl(): string {
  return import.meta.env.VITE_API_URL ?? "";
}

export async function runPlayground(
  text: string,
  useModel: boolean,
): Promise<PlaygroundResult> {
  let response: Response;
  try {
    response = await fetch(`${baseUrl()}/v1/playground/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, use_model: useModel }),
    });
  } catch {
    return { kind: "network_error" };
  }
  if (response.status === 429) {
    let reason: ThrottledReason = "rate_limited";
    try {
      const body = (await response.clone().json()) as { reason?: string };
      if (body?.reason === "daily_limit") reason = "daily_limit";
    } catch {
      /* body was not JSON; keep the default reason */
    }
    return { kind: "throttled", reason };
  }
  if (!response.ok) {
    return { kind: "error", status: response.status };
  }
  try {
    const data = (await response.json()) as PlaygroundResponse;
    return { kind: "ok", data };
  } catch {
    return { kind: "network_error" };
  }
}
