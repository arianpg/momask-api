import { createServer, IncomingMessage, Server, ServerResponse } from "node:http";
import { randomUUID } from "node:crypto";
import { mkdir, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { ApiError, errorBody } from "./errors.js";
import type { MomaskClient } from "./momaskClient.js";
import { parseGenerateRequest } from "./schema.js";
import type { BvhToVrmaConverter } from "./converter/bvhToVrma.js";
import type { WrapperConfig } from "./config.js";

export type AppDeps = {
  config: WrapperConfig;
  momaskClient: MomaskClient;
  converter: BvhToVrmaConverter;
};

let generationInProgress = false;

function requestId(req: IncomingMessage): string {
  const supplied = req.headers["x-request-id"];
  const value = Array.isArray(supplied) ? supplied[0] : supplied;
  if (value && value.length <= 128 && [...value].every((ch) => ch.charCodeAt(0) >= 32 && ch.charCodeAt(0) !== 127)) {
    return value;
  }
  return randomUUID().replaceAll("-", "");
}

function sendJson(res: ServerResponse, statusCode: number, body: object, requestIdValue: string): void {
  const content = Buffer.from(JSON.stringify(body));
  res.writeHead(statusCode, {
    "Content-Type": "application/json",
    "Content-Length": String(content.length),
    "Cache-Control": "no-store",
    "X-Request-Id": requestIdValue
  });
  res.end(content);
}

function sendError(res: ServerResponse, error: ApiError, requestIdValue: string): void {
  sendJson(res, error.statusCode, errorBody(error, requestIdValue), requestIdValue);
}

async function readJson(req: IncomingMessage, limitBytes: number): Promise<unknown> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req) {
    const buffer = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
    size += buffer.length;
    if (size > limitBytes) {
      throw new ApiError(413, "request_body_too_large", "Request body is too large.", [
        { field: "body", message: `Request body must be ${limitBytes} bytes or less.` }
      ]);
    }
    chunks.push(buffer);
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8"));
  } catch (error) {
    throw new ApiError(400, "json_parse_error", "Request body is not valid JSON.", [
      { field: "body", message: "Invalid JSON." }
    ]);
  }
}

function copyMomaskHeaders(upstream: Record<string, string>, outputType: "bvh" | "vrma"): Record<string, string> {
  const headers: Record<string, string> = {
    "Cache-Control": "no-store",
    "X-Momask-Output-Type": outputType,
    "X-Momask-Internal-Output-Type": upstream["x-momask-output-type"] ?? "bvh"
  };
  for (const name of [
    "x-momask-frames",
    "x-momask-duration-ms",
    "x-momask-requested-duration-ms",
    "x-momask-seed",
    "x-momask-foot-ik",
    "x-momask-device"
  ]) {
    const value = upstream[name];
    if (value != null) {
      headers[name.replace(/^x-/, "X-").replace(/-([a-z])/g, (_m, ch: string) => `-${ch.toUpperCase()}`)] = value;
    }
  }
  return headers;
}

function numberHeader(headers: Record<string, string>, name: string, fallback: number): number {
  const value = Number.parseInt(headers[name] ?? "", 10);
  return Number.isFinite(value) ? value : fallback;
}

function boolHeader(headers: Record<string, string>, name: string): boolean {
  return (headers[name] ?? "").toLowerCase() === "true";
}

function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message.trim() !== "") {
    return error.message;
  }
  return "Unknown error.";
}

async function withTimeout<T>(promise: Promise<T>, timeoutMs: number, code: string, message: string): Promise<T> {
  let timer: NodeJS.Timeout | undefined;
  const timeout = new Promise<never>((_resolve, reject) => {
    timer = setTimeout(() => reject(new ApiError(408, code, message)), timeoutMs);
  });
  try {
    return await Promise.race([promise, timeout]);
  } finally {
    if (timer != null) {
      clearTimeout(timer);
    }
  }
}

function remainingTimeout(deadlineMs: number, code: string, message: string): number {
  const remaining = deadlineMs - Date.now();
  if (remaining <= 0) {
    throw new ApiError(408, code, message);
  }
  return remaining;
}

