import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { parseGenerateRequest, toMomaskPayload } from "../schema.js";

describe("schema", () => {
  it("removes output_type before forwarding to momask-api", () => {
    const request = parseGenerateRequest({
      prompt: " walk ",
      duration_ms: 300,
      output_type: "vrma",
      seed: 123
    });

    assert.equal(request.prompt, "walk");
    assert.equal(request.output_type, "vrma");
    assert.deepEqual(toMomaskPayload(request), {
      prompt: "walk",
      duration_ms: 300,
      seed: 123
    });
  });
});
