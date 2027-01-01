# MAGI-2 482B 的單機部署證據與限制

2026 年 12 月 31 日（多倫多）查核。資料來自上游原始碼、公開模型倉資料及作者自行發布的基準。本節只核對 482B 的公開資料，沒有下載正式版權重或執行正式版推理。表中的「實測」表示上游記錄，不能視為當前鏡像的驗收數據。

## 先看結論

- 現有 Preview 114B 版本與正式 482B 的模型結構、編碼器、解碼器及工作流不同。顯存相同也不能直接替換檢查點。正式版原始 BF16 參考路徑仍是 8 張約 240 GB 顯卡。官方另有 SGLang 和 vLLM-Omni 入口，詳見 [Sand AI 正式版](https://github.com/SandAI-org/MAGI-2/tree/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c)。
- 若使用者只有單張 32 GB RTX 5090、約 60–90 GB 主記憶體，個人合規自用可先評估 ComfyUI 的 QTIP Mix，整組約 134 GB。偏好 SGLang 離線指令時可改用 GPTQ INT4，6 個組件來源合計 350.47 GB，需要更大的資料盤。
- 若是**真正的 8 GB 顯卡**，現有 RTX 3070 實測可支持小尺寸試用。若是**單張 80 GB 或 60 GB 顯卡**，先查算力架構，沒有找到可直接宣稱同一設定在這兩個單卡規格均完成出片的上游證據。
- 若 80 GB 或 60 GB 指**磁碟**，目前沒有確認這些容量能放下所需全部本地模型。1-bit 專家權重、精修器和 LoRA 都只是組件。

## 按顯存核實

| 情況 | 可核對結果 | 限制 |
|---|---|---|
| 8 × H100 80 GB | vLLM-Omni 的 FlashInfer FP8 W8A8，40 層常駐 8 層，32 層從主存卸載。4 秒 720p、25 fps、16 步，文字輸入稠密 62.04 秒、Sol-Attn 51.08 秒。 | 8 卡結果。標準做法須有約 955 GiB 下載空間，封裝前 8 進程合計約 864 GiB 主存空間另加緩衝。參考 [H100 配置](https://github.com/vllm-project/vllm-omni/blob/3697976d0677e751ba67acae49dad2e0bb191d4c/recipes/SandAI/MAGI-2/MAGI-2-H100.md) 及 [CUDA 容量與測試](https://github.com/vllm-project/vllm-omni/blob/3697976d0677e751ba67acae49dad2e0bb191d4c/recipes/SandAI/MAGI-2/MAGI-2-CUDA.md)。 |
| 1 × 80 GB | H100 若顯示 SM90，可評估 SGLang 單卡 GPTQ 或不依賴該核心的 ComfyUI 流式實作。 | SM90 專家前取條件不成立，不能套用 5090 的低主存數據。A100 為 SM80，定版 SGLang GPTQ 會拒絕。來源見 [裝置檢查](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/python/sglang/multimodal_gen/runtime/models/dits/magi2_base.py#L215-L230) 和 [NVIDIA 架構表](https://developer.nvidia.com/cuda-gpus)。 |
| 1 × 60 GB | 沒有同卡實測。若為分割卡或虛擬 GPU，須確認實際 SM、可用 VRAM、檔案快取、直接讀盤及主 RAM。 | SGLang 的 60.68 GiB 是 96 GiB RTX PRO 6000 的 NVFP4 峰值。另有 60 GB 是 5090 主機記憶體。兩者都不能作為 60 GB 顯卡測速。 |
| 1 × RTX 5090 32 GB | SGLang 5 秒、720p 25 fps，GPTQ INT4 + FA，16 步、關 Cache-DiT，專家前取 1，27.75 GiB 峰值、主 RAM 限額 32 GiB、32 分 30 秒。NVFP4 + FA 同樣耗時，峰值 29.27 GiB、主 RAM 限額 16 GiB。 | 限額是軟體限制，與低 RAM 實體主機不同。實驗 Sol D2 + S7 joint 為 12 分 11 秒，會改變構圖及音色。見 [SGLang](https://github.com/sgl-project/sglang/blob/abbcf5762ee10c11da9638f923966f2fe22978ed/docs/cookbook/diffusion/SandAI/MAGI-2.mdx#L641-L708)。 |
| 1 × RTX 3070 8 GB | 5 秒、6 步，QTIP 113.1 GB 壓縮模型在 640×352 耗 336 秒、峰值 6.8 GB、讀盤 633 GB，896×512 耗 627 秒。再剪除約 25% 專家的早期版分別為 290 秒、7.2 GB、482 GB 及 600 秒。 | 640×352 各做兩次，896×512 各一次。精簡版速度來自早期簡化剪枝，不能直接代表改進語音後的新版本。見 [原作者對照表](https://github.com/JonathanColetti/Video-Model-Compressor/blob/07976ff57d3b234fd9da9d5ffbd3501de9c06d7f/README.md#compared-with-qtip-compression-alone)。 |
| 「8GB」其他說法 | Mamad 提供 5 秒、640×368、8 步 114 秒；Atomic Chat 提供 12 GB 5070 上峰值 7.80 GiB。 | 前者是 [5090 限額試驗](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/results.md#L34-L40)，後者是 [12 GB 實卡](https://atomic.chat/blog/guides/how-to-run-magi-2-locally)。[mesmerlord 8 GiB 限額 5.78 GiB](https://github.com/mesmerlord/ComfyUI-MAGI2Wrapper/blob/5021c24d9997eaa8d715c0465704e94f31ae5321/BENCHMARKS.md#L125-L135) 只跑一層，均不同於實體 8 GB 完整出片。 |

## 儲存與傳輸

- [Mamad 的模型倉](https://huggingface.co/Mamad8/MAGI-2-experts-1-2-4-bit/tree/0a5f83eb31ea4a8ac06aff92d7aec9d7d384ea66) 的合併檔是 318,010,491,136 bytes。拆分時，INT8 主幹 19,266,903,136 bytes，1-bit 專家 60,699,994,880，2-bit 專家 118,682,053,376，2→4 補充檔 119,361,551,104。主幹加 1-bit 只是 79.97 GB；作者 [README](https://huggingface.co/Mamad8/MAGI-2-experts-1-2-4-bit/blob/main/README.md) 明示使用一個合併檔或四個拆分檔，1.58 位平均動態選擇每步約讀 80–90 GB。該讀取量也不是完整模型大小。
- [Mamad 其他權重](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/weights.md) 把 113.11 GB QTIP-1.5-Mix 作為保留全部專家的最小首選。再加 W4A8 Qwen 18.25 GB、Wan 1.41 GB 和 EAR 約 0.59 GB，約 133.36 GB，另計 LoRA、設定檔及快取。建議至少 160–180 GB 並把 ComfyUI 的使用者目錄放到高速資料盤。該專案亦提供只保留 50% 專家的 62 GB 實驗模型，畫面細節有損，連其餘組件依然大於 80 GB。
- [Video Model Compressor](https://huggingface.co/JonathanColetti/MAGI-2-ComfyUI-Turbo) 精簡版的 87.26 GB 是主模型，完整下載約 109 GB，建議至少 115 GB 快速 SSD、32 GB 主 RAM。小機更應把系統、快取與輸出空間分開考慮。
- [ComfyUI-MAGI2Wrapper](https://github.com/mesmerlord/ComfyUI-MAGI2Wrapper/tree/5021c24d9997eaa8d715c0465704e94f31ae5321) 的主幹加專家大小，INT4 ConvRot 約 244.85 GB、NVFP4 約 272.25 GB、W4A8 約 274.98 GB、INT8 ConvRot 約 485.84 GB，另加文字編碼器與編解碼器。INT8 並不是較省硬碟的選項。單張 5090 的 SN-QTIP-LDLQ-258 以 848×480、5 秒、25 fps、16 步約 19 分 30 秒；其主模型約 155.5 GB，含最小組件約 175 GB。見 [完整測試](https://github.com/mesmerlord/ComfyUI-MAGI2Wrapper/blob/5021c24d9997eaa8d715c0465704e94f31ae5321/BENCHMARKS.md)。
- 首次下載速率和推理時連續讀盤速率是不同指標。Mamad 的 RTX 5090 24 GB 限額、32 GB 主 RAM、896×512 5 秒 16 步，SSD 在 11.4 GB/s 與 3.5 GB/s 的紀錄分別是 131 秒與 416 秒。實際推薦應先確認 I/O、峰值主存、冷啟動和快取狀態。

## 單人自用與接口

1. **8 GB 且磁碟有限。** [精簡版安裝程式](https://github.com/JonathanColetti/Video-Model-Compressor/blob/07976ff57d3b234fd9da9d5ffbd3501de9c06d7f/setup_magi2_lite.py) 提供指定 ComfyUI 及獨立模型目錄選項。個人有權使用時，再於獨立 ComfyUI 中依授權自行取得節點和模型。其 [8 步 API 樣例](https://github.com/JonathanColetti/Video-Model-Compressor/blob/07976ff57d3b234fd9da9d5ffbd3501de9c06d7f/example_workflows/magi2_lite25_t2v_8step_api.json) 為 640×352、5 秒、12.5 fps、8 步、Euler、magi2_shifted，v3 g0042 LoRA 強度 1。這是一個由 482B 改造的模型，不能稱為未剪枝的完整參數。
2. **保留全部專家並使用 ComfyUI。** [Mamad](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/tree/3d935c918392c71fdb098dbc1f1b3e1431da1ab6) 建議 ComfyUI 0.50+、NVIDIA 驅動 580+ 和 PyTorch CUDA 12.8+，下載程式放在新工作區內自行操作。舊 Preview 工作區的 ComfyUI 0.46.0 不應直接共裝。其 [8 步原生請求](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/workflows/api/magi2_home_lora_8_steps_api.json) 是裸節點字典，送 ComfyUI 的 POST /prompt 時包一層 prompt，接著讀 GET /history/{prompt_id}。無需對外開埠。上游既有 API 示範是 896×512、5 秒、12.5 fps、8 步，seed 42，執行節點為 MAGI2HomeKSampler。不要自行宣稱一鍵模型可直接換入 Preview 工作流。
3. **LoRA 設定依節點包調整。** [Mamad 建議](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/docs/workflows/lora-8-steps.md) 為 Euler 8 步、強度 0.8，跳過第 0 與 1 層，從第 5 步開始。[Alisson 的節點](https://github.com/alisson-anjos/MAGI-2-ComfyUI/blob/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3/DISTILL_LORAS.md) 建議多數情境先試 8 步無 LoRA，v3 g0042 為選用，v4 g0120 實驗中。用 LoRA 跑 8 步可用 unipc2_bh2_logsnr 和 magi2_shifted，低於 8 步改試 Euler 或 unipc2_bh2_shifted，以避免動作重影。不要把精修器的 1 步 LoRA 當成取代 482B 主模型的 1 步版本。
4. **SGLang。** [配置工具與條件](sgo/README.md) 按 GPTQ INT4 單卡設計，只輸出本機命令和清單。上游另有 /v1/videos 介面。不要在未取得授權時替他人啟動服務。vLLM-Omni 的 [API 合約](https://github.com/vllm-project/vllm-omni/blob/3697976d0677e751ba67acae49dad2e0bb191d4c/recipes/SandAI/MAGI-2/MAGI-2-requests.md) 使用 POST /v1/videos、GET /v1/videos/{id}、GET /v1/videos/{id}/content。不同服務的參數物件不能直接互換。
5. **TELA。** [引擎註冊表](https://github.com/sfumato-ai/tela/blob/3de8df1465a937adcf800286508c781a731abe69/native/src/engine/registry.cpp#L66-L77) 有 magi2 實現，[權重處理程式](https://github.com/sfumato-ai/tela/blob/3de8df1465a937adcf800286508c781a731abe69/native/src/models/magi2/dit_weights.cpp) 確實出現 W3A8、非對稱 W4A8、對稱 INT4 及 NVFP4 處理分支。[正式版提示指南](https://github.com/sfumato-ai/tela/blob/3de8df1465a937adcf800286508c781a731abe69/docs/MAGI2_PROMPT_GUIDE.md) 採正式版 ref_1、figure_1 等語法。[CLI](https://github.com/sfumato-ai/tela/blob/3de8df1465a937adcf800286508c781a731abe69/docs/cli.md#L526-L557) 提及非同步影片接口。沒有取得同版本、同一種模型格式、目標三種顯卡完整端到端基準，不能把 H3 數據或一個檔名對應的量化類別轉成 MAGI-2 的保證。

## 權利與公開環境

**可以把純依賴環境與個人工作區分離。** 乾淨鏡像只含具有相容分發條款的通用依賴、個人編寫的離線配置印出工具和資料目錄說明，不附正式版權重、推理源碼、第三方節點、LoRA、第三方輸出或私人資料。不要開機自動下載或同意條款。僅在本人符合資格且接受條款後，由本人自行在個人實例的資料盤取得所需內容。鏡像作者如果提供收費部署、推廣、流量變現或第三方推理服務，這一隔離方式不能替代必要的書面授權。

[官方 MAGI Model Community License](https://huggingface.co/sand-ai/MAGI-2/blob/main/LICENSE) 第 I、III 和 IV 節明確涵蓋量化衍生物、單獨提供的 LoRA、使用後端及工作流提供託管服務、營利組織內部評估和商業推廣。非商業再分發也有通知、內附授權、修改標示及對下游約束等要求。例外資格應以本人的實際用途與完整條文判定。商業聯絡 opensource@sand.ai。

[Alisson 節點](https://github.com/alisson-anjos/MAGI-2-ComfyUI/blob/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3/LICENSE)、[Mamad 節點](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/LICENSE) 及 [mesmerlord 節點](https://github.com/mesmerlord/ComfyUI-MAGI2Wrapper/blob/5021c24d9997eaa8d715c0465704e94f31ae5321/LICENSE) 本身均帶 MAGI 模型社群條款。只拿走權重仍不足以宣稱節點包可商用。[Video-Model-Compressor 工具](https://github.com/JonathanColetti/Video-Model-Compressor/blob/07976ff57d3b234fd9da9d5ffbd3501de9c06d7f/LICENSE) 的 Apache 許可不覆蓋其下載的正式版衍生模型或外部節點。[TELA 的 BSL 1.1](https://github.com/sfumato-ai/tela/blob/3de8df1465a937adcf800286508c781a731abe69/LICENSE) 還有獨立的生產、財務和託管限制。這是工程上的風險整理，不取代法律意見。
