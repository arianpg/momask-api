# Momask API

Text-to-motion API stack for generating BVH with MoMask and optionally converting BVH to VRMA.

## Projects

This repository has two runtime projects.

| Path | Runtime | Role |
| --- | --- | --- |
| `services/momask-api` | Python/FastAPI | Internal BVH generation API. |
| `services/momask-wrapper` | Node.js | Public API. Selects `bvh` or `vrma` output and calls `momask-api`. |

Only `momask-wrapper` should be exposed outside Docker Compose.

## Run With Docker Compose

Prepare a local HumanML3D model zip directory, then run:

```sh
MOMASK_MODEL_INPUT_DIR=/path/to/model-dir docker compose up --build
```

The directory must contain `humanml3d_models.zip`, unless `cache/models/` inside the `momask-cache` volume already contains validated model files.

The public API is:

```text
http://localhost:8002
```

Example:

```sh
curl -X POST http://localhost:8002/generate \
  -H "Content-Type: application/json" \
  -o output.vrma \
  -d '{
    "prompt": "a person walks forward and waves their right hand",
    "duration_ms": 4000,
    "output_type": "vrma",
    "seed": 1234,
    "foot_ik": true
  }'
```

Use `"output_type": "bvh"` or omit `output_type` to receive BVH.

## Model Zip

