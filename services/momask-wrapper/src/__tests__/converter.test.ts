import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describe, it } from "node:test";
import { convertBvhToVrma } from "../converter/bvhToVrma.js";

describe("bvhToVrma converter", () => {
  it("converts BVH to a binary VRMA/GLB buffer in Node.js", async () => {
    const bvh = await readFile("../momask-api/momask_api/vendor/momask_codes/visualization/data/template.bvh");

    const result = await convertBvhToVrma({
      bvh,
      requestId: "test",
      frames: 1,
      durationMs: 50,
      footIk: true
    });

    assert.equal(result.specVersion, "1.0");
    assert.equal(result.converterVersion, "bvh2vrma-node-port-0.1.0");
    assert.equal(result.vrma.subarray(0, 4).toString("ascii"), "glTF");
    assert.ok(result.vrma.length > 0);
  });
});