async function handleGenerate(req: IncomingMessage, res: ServerResponse, deps: AppDeps, requestIdValue: string): Promise<void> {
  if (generationInProgress) {
    throw new ApiError(429, "concurrent_generation_limit", "Another generation request is already running.");
  }

  const contentType = (req.headers["content-type"] ?? "").toString().split(";")[0].trim().toLowerCase();
  if (contentType !== "application/json") {
    throw new ApiError(415, "unsupported_media_type", "Content-Type must be application/json.", [
      { field: "Content-Type", message: "Expected application/json." }
    ]);
  }

  generationInProgress = true;
  const tmpDir = join(deps.config.tmpRoot, requestIdValue);
  const totalDeadlineMs = Date.now() + deps.config.totalTimeoutMs;
  try {
    const body = await readJson(req, deps.config.requestBodyLimitBytes);
    const payload = parseGenerateRequest(body);
    const upstream = await withTimeout(
      deps.momaskClient.generate(payload, requestIdValue),
      Math.min(
        deps.config.momaskTimeoutMs,
        remainingTimeout(totalDeadlineMs, "generation_timeout", "Generation timed out.")
      ),
      "generation_timeout",
      "Generation timed out."
    );

    if (payload.output_type === "bvh") {
      const headers = {
        ...copyMomaskHeaders(upstream.headers, "bvh"),
        "Content-Type": "application/octet-stream",
        "Content-Disposition": 'attachment; filename="motion.bvh"',
        "Content-Length": String(upstream.body.length),
        "X-Request-Id": requestIdValue
      };
      res.writeHead(200, headers);
      res.end(upstream.body);
      return;
    }

    await mkdir(tmpDir, { recursive: true });
    await writeFile(join(tmpDir, "input.bvh"), upstream.body);

    const frames = numberHeader(upstream.headers, "x-momask-frames", 0);
    const durationMs = numberHeader(upstream.headers, "x-momask-duration-ms", 0);
    const footIk = boolHeader(upstream.headers, "x-momask-foot-ik");
    const converted = await withTimeout(
      deps.converter({ bvh: upstream.body, requestId: requestIdValue, frames, durationMs, footIk }),
      Math.min(
        deps.config.conversionTimeoutMs,
        remainingTimeout(totalDeadlineMs, "conversion_timeout", "BVH to VRMA conversion timed out.")
      ),
      "conversion_timeout",
      "BVH to VRMA conversion timed out."
    );

    await writeFile(join(tmpDir, "output.vrma"), converted.vrma);
    const headers = {
      ...copyMomaskHeaders(upstream.headers, "vrma"),
      "Content-Type": "application/octet-stream",
      "Content-Disposition": 'attachment; filename="motion.vrma"',
      "Content-Length": String(converted.vrma.length),
      "X-Request-Id": requestIdValue,
      "X-VRMA-Converter": converted.converterVersion,
      "X-VRMA-Spec-Version": converted.specVersion
    };
    res.writeHead(200, headers);
    res.end(converted.vrma);
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    const message = errorMessage(error);
    console.error(`event=conversion_failed request_id=${requestIdValue} message=${JSON.stringify(message)}`);
    throw new ApiError(422, "conversion_failed", "BVH to VRMA conversion failed.", [
      { field: "converter", message }
    ]);
  } finally {
    generationInProgress = false;
    await rm(tmpDir, { recursive: true, force: true });
  }
}

async function handleReady(res: ServerResponse, deps: AppDeps, requestIdValue: string): Promise<void> {
  const momaskReady = await deps.momaskClient.ready();
  const ready = momaskReady;
  sendJson(
    res,
    ready ? 200 : 503,
    {
      status: ready ? "ready" : "not_ready",
      momask_api: momaskReady ? "ready" : "not_ready",
      converter: "ready"
    },
    requestIdValue
  );
}

export function createAppServer(deps: AppDeps): Server {
  return createServer(async (req, res) => {
    const requestIdValue = requestId(req);
    try {
      if (req.method === "GET" && req.url === "/health") {
        sendJson(res, 200, { status: "ok" }, requestIdValue);
        return;
      }
      if (req.method === "GET" && req.url === "/ready") {
        await handleReady(res, deps, requestIdValue);
        return;
      }
      if (req.method === "POST" && req.url === "/generate") {
        await handleGenerate(req, res, deps, requestIdValue);
        return;
      }
      throw new ApiError(404, "not_found", "Route not found.");
    } catch (error) {
      if (error instanceof ApiError) {
        sendError(res, error, requestIdValue);
        return;
      }
      sendError(res, new ApiError(500, "internal_error", "Internal server error."), requestIdValue);
    }
  });
}