This repository does not redistribute MoMask model weights. Obtain the
HumanML3D pretrained model archive by following the "Get You Ready" section of
[momask-codes](https://github.com/EricGuo5513/momask-codes).

The API expects the archive filename to be:

```text
humanml3d_models.zip
```

For Docker Compose, place the zip in a local directory and pass that directory
with `MOMASK_MODEL_INPUT_DIR`:

```text
/path/to/model-dir/
└── humanml3d_models.zip
```

```sh
MOMASK_MODEL_INPUT_DIR=/path/to/model-dir docker compose up --build
```

On first startup, `momask-api` verifies and extracts the zip into the Docker
volume mounted at `/app/cache`. Subsequent startups can reuse the extracted
files from the `momask-cache` volume even if the zip is not re-extracted.

For local development without Docker Compose, pass the zip path directly:

```sh
cd services/momask-api
MOMASK_MODEL_ZIP_PATH=/path/to/model-dir/humanml3d_models.zip uv run uvicorn momask_api.main:app --host 0.0.0.0 --port 8000
```

## Public API

Only `momask-wrapper` is intended to be public. It forwards generation requests
to the internal Python service and optionally converts the generated BVH to
VRMA.

### `POST /generate`

Generates a motion file from an English text prompt.

`Content-Type: application/json`

```json
{
  "prompt": "A person is running on a treadmill.",
  "duration_ms": 5000,
  "output_type": "vrma",
  "seed": 10107,
  "random_seed": false,
  "foot_ik": true,
  "time_steps": 18,
  "cond_scale": 4.0,
  "temperature": 1.0,
  "topkr": 0.9,
  "gumbel_sample": false,
  "residual_temperature": 1.0,
  "residual_cond_scale": 5.0
}
```

| Field | Type | Required | Default | Description |
| --- | --- | --- | --- | --- |
| `prompt` | string | yes | - | English motion prompt. Leading and trailing whitespace is trimmed. Newlines are allowed. |
| `duration_ms` | number | yes | - | Requested duration. It is rounded to MoMask's 20fps, 4-frame unit. |
| `output_type` | string | no | `bvh` | `bvh` or `vrma`. |
| `seed` | integer | no | `10107` | Seed used when `random_seed` is `false`. Valid range: `0` to `4294967295`. |
| `random_seed` | boolean | no | `false` | Generates a per-request seed and ignores `seed`. |
| `foot_ik` | boolean | no | `true` | Applies MoMask foot IK / foot sliding reduction before BVH export. |
| `time_steps` | integer | no | `18` | MaskTransformer generation steps. Range: `1` to `100`. |
| `cond_scale` | number | no | `4.0` | MaskTransformer guidance scale. Range: `0.0` to `20.0`. |
| `temperature` | number | no | `1.0` | MaskTransformer sampling temperature. Range: `0.01` to `10.0`. |
| `topkr` | number | no | `0.9` | Top-k ratio threshold. Range: `0.0` to `0.99`. |
| `gumbel_sample` | boolean | no | `false` | Enables gumbel sampling in MaskTransformer. |
| `residual_temperature` | number | no | `1.0` | ResidualTransformer sampling temperature. Range: `0.01` to `10.0`. |
| `residual_cond_scale` | number | no | `5.0` | ResidualTransformer guidance scale. Range: `0.0` to `20.0`. |

Unknown fields are rejected. `NaN`, `Infinity`, non-number values for numeric
fields, and invalid JSON are rejected. `prompt` must be 1 to 512 characters
after trimming. The request body limit is 64KiB.

`duration_ms` is rounded instead of rejected. Values below the minimum,
including negative values, round to the minimum. Values above the maximum round
to the maximum.

```text
requested_frames = floor((duration_ms + 25) / 50)
rounded_frames = floor((requested_frames + 2) / 4) * 4
frames = min(196, max(4, rounded_frames))
actual_duration_ms = frames * 50
```

Examples:

| `duration_ms` | Frames | Actual duration |
| ---: | ---: | ---: |
| `1` | 4 | 200ms |
| `300` | 8 | 400ms |
| `1000` | 20 | 1000ms |
| `1234` | 24 | 1200ms |
| `10000` | 196 | 9800ms |

Successful responses return the generated binary body.

| `output_type` | HTTP status | `Content-Type` | `Content-Disposition` |
| --- | --- | --- | --- |
| `bvh` | `200` | `application/octet-stream` | `attachment; filename="motion.bvh"` |
| `vrma` | `200` | `application/octet-stream` | `attachment; filename="motion.vrma"` |

Successful responses include these headers:

| Header | Description |
| --- | --- |
| `Content-Length` | Response body size. |
| `Cache-Control` | Always `no-store`. |
| `X-Request-Id` | Accepted or generated request id. |
| `X-Momask-Output-Type` | `bvh` or `vrma`. |
| `X-Momask-Frames` | Rounded frame count. |
| `X-Momask-Duration-Ms` | Rounded actual duration. |
| `X-Momask-Requested-Duration-Ms` | Original requested duration. |
| `X-Momask-Seed` | Actual seed used by MoMask. |
| `X-Momask-Foot-Ik` | `true` or `false`. |
| `X-Momask-Device` | Device used by `momask-api`. |
| `X-Momask-Internal-Output-Type` | Internal output from `momask-api`; currently `bvh`. |
| `X-VRMA-Converter` | VRMA converter name/version. Present for `vrma`. |
| `X-VRMA-Spec-Version` | VRMA spec version. Present for `vrma`. |

### `GET /health`

Returns wrapper process liveness. It does not require the internal MoMask model
to be ready.

```json
{
  "status": "ok"
}
```

### `GET /ready`

Returns public API readiness. It returns `200` only when the wrapper, VRMA
converter, and internal `momask-api` are ready.

```json
{
  "status": "ready",
  "momask_api": "ready",
  "converter": "ready"
}
```

When not ready, it returns `503`.

## Errors

Errors use a JSON envelope.

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "request_id": "01J00000000000000000000000",
    "details": [
      {
        "field": "prompt",
        "message": "prompt must not be empty after trimming."
      }
    ]
  }
}
```

`details` is always an array. The wrapper accepts `X-Request-Id` if it is 128
characters or less and contains no control characters. Otherwise, it generates a
request id and returns it in both success headers and error bodies.

| HTTP status | Code | Description |
| --- | --- | --- |
| `400` | `validation_error` | Invalid schema, unknown field, invalid type, or invalid range. |
| `400` | `json_parse_error` | Request body is not valid JSON. |
| `408` | `generation_timeout` | Internal BVH generation timed out. |
| `408` | `conversion_timeout` | BVH to VRMA conversion timed out. |
| `413` | `request_body_too_large` | Request body exceeds the configured limit. |
| `415` | `unsupported_media_type` | `Content-Type` is not `application/json`. |
| `422` | `conversion_failed` | BVH to VRMA conversion failed. |
| `429` | `concurrent_generation_limit` | Another generation request is already running. |
| `500` | `internal_error` | Unexpected server error. |
| `502` | `upstream_error` | Internal `momask-api` returned an error. |
| `502` | `upstream_invalid_response` | Internal `momask-api` returned an invalid success response. |
| `503` | `upstream_unavailable` | Internal `momask-api` is unavailable. |
| `503` | `not_ready` | Public API is not ready. |

## Runtime Behavior

Generation and conversion are serialized. Only one `POST /generate` request is
processed at a time. Additional concurrent generation requests receive
`429 concurrent_generation_limit`.

Temporary files are created under `/tmp/momask-api/<request-id>/` and
`/tmp/momask-wrapper/<request-id>/` as needed. They are deleted after success,
failure, timeout, or client disconnect.

The internal BVH output follows MoMask's reference implementation:

- 20fps, `Frame Time: 0.05`.
- Maximum 196 frames.
- 4-frame generation unit.
- Rotation order and skeleton are inherited from MoMask's `template.bvh`.
- `foot_ik=true` returns the IK / foot sliding reduction variant.
- `foot_ik=false` returns the non-IK variant.

VRMA conversion is implemented in the Node.js wrapper from bvh2vrma-derived
logic. Unsupported BVH or conversion failure returns `422 conversion_failed`.

## Configuration

### Docker Compose

| Env | Default | Description |
| --- | --- | --- |
| `MOMASK_MODEL_INPUT_DIR` | `./model-input` | Host directory mounted read-only at `/model-input`. |
| `MOMASK_WRAPPER_PORT` | `8002` | Host port for the public wrapper API. |
| `MOMASK_DEVICE` | `cpu` | `cpu`, `cuda`, or `cuda:0`. `cuda` is treated as `cuda:0`. |
| `WRAPPER_TOTAL_TIMEOUT_SEC` | `180` | End-to-end wrapper timeout. |
| `WRAPPER_MOMASK_TIMEOUT_SEC` | `120` | Timeout for calling internal `momask-api`. |
| `WRAPPER_CONVERSION_TIMEOUT_SEC` | `60` | Timeout for BVH to VRMA conversion. |

### Internal `momask-api`

| Env | Default | Description |
| --- | --- | --- |
| `MOMASK_MODEL_ZIP_PATH` | unset | Local `humanml3d_models.zip` path used when model files are not installed. |
| `MOMASK_DEVICE` | `cpu` | `cpu`, `cuda`, or `cuda:0`. Falls back to CPU if CUDA is requested but unavailable. |
| `MOMASK_LOG_LEVEL` | `INFO` | Python service log level. |
| `MOMASK_GENERATION_TIMEOUT_SEC` | `120` | MoMask generation and BVH conversion timeout. Model install and CLIP cache setup are excluded. |
| `MOMASK_MODEL_LOCK_TIMEOUT_SEC` | `600` | Maximum wait time for model install lock. |
| `MOMASK_MODEL_LOCK_STALE_SEC` | `3600` | Age after which an install lock can be treated as stale. |
| `MOMASK_DEFAULT_SEED` | `10107` | Default seed. |
| `MOMASK_TIME_STEPS` | `18` | Default `time_steps`. |
| `MOMASK_COND_SCALE` | `4.0` | Default `cond_scale`. |
| `MOMASK_TEMPERATURE` | `1.0` | Default `temperature`. |
| `MOMASK_TOPKR` | `0.9` | Default `topkr`. |
| `MOMASK_GUMBEL_SAMPLE` | `false` | Default `gumbel_sample`. |
| `MOMASK_RESIDUAL_TEMPERATURE` | `1.0` | Default `residual_temperature`. |
| `MOMASK_RESIDUAL_COND_SCALE` | `5.0` | Default `residual_cond_scale`. |

### Public `momask-wrapper`

| Env | Default | Description |
| --- | --- | --- |
| `MOMASK_API_BASE_URL` | required | Internal API base URL, for example `http://momask-api:8000`. |
| `WRAPPER_HOST` | `0.0.0.0` | Wrapper bind host. |
| `WRAPPER_PORT` | `8000` | Wrapper bind port inside the container. |
| `WRAPPER_LOG_LEVEL` | `info` | Wrapper log level. |
| `WRAPPER_REQUEST_BODY_LIMIT_BYTES` | `65536` | Request body limit. |
| `WRAPPER_TOTAL_TIMEOUT_SEC` | `180` | End-to-end wrapper timeout. |
| `WRAPPER_MOMASK_TIMEOUT_SEC` | `120` | Internal `momask-api` call timeout. |
| `WRAPPER_CONVERSION_TIMEOUT_SEC` | `60` | VRMA conversion timeout. |
| `WRAPPER_TMP_ROOT` | `/tmp/momask-wrapper` | Wrapper temporary file root. |

