from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .config import Settings
from .duration import duration_to_frames
from .model_files import checkpoints_t2m_dir, ensure_model_files
from .paths import add_vendor_to_path, working_directory
from .schemas import GenerateRequest


DATASET_NAME = "t2m"
MASKED_TRANSFORMER_NAME = "t2m_nlayer8_nhead6_ld384_ff1024_cdp0.1_rvq6ns"
RESIDUAL_TRANSFORMER_NAME = "tres_nlayer8_ld384_ff1024_rvq6ns_cdp0.2_sw"
VQ_NAME = "rvq_nq6_dc512_nc512_noshare_qdp0.2"


@dataclass(frozen=True)
class GenerationResult:
    path: Path
    frames: int
    duration_ms: int
    seed: int
    foot_ik: bool
    device: str


class MomaskService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.device = None
        self.vq_model = None
        self.res_model = None
        self.t2m_transformer = None
        self.length_estimator = None
        self.mean = None
        self.std = None
        self.loaded = False
        self.actual_device = settings.device

    def startup(self) -> None:
        add_vendor_to_path(self.settings.vendor_momask_dir)
        ensure_model_files(self.settings)
        with working_directory(self.settings.vendor_momask_dir):
            self._load_models()
        self.loaded = True

    def _load_models(self) -> None:
        import torch
        import clip
        from gen_t2m import load_len_estimator, load_res_model, load_trans_model, load_vq_model
        from utils.get_opt import get_opt

        self._patch_clip_cache(clip)
        self.device = self._select_device(torch)
        checkpoints_dir = checkpoints_t2m_dir(self.settings)
        root_dir = checkpoints_dir / MASKED_TRANSFORMER_NAME

        model_opt = get_opt(str(root_dir / "opt.txt"), device=self.device)
        self._normalize_opt(model_opt, checkpoints_dir, MASKED_TRANSFORMER_NAME)

        vq_opt = get_opt(str(checkpoints_dir / VQ_NAME / "opt.txt"), device=self.device)
        self._normalize_opt(vq_opt, checkpoints_dir, VQ_NAME)
        vq_opt.dim_pose = 263

        res_opt = get_opt(str(checkpoints_dir / RESIDUAL_TRANSFORMER_NAME / "opt.txt"), device=self.device)
        self._normalize_opt(res_opt, checkpoints_dir, RESIDUAL_TRANSFORMER_NAME)

        vq_model, vq_opt = load_vq_model(vq_opt)
        model_opt.num_tokens = vq_opt.nb_code
        model_opt.num_quantizers = vq_opt.num_quantizers
        model_opt.code_dim = vq_opt.code_dim

        res_model = load_res_model(res_opt, vq_opt, _OptDevice(self.device))
        t2m_transformer = load_trans_model(model_opt, _OptName(MASKED_TRANSFORMER_NAME, self.device), "latest.tar")
        length_estimator = load_len_estimator(model_opt)

        for model in (vq_model, res_model, t2m_transformer, length_estimator):
            model.eval()
            model.to(self.device)

        self.vq_model = vq_model
        self.res_model = res_model
        self.t2m_transformer = t2m_transformer
        self.length_estimator = length_estimator
        self.mean = np.load(checkpoints_dir / VQ_NAME / "meta" / "mean.npy")
        self.std = np.load(checkpoints_dir / VQ_NAME / "meta" / "std.npy")

    def _patch_clip_cache(self, clip_module) -> None:
        cache_dir = self.settings.cache_dir / "clip"
        cache_dir.mkdir(parents=True, exist_ok=True)
        original_load = clip_module.load

        def cached_load(name, device="cpu", jit=False, download_root=None):
            return original_load(name, device=device, jit=jit, download_root=str(cache_dir))

        clip_module.load = cached_load
        last_error: Exception | None = None
        for _attempt in range(3):
            try:
                original_load("ViT-B/32", device="cpu", jit=False, download_root=str(cache_dir))
                return
            except Exception as exc:
                last_error = exc
        raise RuntimeError(f"Failed to download or load CLIP weights: {last_error}")

    def _select_device(self, torch):
        requested = self.settings.device
        if requested == "cuda":
            requested = "cuda:0"
        if requested.startswith("cuda") and not torch.cuda.is_available():
            requested = "cpu"
        self.actual_device = requested
        return torch.device(requested)

    def _normalize_opt(self, opt, checkpoints_dir: Path, name: str) -> None:
        opt.checkpoints_dir = str(checkpoints_dir.parent)
        opt.dataset_name = DATASET_NAME
        opt.name = name
        opt.save_root = str(checkpoints_dir / name)
        opt.model_dir = str(checkpoints_dir / name / "model")
        opt.meta_dir = str(checkpoints_dir / name / "meta")

    def generate(self, request: GenerateRequest, output_dir: Path, seed: int) -> GenerationResult:
        if not self.loaded:
            raise RuntimeError("MoMask models are not loaded.")
        import torch
        from torch.distributions.categorical import Categorical
        import torch.nn.functional as F
        from utils.fixseed import fixseed
        from utils.motion_process import recover_from_ric
        from visualization.joints2bvh import Joint2BVHConvertor

        frames, actual_duration_ms = duration_to_frames(request.duration_ms)
        params = self._resolve_generation_params(request)
        fixseed(seed)

        captions = [request.prompt]
        token_lens = torch.LongTensor([frames]).to(self.device).long() // 4
        m_length = token_lens * 4

        with torch.no_grad():
            mids = self.t2m_transformer.generate(
                captions,
                token_lens,
                timesteps=params["time_steps"],
                cond_scale=params["cond_scale"],
                temperature=params["temperature"],
                topk_filter_thres=params["topkr"],
                gsample=params["gumbel_sample"],
            )
            mids = self.res_model.generate(
                mids,
                captions,
                token_lens,
                temperature=params["residual_temperature"],
                cond_scale=params["residual_cond_scale"],
            )
            pred_motions = self.vq_model.forward_decoder(mids).detach().cpu().numpy()
            data = pred_motions * self.std + self.mean

        joint_data = data[0][: int(m_length[0].item())]
        joint = recover_from_ric(torch.from_numpy(joint_data).float(), 22).numpy()
        bvh_path = output_dir / "motion.bvh"
        with working_directory(self.settings.vendor_momask_dir):
            converter = Joint2BVHConvertor()
            converter.convert(joint, filename=str(bvh_path), iterations=100, foot_ik=request.foot_ik)
        return GenerationResult(
            path=bvh_path,
            frames=frames,
            duration_ms=actual_duration_ms,
            seed=seed,
            foot_ik=request.foot_ik,
            device=self.actual_device,
        )

    def _resolve_generation_params(self, request: GenerateRequest) -> dict[str, object]:
        return {
            "time_steps": request.time_steps if request.time_steps is not None else self.settings.time_steps,
            "cond_scale": request.cond_scale if request.cond_scale is not None else self.settings.cond_scale,
            "temperature": request.temperature if request.temperature is not None else self.settings.temperature,
            "topkr": request.topkr if request.topkr is not None else self.settings.topkr,
            "gumbel_sample": request.gumbel_sample if request.gumbel_sample is not None else self.settings.gumbel_sample,
            "residual_temperature": (
                request.residual_temperature
                if request.residual_temperature is not None
                else self.settings.residual_temperature
            ),
            "residual_cond_scale": (
                request.residual_cond_scale
                if request.residual_cond_scale is not None
                else self.settings.residual_cond_scale
            ),
        }


@dataclass
class _OptDevice:
    device: object


@dataclass
class _OptName:
    name: str
    device: object
