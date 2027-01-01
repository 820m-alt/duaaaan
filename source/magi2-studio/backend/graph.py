"""Build only known ComfyUI nodes. Generated graph follows Colnb83's Apache-2.0 examples."""

from __future__ import annotations

import json
import secrets
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

SIZES = {"draft": (480, 272), "standard": (896, 512), "refine": (896, 512)}
STAGES = {
    "1": "加载 NVFP4 模型",
    "2": "编码提示词",
    "3": "编码反向提示词",
    "4": "准备音画潜变量",
    "5": "准备双引导",
    "6": "计算采样计划",
    "7": "准备采样器",
    "8": "初始化随机噪声",
    "9": "联合采样",
    "10": "加载视频 VAE",
    "11": "解码画面",
    "12": "解码声音",
    "13": "封装音画",
    "14": "写入 MP4",
    "15": "加载精修模型",
    "16": "调整时空分辨率",
    "17": "准备精修引导",
    "18": "计算精修计划",
    "19": "准备精修噪声",
    "20": "精修采样",
    "21": "读取首帧",
    "22": "释放基础模型",
    "23": "准备分层加载",
    "24": "显存管理",
    "51": "检查潜变量与编码器",
    "52": "生成自检片段",
}


class Story(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    beats: list[str] = Field(min_length=3, max_length=3)
    ambience: str = Field("", max_length=320)

    @model_validator(mode="after")
    def limits(self):
        if any(not item.strip() or len(item) > 320 for item in self.beats):
            raise ValueError("分镜每段需要 1 至 320 个字符")
        return self

    def render(self, prompt, seconds):
        t = [0, seconds * 0.3, seconds * 0.7, seconds]
        payload = {
            "global_layer": {
                "context": "A single continuous shot.",
                "description": prompt,
                "audio_baseline": {"ambience": self.ambience},
            },
            "dynamic_layer": {
                "timeline_segments": [
                    {
                        "segment_basic_info": {
                            "timestamp_range": f"{t[i]:.2f}s–{t[i + 1]:.2f}s",
                            "segment_description": text,
                        }
                    }
                    for i, text in enumerate(self.beats)
                ]
            },
        }
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    prompt: str = Field(min_length=1, max_length=5000)
    image: str | None = Field(None, pattern=r"^(?:[a-f0-9]{32}|snowline|boat|tea)\.png$")
    preset: Literal["draft", "standard", "refine"] = "draft"
    aspect: Literal["wide", "tall"] = "wide"
    steps: int | None = Field(None, ge=1, le=120, strict=True)
    seed: int | None = Field(None, ge=0, le=9007199254740991, strict=True)
    name: str = Field("", max_length=60)
    guidance_video: float = Field(5, ge=0, le=15)
    guidance_audio: float = Field(7, ge=0, le=15)
    story: Story | None = None
    negative: str = Field("", max_length=2000)
    encoder: Literal["gpu", "cpu"] = "gpu"
    seconds: float = Field(10, ge=1, le=10, multiple_of=0.5)

    _auto_steps: bool = PrivateAttr(default=False)
    _auto_seed: bool = PrivateAttr(default=False)

    @property
    def auto_seed(self):
        return self._auto_seed

    @model_validator(mode="after")
    def apply_defaults(self):
        if self.seed is None:
            self._auto_seed = True
            self.seed = secrets.randbits(42)
        if self.steps is None:
            self._auto_steps = True
            self.steps = 8 if self.preset == "draft" else 100
        return self

    def base_size(self):
        size = SIZES[self.preset]
        return size if self.aspect == "wide" else size[::-1]

    def size(self):
        if self.preset != "refine":
            return self.base_size()
        return (1920, 1088) if self.aspect == "wide" else (1088, 1920)


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: Job


class Batch(Submission):
    copies: int = Field(1, ge=1, le=4, strict=True)

    def entries(self):
        base = self.request.seed
        if base + self.copies - 1 > 9007199254740991:
            raise ValueError("批量种子超出安全整数范围")
        for index in range(self.copies):
            name = self.request.name
            if self.copies > 1:
                name = (name or self.request.prompt)[:48] + f" · {index + 1}/{self.copies}"
            yield self.request.model_copy(update={"name": name, "seed": base + index})


def node(kind, /, **inputs):
    return {"class_type": kind, "inputs": inputs}


def graph(job: Job, task_id: str, edition: str = "pro") -> dict:
    if edition == "int8":
        from .int8_graph import graph as build_int8

        return build_int8(job, task_id)
    if edition == "pro" and job.seconds != 10:
        raise ValueError("此版本的片长固定为 10 秒")
    w, h = job.base_size()
    # These are inputs to the encoder, not an arbitrary path supplied by the caller.
    source = dict(
        ckpt_root="",
        text_encoder_device="gpu (low RAM)" if job.encoder == "gpu" else "cpu",
    )
    g = {
        "1": node(
            "UNETLoader",
            unet_name="magi2_preview_nvfp4_comfy.safetensors",
            weight_dtype="default",
        ),
        "2": node(
            "MAGI2TextEncode",
            text=job.story.render(job.prompt, job.seconds) if job.story else job.prompt,
            kind="prompt",
            **source,
        ),
        "3": node(
            "MAGI2TextEncode",
            text=job.negative,
            kind="prompt" if job.negative else "default negative prompt",
            **source,
        ),
        "4": node("EmptyMAGI2Latent", width=w, height=h, batch_size=1),
        "5": node(
            "MAGI2Guider",
            model=["1", 0],
            positive=["2", 0],
            negative=["3", 0],
            video_cfg=job.guidance_video,
            audio_cfg=job.guidance_audio,
            cfg_rescale=0.0,
        ),
        "6": node("MAGI2Sigmas", steps=job.steps, shift=7.0),
        "7": node("MAGI2SamplerUniPC"),
        "8": node("RandomNoise", noise_seed=job.seed),
        "9": node(
            "SamplerCustomAdvanced",
            noise=["8", 0],
            guider=["5", 0],
            sampler=["7", 0],
            sigmas=["6", 0],
            latent_image=["4", 0],
        ),
        "10": node("VAELoader", vae_name="Wan2.2_VAE.pth"),
        "11": node("VAEDecode", samples=["9", 0], vae=["10", 0]),
        "12": node("MAGI2AudioDecode", samples=["9", 0], ckpt_root=""),
        "13": node("CreateVideo", images=["11", 0], audio=["12", 0], fps=["4", 1], codec="none"),
        "14": node(
            "SaveVideo",
            video=["13", 0],
            filename_prefix=f"Studio/{task_id}",
            format="mp4",
            **{"format.codec": "auto"},
        ),
    }
    if job.image:
        g["21"] = node("LoadImage", image=job.image)
        g["2"]["inputs"].update(image=["21", 0], vae=["10", 0], width=w, height=h)
    if job.preset == "refine":
        fw, fh = job.size()
        g.update(
            {
                "15": node(
                    "UNETLoader",
                    unet_name="magi2_refiner.safetensors",
                    weight_dtype="default",
                ),
                "16": node(
                    "MAGI2RefinerLatent",
                    samples=["9", 0],
                    width=fw,
                    height=fh,
                    seed=job.seed,
                    noise_level=220,
                ),
                "17": node(
                    "CFGGuider",
                    model=["15", 0],
                    positive=["2", 0],
                    negative=["3", 0],
                    cfg=2.0,
                ),
                "18": node("MAGI2Sigmas", steps=5, shift=7.0),
                "19": node("DisableNoise"),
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
        g["11"]["inputs"]["samples"] = ["20", 0]
        g["13"]["inputs"]["fps"] = ["16", 1]
    if edition in ("lite", "stream", "fitq","24g"):
        from .lite import adapt

        adapt(g, job)
        if edition=="24g":
            from tools.studio_nd24_route import OPTIONS, NAME
            if job.steps not in OPTIONS:
                raise ValueError("24GB 双模式请选择蒸馏 8 次，或原始 16、32、50、100 步")
            g["5"]=node(NAME,model=["1",0],positive=["2",0],negative=["3",0],mode=OPTIONS[job.steps],
                original_video_cfg=job.guidance_video,original_audio_cfg=job.guidance_audio)
            g["9"]["inputs"].update(guider=["5",0],sampler=["5",1],sigmas=["5",2])
            del g["6"]
            if job.preset!="refine":
                del g["7"]
        if edition == "fitq":
            from .compact import adapt as compact_adapt

            compact_adapt(g, job)
        if edition == "stream":
            from .stream import adapt as stream_adapt

            stream_adapt(g, job)
    elif edition != "pro":
        raise ValueError("未知的镜像版本")
    return g


def probe_graph(task_id: str, edition="pro"):
    """A short synthetic color chart for testing AV mux and job history, no model result."""
    if edition == "int8":
        from .int8_graph import probe_graph as build_int8_probe

        return build_int8_probe(task_id)
    return {
        "4": node(
            "EmptyMAGI2Latent",
            width=480,
            height=272,
            batch_size=1,
            **({"seconds": 10.0} if edition in ("lite", "stream", "fitq","24g") else {}),
        ),
        "51": node("StudioAVProbe", latent=["4", 0]),
        "52": node("CreateVideo", images=["51", 0], audio=["51", 1], fps=12.5, codec="none"),
        "14": node(
            "SaveVideo",
            video=["52", 0],
            filename_prefix=f"Studio/{task_id}",
            format="mp4",
            **{"format.codec": "auto"},
        ),
    }
