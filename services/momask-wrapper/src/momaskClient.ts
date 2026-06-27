import { ApiError } from "./errors.js";
import { GenerateRequest, toMomaskPayload } from "./schema.js";

export type MomaskGenerateResult = {
  body: Buffer;
  headers: Record<string, string>;
};

export type MomaskClient = {
  generate(payload: GenerateRequest, requestId: string): Promise<MomaskGenerateResult>;
  ready(): Promise<boolean>;
};

function headersToRecord(headers: Headers): Record<string, string> {
  const result: Record<string, string> = {};
  headers.forEach((value, key) => {
    result[key.toLowerCase()] = value;
  });
  return result;
}

function timeoutSignal(timeoutMs: number): AbortController {
  const controller = new AbortController();
  setTimeout(() => controller.abort(), timeoutMs).unref();
  return controller;
}

function validateBvhResponse(body: Buffer, headers: Record<string, string>): void {
  if (body.length === 0) {
    throw new ApiError(502, "upstream_invalid_response", "Internal BVH generation API returned an empty body.");
  }
  const contentType = (headers["content-type"] ?? "").split(";")[0].trim().toLowerCase();
  if (contentType !== "application/octet-stream") {
    throw new ApiError(502, "upstream_invalid_response", "Internal BVH generation API returned an invalid Content-Type.");
  }
  const text = body.toString("utf8");
  if (!text.includes("HIERARCHY") || !text.includes("MOTION")) {
    throw new ApiError(502, "upstream_invalid_response", "Internal BVH generation API returned a non-BVH body.");
  }
  const framesHeader = headers["x-momask-frames"];
  const framesMatch = text.match(/Frames:\s*(\d+)/);
  if (framesHeader != null && framesMatch != null && framesHeader !== framesMatch[1]) {
    throw new ApiError(502, "upstream_invalid_response", "BVH frame count did not match X-Momask-Frames.");
  }
}

export function createMomaskClient(baseUrl: string, timeoutMs: number): MomaskClient {
  return {
    async generate(payload: GenerateRequest, requestId: string): Promise<MomaskGenerateResult> {
      const controller = timeoutSignal(timeoutMs);
      let response: Response;
      try {
        response = await fetch(`${baseUrl}/generate`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Request-Id": requestId
          },
          body: JSON.stringify(toMomaskPayload(payload)),
          signal: controller.signal
        });
      } catch (error) {
        if (controller.signal.aborted) {
          throw new ApiError(408, "generation_timeout", "Internal BVH generation API timed out.");
        }
        throw new ApiError(503, "upstream_unavailable", "Internal BVH generation API is unavailable.");
      }

      const headers = headersToRecord(response.headers);
      const body = Buffer.from(await response.arrayBuffer());

      if (!response.ok) {
        let detailMessage = `HTTP ${response.status}`;
        try {
          const upstream = JSON.parse(body.toString("utf8"));
          const upstreamCode = upstream?.error?.code;
          if (typeof upstreamCode === "string") {
            detailMessage = upstreamCode;
          }
        } catch {
          // Keep HTTP status detail when upstream body is not JSON.
        }
        throw new ApiError(response.status, "upstream_error", "Internal BVH generation API returned an error.", [
          { field: "upstream.code", message: detailMessage }
        ]);
      }

      validateBvhResponse(body, headers);
      return { body, headers };
    },

    async ready(): Promise<boolean> {
      const controller = timeoutSignal(Math.min(timeoutMs, 5000));
      try {
        const response = await fetch(`${baseUrl}/ready`, { signal: controller.signal });
        return response.ok;
      } catch {
        return false;
      }
    }
  };
}
