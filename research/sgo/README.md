# MAGI-2 Base 482B · SGLang GPTQ INT4 單機參考

這是**離線配置產生器**。執行程式只讀旁邊的 JSON 清單並印出文字，不探測硬體、不下載模型、不安裝套件、不跑推理、不提供託管服務。它沒有使用 MAGI-2 Preview 的節點或權重。以下測速均由上游提供，沒有在使用者的主機重現。

## 先判斷授權與顯卡架構

下載、複製或使用模型材料前，先讀 [MAGI Model Community License v1.0](https://huggingface.co/sand-ai/MAGI-2/blob/main/LICENSE) 及附錄 AUP。第 I、III、IV、V 節涵蓋量化、LoRA、商業活動、託管、再分發與訓練。個人非商業創作、學習、符合條件的非營利教研可自行評估是否適用。營利組織的內部測試、替商業活動驗證、對外託管推理等需事先取得相應書面授權，免費提供也可能屬託管。正式版專案所列聯絡方式為 opensource@sand.ai。環境鏡像中省略權重不會自動取得使用或商用權利。本資料沒有代替任何人同意授權或提供法律意見。

[SGLang 定版代碼](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/models/dits/magi2_base.py#L215-L230) 的 GPTQ INT4 檢查只放行 SM90 或 SM120，路由為 top-8。可由主機終端的 `nvidia-smi --query-gpu=name,memory.total,memory.free,compute_cap --format=csv` 查看，9.0 對應 90，12.0 對應 120。NVIDIA 的 [GPU 算力表](https://developer.nvidia.com/cuda-gpus) 區分 RTX 5090、H100 和 A100。A100 80GB 為 SM80，不能套這份 GPTQ 路徑。

| 名義顯存 | 建議與證據 |
|---|---|
| 32 GB | RTX 5090 SM120 有對應的單卡測試。5 秒、1280×720、25 fps、16 步、FA、關閉 Cache-DiT，預取一個專家頭。上游列出峰值 27.75 GiB、主 RAM 限額 32 GiB、歷時 32 分 30 秒。這是限額測試，未在 32 GB 實體記憶體的個人電腦上完成。 |
| 60 GB | 沒有同條件 60 GB 實卡數據。採用 32 GB 版逐層設定，不盲目增加常駐層。必須核對 GPU 架構、剩餘顯存、實體主存與 NVMe 速度。96 GiB 卡上量到 60.68 GiB 的另一項 NVFP4 測試已超過 60 GiB。 |
| 80 GB | 沒有同條件單卡 80 GB 測速。H100 80GB SM90 只通過架構白名單，不能直接套用 5090 的低主存結果。80 GB 也不代表能讓全部權重常駐。 |

測試表及設定見 [SGLang 單卡章節](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/docs/cookbook/diffusion/SandAI/MAGI-2.mdx#L641-L708)。在同一版的 [載入器](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/loader/component_loaders/magi2_loader.py#L2438-L2469) 中，專家頭低主存預取還需要 SM120、串流條件與合適 EP。工具對 SM120 設 `experts=1`，對 SM90 明示 `experts=0`。**主機規劃建議**為 SM120 至少 64 GiB 主 RAM 與本地高速 NVMe。SM90 按無前取的 H200 測試數據 285.88 GiB 做保守預算，建議先預留 320 GiB 以上主 RAM，並非保證值。詳見 [原始數據](https://docs.sglang.io/cookbook/diffusion/SandAI/MAGI-2)。

## 產生參考命令

下列命令只啟動 Python 文字生成程式，需要 Python 3.10 或更新版，無額外依賴。不要把輸出直接導入 Shell。

```bash
python3 -B sglang_plan.py
python3 -B sglang_plan.py --vram 32 --sm 120 --format commands
python3 -B sglang_plan.py --vram 60 --sm 120 --format json
python3 -B sglang_plan.py --vram 80 --sm 90 --format commands
python3 -B check_plan.py
```

第二和第三組 SM 參數僅為寫法示例，按本人真實硬體選擇。請用 `--root /data/my-magi2-int4` 指定獨立、新建的 Linux 工作目錄，可覆蓋預設 /data/magi2-int4。可用 `--seed 17` 和 `--prompt 'A quiet courtyard in rain, raindrops on leaves.'` 改變種子和描述。JSON 模式輸出結構化 argv 便於本機工具核對。此欄位不是 Studio 或 ComfyUI 的 API 格式。

## 具備授權後的獨立主機準備

1. 建議獨立 Linux x86-64、Python 3.12、Git、uv、Rust/Cargo、FFmpeg 和 jq，顯卡驅動需符合 SGLang 的 CUDA 13.4 環境。上游 [pyproject.toml](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/pyproject.toml#L95-L160) 鎖定 torch 2.15.0、Transformers 5.19.0 和 CUDA 13.4 索引，應建立新的 venv。不能把這些依賴直接覆蓋到 Preview 工作區。這份方案固定 SGLang 提交和模型修訂，沒有鎖定上游所有間接依賴。執行安裝範例後另存 `installed-versions.txt`。
2. 清單 [checkpoints.json](checkpoints.json) 包含 6 個來源、77 個指定項，共 **350,469,924,146 bytes**，約 350.47 GB 或 326.40 GiB。另計 Python、CUDA 套件、構建緩存與輸出，建議預留 400–450 GB 本地 SSD。HF 快取方式或鏡像儲存策略可能增加空間。169 GB 或 170 GB 資料盤不足。
3. [RadixArk GPTQ INT4 V1](https://huggingface.co/RadixArk/MAGI-2-INT4) 的 41 份主模型分片採 64 元素非對稱分組，為量化專家加原精度其餘張量。執行命令範例時會先放到 `checkpoint/v1/MAGI-2-int4/base`，比對該目錄 42 筆 SHA256SUMS，再從 [正式版](https://huggingface.co/sand-ai/MAGI-2) 只取 `audio_latent_stats.safetensors`。不要再下載整套 BF16 到 base，會破壞 GPTQ 索引。
4. 其餘獨立目錄為 [Qwen3.5-27B](https://huggingface.co/Qwen/Qwen3.5-27B)、[TurboVAED](https://huggingface.co/sand-ai/MAGI-2-TurboVAED)、[Wan2.2 VAE](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B) 和 [EAR VAE](https://huggingface.co/earlab/EAR_VAE)。`--model-path` 指向它們與 base 的共同父目錄。清單中的 LFS 檔使用 SHA-256，部分文字小檔只有 Git blob 識別值，兩者不能混用。
5. 單機範例會用 `sglang generate`。初始值為 126 幀、25 fps、1280×720、16 步、無 CFG、無 Cache-DiT，目標輸出為工作目錄下 `out/tea-17.mp4`。依上游模型規格，25 fps 的幀數符合 4n+2，126 幀約 5.04 秒。實測以實際成片與 ffprobe 為準。未提供 API 服務啟動命令。
6. 自動化重驗可執行 `python3 -B check_plan.py --sglang-source /path/to/sglang`。它用 Python AST 靜態檢查本機已有的定版原始碼，既不匯入 SGLang 也不讀權重。完整逐旗標來源見 [OPTIONS.md](OPTIONS.md)。

## 驗證邊界

比對了 RadixArk 上游 SHA256SUMS 與公開 LFS 雜湊，並實際核對索引檔內容、41 個分片檔名及 1,000 個索引項。未下載主權重、未租用 GPU，未在任何主機執行 482B 推理。命令來源可重建，但實際安裝、顯卡、長片與輸出品質仍待有資格的使用者自行測試。這份配置未包含任何 Sand AI 權重或模型推理源碼。
