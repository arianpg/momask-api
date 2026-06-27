import assert from "node:assert/strict";
import { afterEach, beforeEach, describe, it } from "node:test";
import { AddressInfo } from "node:net";
import { Server } from "node:http";
import { createAppServer } from "../server.js";
import type { WrapperConfig } from "../config.js";
import type { GenerateRequest } from "../schema.js";
import type { MomaskClient, MomaskGenerateResult } from "../momaskClient.js";

const BVH = Buffer.from(`HIERARCHY
ROOT Hips
{
  OFFSET 0 0 0
  CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation
}
MOTION
Frames: 8
Frame Time: 0.05
0 0 0 0 0 0
`);

function config(): WrapperConfig {
  return {
    host: "127.0.0.1",
    port: 0,
    momaskApiBaseUrl: "http://momask-api:8000",
    requestBodyLimitBytes: 64 * 1024,
    totalTimeoutMs: 1000,
    momaskTimeoutMs: 1000,
    conversionTimeoutMs: 1000,
    tmpRoot: "/tmp/momask-wrapper-test",
    logLevel: "silent"
  };
}

class FakeMomaskClient implements MomaskClient {
  public payloads: GenerateRequest[] = [];
  public readyValue = true;

  public async generate(payload: GenerateRequest): Promise<MomaskGenerateResult> {
    this.payloads.push(payload);
    return {
      body: BVH,
      headers: {
        "content-type": "application/octet-stream",
        "x-momask-output-type": "bvh",
        "x-momask-frames": "8",
        "x-momask-duration-ms": "400",
        "x-momask-requested-duration-ms": "300",
        "x-momask-seed": "123",
        "x-momask-foot-ik": "true",
        "x-momask-device": "cpu"
      }
    };
  }

  public async ready(): Promise<boolean> {
    return this.readyValue;
  }
}

describe("momask-wrapper server", () => {
  let server: Server;
  let client: FakeMomaskClient;
  let baseUrl: string;

  beforeEach(async () => {
    client = new FakeMomaskClient();
    server = createAppServer({
      config: config(),
      momaskClient: client,
      converter: async () => ({
        vrma: Buffer.from("VRMA"),
        specVersion: "1.0",
        converterVersion: "test-converter"
      })
    });
    await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
    const address = server.address() as AddressInfo;
    baseUrl = `http://127.0.0.1:${address.port}`;
  });

  afterEach(async () => {
    server.closeAllConnections();
    await new Promise<void>((resolve, reject) => {
      server.close((error) => (error ? reject(error) : resolve()));
    });
  });

  it("returns upstream BVH when output_type is bvh", async () => {
    const response = await fetch(`${baseUrl}/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Request-Id": "req-1" },
      body: JSON.stringify({ prompt: "walk", duration_ms: 300, output_type: "bvh", seed: 123 })
    });

    assert.equal(response.status, 200);
    assert.equal(Buffer.from(await response.arrayBuffer()).toString("utf8"), BVH.toString("utf8"));
    assert.equal(response.headers.get("x-request-id"), "req-1");
    assert.equal(response.headers.get("x-momask-output-type"), "bvh");
    assert.equal(response.headers.get("x-momask-internal-output-type"), "bvh");
    assert.equal(client.payloads[0].output_type, "bvh");
  });

  it("converts upstream BVH when output_type is vrma", async () => {
    const response = await fetch(`${baseUrl}/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: "walk", duration_ms: 300, output_type: "vrma", seed: 123 })
    });

    assert.equal(response.status, 200);
    assert.equal(Buffer.from(await response.arrayBuffer()).toString("utf8"), "VRMA");
    assert.equal(response.headers.get("x-momask-output-type"), "vrma");
    assert.equal(response.headers.get("x-vrma-converter"), "test-converter");
    assert.equal(response.headers.get("x-vrma-spec-version"), "1.0");
  });

  it("defaults output_type to bvh", async () => {
    const response = await fetch(`${baseUrl}/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: "walk", duration_ms: 300 })
    });

    assert.equal(response.status, 200);
    assert.equal(response.headers.get("x-momask-output-type"), "bvh");
  });

  it("returns ready based on upstream readiness", async () => {
    let response = await fetch(`${baseUrl}/ready`);
    assert.equal(response.status, 200);
    assert.equal(((await response.json()) as any).status, "ready");

    client.readyValue = false;
    response = await fetch(`${baseUrl}/ready`);
    assert.equal(response.status, 503);
    assert.equal(((await response.json()) as any).status, "not_ready");
  });

  it("rejects invalid output_type", async () => {
    const response = await fetch(`${baseUrl}/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: "walk", duration_ms: 300, output_type: "fbx" })
    });

    assert.equal(response.status, 400);
    assert.equal(((await response.json()) as any).error.code, "validation_error");
  });
});