## Model Management

The API uses the HumanML3D MoMask pretrained model fixed to the reference
configuration:

| Component | Value |
| --- | --- |
| dataset | `t2m` |
| masked transformer | `t2m_nlayer8_nhead6_ld384_ff1024_cdp0.1_rvq6ns` |
| residual transformer | `tres_nlayer8_ld384_ff1024_rvq6ns_cdp0.2_sw` |
| VQ model | `rvq_nq6_dc512_nc512_noshare_qdp0.2` |
| length estimator | `length_estimator` |
| CLIP model | `ViT-B/32` |

Model files are installed under `cache/models/checkpoints/t2m/` inside
`services/momask-api` or the Docker `/app/cache` volume. CLIP weights are cached
under `cache/clip/`.

The API does not download MoMask model zips from the network. If required model
files are missing, startup extracts the local zip specified by
`MOMASK_MODEL_ZIP_PATH`, validates required files and sizes, and then loads the
models eagerly. Extraction/validation is retried up to three times. If model
installation, CLIP cache preparation, or eager model loading fails, the internal
API exits with a non-zero status.

Required model files under `cache/models/checkpoints/t2m/`:

| Path | Expected size |
| --- | ---: |
| `length_estimator/model/finest.tar` | 1745581 |
| `rvq_nq6_dc512_nc512_noshare_qdp0.2/opt.txt` | 687 |
| `rvq_nq6_dc512_nc512_noshare_qdp0.2/meta/mean.npy` | 2232 |
| `rvq_nq6_dc512_nc512_noshare_qdp0.2/meta/std.npy` | 2232 |
| `rvq_nq6_dc512_nc512_noshare_qdp0.2/model/net_best_fid.tar` | 84070519 |
| `t2m_nlayer8_nhead6_ld384_ff1024_cdp0.1_rvq6ns/opt.txt` | 576 |
| `t2m_nlayer8_nhead6_ld384_ff1024_cdp0.1_rvq6ns/model/latest.tar` | 55933307 |
| `tres_nlayer8_ld384_ff1024_rvq6ns_cdp0.2_sw/opt.txt` | 601 |
| `tres_nlayer8_ld384_ff1024_rvq6ns_cdp0.2_sw/model/net_best_fid.tar` | 61196511 |

