"""Optional two-mode Comfy node for the Studio ND Preview 114B edition.
The named upstream and Studio nodes must already be registered.
"""
from __future__ import annotations

FAST="8-NFE"
BASE="Original 16"
OPTIONS={8:FAST,16:BASE,32:"Original 32",50:"Original 50",100:"Original 100"}
NAME="StudioPreviewRoute24"

def _node(registry,name):
    cls=registry.get(name)
    if cls is None:raise RuntimeError("缺少节点 "+name+"，请使用带 ND 分层和 8-NFE 适配器的独立 Studio 引擎")
    return cls()

def assemble(registry,model,positive,mode,negative=None,video_cfg=5.0,audio_cfg=7.0):
    if mode not in OPTIONS.values():raise ValueError("请选择 8-NFE 或 Original 16")
    if not hasattr(getattr(model.model,"diffusion_model",None),"integer_timesteps"):
        raise ValueError("仅适用于 Preview 114B 基础模型")
    if getattr(model,"patches",{}):
        raise ValueError("请把未合并 LoRA 的原始 Preview 模型直接连接到切换节点")
    # Isolate model options explicitly, including the inactive step cache.
    new=model.clone()
    options=dict(new.model_options)
    transformer=dict(options.get("transformer_options",{}))
    transformer.pop("magi2_step_cache",None)
    options["transformer_options"]=transformer
    new.model_options=options
    if mode==FAST:
        return _node(registry,"StudioPreviewEight").assemble(new,positive)
    if negative is None:raise ValueError("原始采样需要连接反向提示词")
    new.add_object_patch("diffusion_model.integer_timesteps",True)
    guider=_node(registry,"MAGI2Guider").get_guider(new,positive,negative,float(video_cfg),float(audio_cfg),0.0,False)[0]
    sampler=_node(registry,"MAGI2SamplerUniPC").get_sampler()[0]
    sigmas=_node(registry,"MAGI2Sigmas").get_sigmas(int(mode.split()[-1]),7.0)[0]
    return guider,sampler,sigmas

class StudioPreviewRoute24:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required":{
            "model":("MODEL",),
            "positive":("CONDITIONING",),
            "negative":("CONDITIONING",{"lazy":True,"tooltip":"仅在原始采样模式下编码"}),
            "mode":(list(OPTIONS.values()),{"default":FAST}),
            "original_video_cfg":("FLOAT",{"default":5.0,"min":0.0,"max":15.0,"step":0.1}),
            "original_audio_cfg":("FLOAT",{"default":7.0,"min":0.0,"max":15.0,"step":0.1}),
        }}
    RETURN_TYPES=("GUIDER","SAMPLER","SIGMAS")
    RETURN_NAMES=("guider","sampler","sigmas")
    FUNCTION="select"
    CATEGORY="Studio / Preview"
    DESCRIPTION=("8-NFE 使用已校验的蒸馏 LoRA、连续时间和 Euler。Original 使用未合并的原始模型、"
                 "整数时间和 UniPC。下方两个引导参数只作用于原始模式。")
    def check_lazy_status(self,model,positive,mode,negative=None,original_video_cfg=5.0,original_audio_cfg=7.0):
        return ["negative"] if mode!=FAST and negative is None else []
    def select(self,model,positive,mode,negative=None,original_video_cfg=5.0,original_audio_cfg=7.0):
        import nodes
        return assemble(nodes.NODE_CLASS_MAPPINGS,model,positive,mode,negative,original_video_cfg,original_audio_cfg)

NODE_CLASS_MAPPINGS={NAME:StudioPreviewRoute24}
NODE_DISPLAY_NAME_MAPPINGS={NAME:"Preview · 快速 8-NFE / 原始 16 / 32 / 50 / 100 步"}
