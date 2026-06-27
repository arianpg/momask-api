import { ApiError, ErrorDetail } from "./errors.js";

export type OutputType = "bvh" | "vrma";

export type GenerateRequest = {
  prompt: string;
  duration_ms: number;
  output_type: OutputType;
  seed?: number;
  random_seed?: boolean;
  foot_ik?: boolean;
  time_steps?: number;
  cond_scale?: number;
  temperature?: number;
  topkr?: number;
  gumbel_sample?: boolean;
  residual_temperature?: number;
  residual_cond_scale?: number;
};

const ALLOWED_FIELDS = new Set([
  "prompt",
  "duration_ms",
  "output_type",
  "seed",
  "random_seed",
  "foot_ik",
  "time_steps",
  "cond_scale",
  "temperature",
  "topkr",
  "gumbel_sample",
  "residual_temperature",
  "residual_cond_scale"
]);

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requireNumber(obj: Record<string, unknown>, field: string, details: ErrorDetail[]): number | undefined {
  const value = obj[field];
  if (typeof value !== "number" || !Number.isFinite(value)) {
    details.push({ field, message: `${field} must be a finite number.` });
    return undefined;
  }
  return value;
}

function optionalNumber(
  obj: Record<string, unknown>,
  field: string,
  min: number,
  max: number,
  details: ErrorDetail[]
): number | undefined {
  const value = obj[field];
  if (value == null) {
    return undefined;
  }
  if (typeof value !== "number" || !Number.isFinite(value) || value < min || value > max) {
    details.push({ field, message: `${field} must be a finite number between ${min} and ${max}.` });
    return undefined;
  }
  return value;
}

function optionalInteger(
  obj: Record<string, unknown>,
  field: string,
  min: number,
  max: number,
  details: ErrorDetail[]
): number | undefined {
  const value = obj[field];
  if (value == null) {
    return undefined;
  }
  if (typeof value !== "number" || !Number.isInteger(value) || value < min || value > max) {
    details.push({ field, message: `${field} must be an integer between ${min} and ${max}.` });
    return undefined;
  }
  return value;
}

function optionalBoolean(obj: Record<string, unknown>, field: string, details: ErrorDetail[]): boolean | undefined {
  const value = obj[field];
  if (value == null) {
    return undefined;
  }
  if (typeof value !== "boolean") {
    details.push({ field, message: `${field} must be a boolean.` });
    return undefined;
  }
  return value;
}

export function parseGenerateRequest(value: unknown): GenerateRequest {
  const details: ErrorDetail[] = [];

  if (!isPlainObject(value)) {
    throw new ApiError(400, "validation_error", "Request validation failed.", [
      { field: "body", message: "Request body must be a JSON object." }
    ]);
  }

  for (const key of Object.keys(value)) {
    if (!ALLOWED_FIELDS.has(key)) {
      details.push({ field: key, message: "Unknown field." });
    }
  }

  const promptRaw = value.prompt;
  let prompt = "";
  if (typeof promptRaw !== "string") {
    details.push({ field: "prompt", message: "prompt must be a string." });
  } else {
    prompt = promptRaw.trim();
    if (prompt.length < 1 || prompt.length > 512) {
      details.push({ field: "prompt", message: "prompt must be between 1 and 512 characters after trimming." });
    }
  }

  const durationMs = requireNumber(value, "duration_ms", details);

  let outputType: OutputType = "bvh";
  if (value.output_type != null) {
    if (value.output_type !== "bvh" && value.output_type !== "vrma") {
      details.push({ field: "output_type", message: "output_type must be bvh or vrma." });
    } else {
      outputType = value.output_type;
    }
  }

  const seed = optionalInteger(value, "seed", 0, 4294967295, details);
  const randomSeed = optionalBoolean(value, "random_seed", details);
  const footIk = optionalBoolean(value, "foot_ik", details);
  const timeSteps = optionalInteger(value, "time_steps", 1, 100, details);
  const condScale = optionalNumber(value, "cond_scale", 0.0, 20.0, details);
  const temperature = optionalNumber(value, "temperature", 0.01, 10.0, details);
  const topkr = optionalNumber(value, "topkr", 0.0, 0.99, details);
  const gumbelSample = optionalBoolean(value, "gumbel_sample", details);
  const residualTemperature = optionalNumber(value, "residual_temperature", 0.01, 10.0, details);
  const residualCondScale = optionalNumber(value, "residual_cond_scale", 0.0, 20.0, details);

  if (details.length > 0 || durationMs == null) {
    throw new ApiError(400, "validation_error", "Request validation failed.", details);
  }

  return {
    prompt,
    duration_ms: durationMs,
    output_type: outputType,
    ...(seed != null ? { seed } : {}),
    ...(randomSeed != null ? { random_seed: randomSeed } : {}),
    ...(footIk != null ? { foot_ik: footIk } : {}),
    ...(timeSteps != null ? { time_steps: timeSteps } : {}),
    ...(condScale != null ? { cond_scale: condScale } : {}),
    ...(temperature != null ? { temperature } : {}),
    ...(topkr != null ? { topkr } : {}),
    ...(gumbelSample != null ? { gumbel_sample: gumbelSample } : {}),
    ...(residualTemperature != null ? { residual_temperature: residualTemperature } : {}),
    ...(residualCondScale != null ? { residual_cond_scale: residualCondScale } : {})
  };
}

export function toMomaskPayload(payload: GenerateRequest): Record<string, unknown> {
  const { output_type: _outputType, ...momaskPayload } = payload;
  return momaskPayload;
}
