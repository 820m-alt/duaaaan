# 同一主体，三种机位

[成片与记录](../../evidence/rtx3090-angles/) · [启动独立 ComfyUI](../magi-comfy/) · [模型文件与接线](../../docs/COMFY.md) · [快剪](../shot-lanes/EDIT.md)

只准备一张 RTX 3090 时，先用包里已生成的三张 PNG 或自己拍的照片。每条视频都能单独执行，先选一条，再决定另外两条要不要生成。无需再下载图片编辑模型。

## 一张照片，四种运镜

在完整仓库根目录运行。需要 Python 3.10+ 标准库。把下面的 PNG 换成本地图片。

```bash
python3 ops/multi-angle/angles.py --images scene.png --subject "雪地里的赤狐" --out my-shots --draft
```

一张图会得到全景、推进、横移、拉远四条独立配方。默认草稿 480×272、目标 2 秒。去掉 `--draft` 使用 896×512、目标 5 秒。单图可以给 `--prompts` 传一至四条完整提示词覆盖运镜。动作以文字引导，模型可能跟随不准。想换到明显不同的角度，优先提供多张真实照片或先生成不同的首帧。

## 已有多张首帧

```bash
python3 ops/multi-angle/angles.py \
  --images left.png front.png top.png --out three-shots --seed 3160 \
  --prompts "侧面低机位跟拍赤狐向右走，镜头不切换。" \
            "赤狐转向镜头，雪地里呼出白雾，保持脸部清晰。" \
            "从高处俯拍赤狐沿雪地前行，跟随它的长影。"
```

1. 一次一到四张 PNG。示例使用接近 16∶9 的横图。多图按顺序逐张分配提示词，种子从 3160 逐镜加一。脚本只写新目录，保留原图字节，分享前自行检查图中信息和元数据。
2. 将输出目录内 `input/` 下的 PNG 复制到目标工作区的 `input/`，保留生成的哈希文件名。用文件管理器逐个复制，遇到同名先核对，避免覆盖。也可在 21 号 LoadImage 节点手动上传并改选。
3. 拖入 `.ui.json` 打开画布。已有服务可把 `.api.json` 整体交给 ComfyUI 的 `/api/prompt`。快捷台使用 `.studio.json` 并核对参考图。**三种格式选一种执行即可**。导出脚本不会联网、加载模型或排队。
4. 用第 2 节点写动作、机位和声音，4 号节点控制时长。先逐条查看队列和输出，再做剪辑。跨镜头没有共享运动状态，服饰、毛色、背景和影子都有可能改变。

## 可选的换角度流程

[三份图片画布](../../evidence/rtx3090-angles/still-graphs/) 使用 Qwen Image Edit 2509。图片编辑和 MAGI 视频分别运行。当前三张首帧在 32 GB RTX 5090 D 上预制，换角度时设备采样峰值最高 30,147 MiB。后面三条视频才在 24 GB RTX 3090 上渲染。请勿将 5090 D 的图片阶段当成 3090 的验证。

| ComfyUI 内的目录 | 文件名 |
|---|---|
| `models/diffusion_models/` | `qwen_image_edit_2509_fp8_e4m3fn.safetensors` |
| `models/text_encoders/` | `qwen_2.5_vl_7b_fp8_scaled.safetensors` |
| `models/vae/` | `qwen_image_vae.safetensors` |
| `models/loras/` | `Qwen-Edit-2509-Multiple-angles.safetensors` |
| `models/loras/` | `Qwen-Image-Edit-2509-Lightning-4steps-V1.0-bf16.safetensors` |

来源与许可请分别查阅 [Comfy-Org 的图片模型](https://huggingface.co/Comfy-Org/Qwen-Image-Edit)、[视角 LoRA](https://huggingface.co/dx8152/Qwen-Edit-2509-Multiple-angles)、[4 步 Lightning](https://huggingface.co/lightx2v/Qwen-Image-Lightning/tree/main/Qwen-Image-Edit-2509) 和 [Comfy-Org 参考图](https://github.com/Comfy-Org/workflow_templates/blob/main/templates/templates-1_click_multiple_scene_angles-v1.0.json)。本仓库不重发这些权重。实机视角 LoRA 的 SHA-256 以 `a8c65dc3` 开头，与公开版本 `e0cea950` 不同。同名文件不足以保证画面相同，原机文件也未做重分发授权认定。4 步 LoRA 与公开文件校验一致。

要复现原始题材，请将[原图](../../source/magi2-studio/frontend/public/snowline.png)放入图片端的 input。下载的离线包另有一份 `still-graphs/snowline.png`。

在具备 TextEncodeQwenImageEditPlus 的 ComfyUI 里，把原图存为 `input/scene.png`，执行以下命令生成三张图片画布。示例实测 ComfyUI 0.50.0，MAGI 视频端使用另一套 0.46.0。

```bash
python3 ops/multi-angle/angle_stills.py --image scene.png --out camera --seed 3159 --mp 1
```

按次序拖入 `camera/left45.ui.json`、`right45.ui.json`、`topdown.ui.json`，核对下拉框中真实文件名再运行。如果在子目录，使用 `--models-file paths.json`，文件示例为 `{"unet":"qwen/qwen_image_edit_2509_fp8_e4m3fn.safetensors"}`。可改 `unet`、`clip`、`vae`、`angles` 和 `lightning`。实测 1 MP、4 步、Euler、simple、CFG 1、denoise 1。检查脚、眼睛、背景和主体方向，挑好图后释放图片模型，按上节生成视频。这里的“45°”仅代表请求角度，没有做相机标定。

## 本地样片对照

用 [clips.json](../../evidence/rtx3090-angles/clips.json) 作示例，复制清单并把相对路径改为自己的文件。如果没有对应的标准 Stream 画布，请删去该条的 `canvas`，这样只用于播放和对比。包含声音的素材将顶层 `silent` 设为 `false`。网页与片段放在同一目录树，离线打开即可切换两条视频、同步播放、拖动时间线和复制提示词。

```bash
cd evidence/rtx3090-angles
python3 ../../ops/multi-angle/build.py --data clips.json --out my-gallery.html
```

离线单测在此目录运行 `python3 -B -m unittest -v test_angles.py`。源码与第三方模板的许可见[仓库声明](../../NOTICE.md)。
