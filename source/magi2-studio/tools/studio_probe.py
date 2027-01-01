"""Local ComfyUI integration test. Does not use weights or produce inference samples."""

import torch


class StudioAVProbe:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"latent": ("LATENT",)}}

    RETURN_TYPES = ("IMAGE", "AUDIO")
    FUNCTION = "probe"
    CATEGORY = "Studio / diagnostics"

    def probe(self, latent):
        video, audio = latent["samples"].unbind()
        if tuple(video.shape) != (1, 48, 32, 17, 30) or tuple(audio.shape) != (
            1,
            64,
            250,
        ):
            raise ValueError(f"Unexpected MAGI-2 latent {tuple(video.shape)}, {tuple(audio.shape)}")
        colors = torch.tensor(
            [
                [0.86, 0.86, 0.86],
                [0.86, 0.86, 0.08],
                [0.04, 0.82, 0.82],
                [0.08, 0.80, 0.08],
                [0.78, 0.10, 0.79],
                [0.80, 0.06, 0.09],
                [0.08, 0.08, 0.78],
                [0, 0, 0],
            ]
        )
        bars = colors.repeat_interleave(40, dim=0)[None, None, :, :].expand(25, 180, -1, -1).clone()
        bars[:, 145:, :, :] = 0.065
        for i in range(25):
            bars[i, 154:170, : int(320 * (i + 1) / 25), :] = 0.85
        return bars, {"waveform": torch.zeros([1, 2, 88200]), "sample_rate": 44100}


NODE_CLASS_MAPPINGS = {"StudioAVProbe": StudioAVProbe}
NODE_DISPLAY_NAME_MAPPINGS = {"StudioAVProbe": "Studio · 音画通道自检（色条）"}
