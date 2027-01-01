# SGLang 選項逐項核對

透過指定提交的 Python 命令解析器靜態比對，未啟動推理、下載模型或啟動服務。取值與適用條件見 [單卡範例](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/docs/cookbook/diffusion/SandAI/MAGI-2.mdx#L641-L708)、[算力檢查](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/models/dits/magi2_base.py#L215-L230) 與 [專家前取條件](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/loader/component_loaders/magi2_loader.py#L2438-L2469)。

| 選項 | 本範例值 | 定版解析器 |
|---|---|---|
| `--model-path` | `/data/magi2-int4/checkpoint/v1/MAGI-2-int4` | [server_args.py L2641](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L2641) |
| `--num-gpus` | `1` | [server_args.py L2839](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L2839) |
| `--ulysses-degree` | `1` | [server_args.py L2916](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L2916) |
| `--tp-size` | `1` | [server_args.py L2894](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L2894) |
| `--attention-backend` | `fa` | [server_args.py L2758](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L2758) |
| `--use-fsdp-inference` | `false` | [server_args.py L3368](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L3368) |
| `--warmup-mode` | `off` | [server_args.py L3122](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L3122) |
| `--component-residency` | `all=component-offload text_encoder=layerwise-offload dit=layerwise-offload` | [server_args.py L3188](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L3188) |
| `--dit-layerwise-resident-layers` | `0` | [server_args.py L3260](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L3260) |
| `--dit-offload-prefetch-size` | `1` | [server_args.py L3254](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L3254) |
| `--layerwise-prefetch-size` | `experts=1（SM120）或 experts=0（SM90）` | [server_args.py L3275](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L3275) |
| `--pin-cpu-memory` | `false` | [server_args.py L3373](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L3373) |
| `--disable-conditioning-cache` | `旗標` | [server_args.py L3885](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/server_args/server_args.py#L3885) |
| `--quality` | `high` | [sampling_params.py L1691](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1691) |
| `--enable-cache-dit` | `false` | [sampling_params.py L1497](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1497) |
| `--seed` | `17` | [sampling_params.py L1725](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1725) |
| `--guidance-scale` | `1` | [sampling_params.py L1793](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1793) |
| `--num-inference-steps` | `16` | [sampling_params.py L1788](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1788) |
| `--width` | `1280` | [sampling_params.py L1752](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1752) |
| `--height` | `720` | [sampling_params.py L1747](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1747) |
| `--num-frames` | `126` | [sampling_params.py L1737](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1737) |
| `--fps` | `25` | [sampling_params.py L1783](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1783) |
| `--save-output` | `旗標` | [sampling_params.py L1826](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1826) |
| `--output-file-path` | `/data/magi2-int4/out/tea-17.mp4` | [generate.py L79](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/entrypoints/cli/generate.py#L79) |
| `--prompt` | `使用者傳入的一段描述` | [sampling_params.py L1649](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/configs/sample/sampling_params.py#L1649) |

[布林值解析器](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/utils/argparse.py#L18-L42) 支援 true、false。環境變數 `SGLANG_MAGI2_BASE_TIER=gptq_int4` 必須配合 GPTQ 索引，詳見 [載入器](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/loader/component_loaders/magi2_loader.py#L2389-L2407)。[註冊表](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/registry.py#L885-L911) 會從 base 下的索引辨識正式版。

## 固定模型來源

| 倉庫與修訂 | 指定檔案數 | 十進位 GB |
|---|---:|---:|
| [RadixArk/MAGI-2-INT4 f40a2bb8](https://huggingface.co/RadixArk/MAGI-2-INT4/tree/f40a2bb8c427bf91c435bab9a0bdda5f8ce08f21) | 45 | 291.044913072 |
| [sand-ai/MAGI-2 b2622a9d](https://huggingface.co/sand-ai/MAGI-2/tree/b2622a9d6c127c66ca73d28a73fdd7050f9e171c) | 1 | 0.000000672 |
| [sand-ai/MAGI-2-TurboVAED e7146127](https://huggingface.co/sand-ai/MAGI-2-TurboVAED/tree/e71461270f40d2d3f0105961213ba959e06d668b) | 5 | 0.428539595 |
| [Qwen/Qwen3.5-27B 81a287ca](https://huggingface.co/Qwen/Qwen3.5-27B/tree/81a287ca484a5e71148f5beb7f367bb5286d70f9) | 23 | 55.586166442 |
| [Wan-AI/Wan2.2-TI2V-5B 921dbaf3](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B/tree/921dbaf3f1674a56f47e83fb80a34bac8a8f203e) | 1 | 2.818839170 |
| [earlab/EAR_VAE 5950873f](https://huggingface.co/earlab/EAR_VAE/tree/5950873f1bca6d105fb873af8b68f43b05380093) | 2 | 0.591465195 |

以上數值按清單檔案大小相加，包括必要的配置與部分上游授權檔，未計入模型庫快取、編譯產物和工作檔案。
