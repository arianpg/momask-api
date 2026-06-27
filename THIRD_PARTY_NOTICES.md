# Third Party Notices

This project includes or depends on third-party software and model artifacts.

## Vendored Code

### MoMask code

Path: `services/momask-api/momask_api/vendor/momask_codes`

Upstream: https://github.com/EricGuo5513/momask-codes

License: MIT License

Copyright (c) 2023 Chuan Guo

The original MIT license text is included at:

`services/momask-api/momask_api/vendor/momask_codes/LICENSE`

### bvh2vrma-derived converter code

Path: `services/momask-wrapper/src/converter`

Upstream: https://github.com/vrm-c/bvh2vrma

License: MIT License

Copyright (c) 2023 VRM Consortium

MIT License text:

```text
MIT License

Copyright (c) 2023 VRM Consortium

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Runtime Dependencies

### OpenAI CLIP

Dependency: `clip @ git+https://github.com/openai/CLIP.git`

License: MIT License

The package is installed as a runtime dependency of `services/momask-api`.
The CLIP weights are cached at runtime under `cache/clip` and are not redistributed by this repository.

### Node.js VRMA dependencies

The wrapper uses packages including `three`, `@pixiv/three-vrm`, and VRMC VRM Animation type packages.
Their license notices are provided by the installed npm packages and should be preserved in distribution artifacts.

## Model Weights

MoMask pretrained model weights are not redistributed in this repository.
The API expects users to provide a local HumanML3D model zip via `MOMASK_MODEL_ZIP_PATH` or Docker Compose model input volume.

## Dataset Notes

This repository does not redistribute HumanML3D or KIT datasets.
Generated motion uses a HumanML3D pretrained MoMask model supplied by the runtime environment.
