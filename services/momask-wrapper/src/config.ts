export type WrapperConfig = {
  host: string;
  port: number;
  momaskApiBaseUrl: string;
  requestBodyLimitBytes: number;
  totalTimeoutMs: number;
  momaskTimeoutMs: number;
  conversionTimeoutMs: number;
  tmpRoot: string;
  logLevel: string;
};

function envInt(name: string, defaultValue: number): number {
  const raw = process.env[name];
  if (raw == null || raw === "") {
    return defaultValue;
  }
  const value = Number.parseInt(raw, 10);
  if (!Number.isFinite(value)) {
    throw new Error(`${name} must be an integer`);
  }
  return value;
}

export function getConfig(): WrapperConfig {
  const momaskApiBaseUrl = process.env.MOMASK_API_BASE_URL;
  if (momaskApiBaseUrl == null || momaskApiBaseUrl.trim() === "") {
    throw new Error("MOMASK_API_BASE_URL is required");
  }

  return {
    host: process.env.WRAPPER_HOST ?? "0.0.0.0",
    port: envInt("WRAPPER_PORT", 8000),
    momaskApiBaseUrl: momaskApiBaseUrl.replace(/\/+$/, ""),
    requestBodyLimitBytes: envInt("WRAPPER_REQUEST_BODY_LIMIT_BYTES", 64 * 1024),
    totalTimeoutMs: envInt("WRAPPER_TOTAL_TIMEOUT_SEC", 180) * 1000,
    momaskTimeoutMs: envInt("WRAPPER_MOMASK_TIMEOUT_SEC", 120) * 1000,
    conversionTimeoutMs: envInt("WRAPPER_CONVERSION_TIMEOUT_SEC", 60) * 1000,
    tmpRoot: process.env.WRAPPER_TMP_ROOT ?? "/tmp/momask-wrapper",
    logLevel: process.env.WRAPPER_LOG_LEVEL ?? "info"
  };
}
