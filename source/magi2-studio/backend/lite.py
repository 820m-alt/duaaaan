"""ComfyUI graph differences for the layer-streaming edition (installed separately)."""


def adapt(g, job):
    g["5"]["inputs"]["verbose"] = False
    for k in ("2", "3"):
        inputs = g[k]["inputs"]
        del inputs["ckpt_root"], inputs["text_encoder_device"]
        inputs["text_encoder"] = "text_encoders/qwen3.5-27b-magi2-preview-nvfp4.safetensors"
    g["4"]["inputs"]["seconds"] = job.seconds
    g["10"]["inputs"]["vae_name"] = "wan2.2_vae.safetensors"
    g["12"]["inputs"] = {
        "samples": ["9", 0],
        "audio_vae": "vae/stable-audio-open-1_magi2-preview_audio_vae.safetensors",
    }
    if job.preset == "refine":
        g["18"]["inputs"]["shift"] = 5.0
        g["22"] = {
            "class_type": "MAGI2UnloadModel",
            "inputs": {"anything": ["9", 0], "free_ram": True, "verbose": False},
        }
        g["12"]["inputs"]["samples"] = ["22", 0]
        g["16"]["inputs"]["samples"] = ["22", 0]