Model installation uses `cache/models/.install.lock` to avoid concurrent
extraction in multiple processes. The lock is local-host oriented and is not a
distributed lock for multi-host shared filesystems.

## Security

The initial implementation has no authentication and no CORS support. Do not
expose it directly to an untrusted network without an external reverse proxy or
gateway that provides authentication, TLS, rate limiting, request size limits,
and any required CORS policy.

Logs include request ids, durations, output type, status, device, and error
codes. Full prompts are not logged at info level.

## Local Development

Run the internal Python API:

```sh
cd services/momask-api
MOMASK_MODEL_ZIP_PATH=/path/to/humanml3d_models.zip uv run uvicorn momask_api.main:app --host 0.0.0.0 --port 8000
```

Run the Node wrapper:

```sh
cd services/momask-wrapper
npm install
MOMASK_API_BASE_URL=http://localhost:8000 npm run dev
```

## Tests

Python:

```sh
cd services/momask-api
uv run --extra dev pytest
```

Node:

```sh
cd services/momask-wrapper
npm test
```

## License Notes

MoMask and OpenAI CLIP code are MIT licensed. Pretrained MoMask weights are not redistributed in this repository and are not downloaded by the API. Provide a local model zip with `MOMASK_MODEL_ZIP_PATH` when the model files are not already installed under `cache/models/`.

See `THIRD_PARTY_NOTICES.md` for third-party notices.
