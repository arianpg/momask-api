import { BVHLoader } from "three/examples/jsm/loaders/BVHLoader.js";
import { convertBVHToVRMAnimation } from "./convertBVHToVRMAnimation.js";
import { installNodeFileReader } from "./nodeFileReader.js";

export type BvhToVrmaInput = {
  bvh: Buffer;
  requestId: string;
  frames: number;
  durationMs: number;
  footIk: boolean;
};

export type BvhToVrmaOutput = {
  vrma: Buffer;
  specVersion: string;
  converterVersion: string;
};

export type BvhToVrmaConverter = (input: BvhToVrmaInput) => Promise<BvhToVrmaOutput>;

export const CONVERTER_VERSION = "bvh2vrma-node-port-0.1.0";
export const VRMA_SPEC_VERSION = "1.0";

export async function convertBvhToVrma(input: BvhToVrmaInput): Promise<BvhToVrmaOutput> {
  installNodeFileReader();
  const loader = new BVHLoader();
  const bvhText = input.bvh.toString("utf8");
  const parsed = loader.parse(bvhText);
  const arrayBuffer = await convertBVHToVRMAnimation(parsed, { scale: 0.01 });
  return {
    vrma: Buffer.from(arrayBuffer),
    specVersion: VRMA_SPEC_VERSION,
    converterVersion: CONVERTER_VERSION
  };
}
