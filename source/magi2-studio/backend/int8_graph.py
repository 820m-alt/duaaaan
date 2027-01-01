"""MAGI-2 Preview INT8 ConvRot adapter for a validated Studio Job.
No torch, ComfyUI or HTTP imports. Node 9/20/14 retain Studio's progress/output IDs.
Based on the HiddenSwitch ComfyUI 0.50.0.4 graph format (GPL-3.0-or-later).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .graph import Job

MAIN = "magi2_preview_int8_convrot.safetensors.index.json"
TEXT = "qwen3.5_27b_int8_convrot.safetensors"
TURBO = "magi2_turbo_vae.safetensors"
AUDIO = "stable-audio-open-1.0.safetensors"
REFERENCE = "magi2_wan2.2_vae_fp32.safetensors"
REFINER = "magi2_refiner_int8_convrot.safetensors"
DEFAULT_NEGATIVE = "subtitles, watermark, static frames, distorted objects, heavy blur, camera shake, audio clipping, electronic buzz, music"
STAGES = {
    "1": "加载 INT8 分片索引",
    "2": "编码描述与画面条件",
    "3": "编码反向描述",
    "4": "创建音画潜变量",
    "5": "准备双引导",
    "6": "预览采样计划",
    "7": "选择 UniPC Flow",
    "8": "初始化噪声",
    "9": "联合采样",
    "10": "加载 Turbo 视频解码器",
    "11": "解码画面",
    "12": "解码音轨",
    "13": "音画合成",
    "14": "写入 MP4",
    "15": "加载 INT8 精修模型",
    "16": "调整精修尺寸",
    "17": "准备精修引导",
    "18": "精修采样计划",
    "19": "初始化精修噪声",
    "20": "精修采样",
    "21": "读取首帧",
    "25": "加载 Qwen INT8",
    "26": "加载音频检查点",
    "27": "加载首帧编码器",
    "51": "核验潜变量并生成色条",
    "52": "封装自检片段",
}
REQUIRED_NODES = (
    "StudioAVProbe",
    "EmptyMagi2Latent",
    "Magi2ImageToVideo",
    "Magi2RefinerLatent",
    "LTXVDualCFGGuider",
)


def node(kind, /, **values):
    return {"class_type": kind, "inputs": values}


def _save(source: str, task_id: str) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", task_id):
        raise ValueError("任务编号只能含字母、数字、下划线和短横线")
    return node(
        "SaveVideo",
        video=[source, 0],
        filename_prefix="Studio/" + task_id,
        format="mp4",
        codec="auto",
        **{"format.codec": "auto"},
    )


def _compose(video: str, audio: str, fps: float, channel=0) -> dict:
    return node(
        "CreateVideo",
        images=[video, 0],
        audio=[audio, channel],
        fps=fps,
        bit_depth="auto",
        color_space="sRGB",
        chroma_subsampling="auto",
        codec="none",
    )


def required_paths(job: Job) -> tuple[str, ...]:
    """Manifest paths required by this job, including the three preview shards."""
    files = [
        "diffusion_models/" + MAIN,
        *[
            f"diffusion_models/magi2_preview_int8_convrot-{part:05d}-of-00003.safetensors"
            for part in range(1, 4)
        ],
        "text_encoders/" + TEXT,
        "vae/" + TURBO,
        "checkpoints/" + AUDIO,
    ]
    if job.image:
        files.append("vae/" + REFERENCE)
    if job.preset == "refine":
        files.append("diffusion_models/" + REFINER)
    return tuple(files)


def timing(seconds: float, refine: bool = False) -> dict:
    """Nominal frame counts from the upstream temporal stride. Actual encoded media wins."""
    count = round(seconds * 25.0)
    latent = (count - 1) // 8 + 1
    final = latent * 2 - 1 if refine else latent
    frames = (final - 1) * 4 + 1
    fps = 25.0 if refine else 12.5
    return {
        "preview_latents": latent,
        "audio_latents": count,
        "video_frames": frames,
        "fps": fps,
        "video_seconds": frames / fps,
        "audio_seconds": count / 25.0,
    }


def graph(job: Job, task_id: str, edition: str = "int8") -> dict:
    """Return the node dictionary only; the worker provides prompt/client_id/prompt_id."""
    if edition != "int8":
        raise ValueError("仅用于独立 INT8 版本")
    width, height = job.base_size()
    prompt = job.story.render(job.prompt, job.seconds) if job.story else job.prompt
    positive = ["2", 0]
    negative = ["2", 1] if job.image else ["3", 0]
    refined = job.preset == "refine"
    g = {
        "1": node("UNETLoader", unet_name=MAIN, weight_dtype="default"),
        "25": node(
            "CLIPLoader",
            clip_name=TEXT,
            type="magi2",
            device="cpu" if job.encoder == "cpu" else "default",
        ),
        "3": node("CLIPTextEncode", text=job.negative or DEFAULT_NEGATIVE, clip=["25", 0]),
        "4": node(
            "EmptyMagi2Latent",
            width=width,
            height=height,
            seconds=float(job.seconds),
            batch_size=1,
        ),
        "5": node(
            "LTXVDualCFGGuider",
            model=["1", 0],
            positive=positive,
            negative=negative,
            video_cfg=float(job.guidance_video),
            audio_cfg=float(job.guidance_audio),
        ),
        "6": node(
            "BasicScheduler",
            model=["1", 0],
            scheduler="flow_unipc",
            steps=int(job.steps),
            denoise=1.0,
        ),
        "7": node("KSamplerSelect", sampler_name="uni_pc_flow"),
        "8": node("RandomNoise", noise_seed=job.seed),
        "9": node(
            "SamplerCustomAdvanced",
            noise=["8", 0],
            guider=["5", 0],
            sampler=["7", 0],
            sigmas=["6", 0],
            latent_image=["4", 0],
        ),
        "10": node("VAELoader", vae_name=TURBO),
        "26": node("CheckpointLoaderSimple", ckpt_name=AUDIO),
        "11": node("VAEDecode", samples=["20" if refined else "9", 0], vae=["10", 0]),
        "12": node("VAEDecodeAudio", samples=["9", 0], vae=["26", 2]),
        "13": _compose("11", "12", 25.0 if refined else 12.5),
        "14": _save("13", task_id),
    }
    if job.image:
        if not re.fullmatch(r"(?:[a-f0-9]{32}|snowline|boat|tea)\.png", job.image):
            raise ValueError("请使用 Studio 已验证的首帧文件名")
        g["21"] = node("LoadImage", image=job.image)
        g["27"] = node("VAELoader", vae_name=REFERENCE)
        g["2"] = node(
            "Magi2ImageToVideo",
            clip=["25", 0],
            prompt=prompt,
            negative=["3", 0],
            vae=["27", 0],
            image=["21", 0],
            width=width,
            height=height,
        )
    else:
        g["2"] = node("CLIPTextEncode", text=prompt, clip=["25", 0])
    if refined:
        fw, fh = job.size()
        g.update(
            {
                "15": node("UNETLoader", unet_name=REFINER, weight_dtype="default"),
                "16": node("Magi2RefinerLatent", samples=["9", 0], width=fw, height=fh),
                "17": node(
                    "CFGGuider",
                    model=["15", 0],
                    positive=positive,
                    negative=negative,
                    cfg=2.0,
                ),
                "18": node(
                    "BasicScheduler",
                    model=["15", 0],
                    scheduler="flow_unipc",
                    steps=5,
                    denoise=1.0,
                ),
                "19": node("RandomNoise", noise_seed=(job.seed + 1) % (2**53)),
                "20": node(
                    "SamplerCustomAdvanced",
                    noise=["19", 0],
                    guider=["17", 0],
                    sampler=["7", 0],
                    sigmas=["18", 0],
                    latent_image=["16", 0],
                ),
            }
        )
    return g


def probe_graph(task_id: str, edition: str = "int8") -> dict:
    """Two-second silent color chart from the existing project-owned probe node."""
    if edition != "int8":
        raise ValueError("仅用于独立 INT8 版本")
    return {
        "4": node("EmptyMagi2Latent", width=480, height=272, batch_size=1, seconds=10.0),
        "51": node("StudioAVProbe", latent=["4", 0]),
        "52": _compose("51", "51", 12.5, 1),
        "14": _save("52", task_id),
    }
