# MiniMax H3 原生 ComfyUI 畫布

共兩份完整的 ComfyUI 介面工作流 JSON，保留 Comfy-Org 原檔。將 `video_minimax_h3_i2v.json` 或 `video_minimax_h3_r2v.json` 直接拖入已支援 H3 的 ComfyUI 畫布，替換輸入圖片和提示詞，核對模型後再執行。此處沒有模型、範例圖或成片。`models-and-source.json` 供查版本與校驗，不要拖入畫布。兩份模板均為 UI 格式，程式提交前須在相容版本匯出 API 格式。

## 選哪張圖

| 畫布 | 用法 | 原始設定 |
|---|---|---|
| [I2V · FL2VA](video_minimax_h3_i2v.json) | 單一首幀起步，需要指定結尾時再接尾幀 | 5 秒、24 fps、1:1、0.4 MP。全程 20 步，Turbo 關閉，啟用後 8 步 |
| [R2V · Ref2VA](video_minimax_h3_r2v.json) | 使用多張參考圖確定角色或場景 | 5 秒、24 fps、16:9、0.4 MP。全程 20 步，Turbo 關閉，啟用後 4 步 |

- **首尾幀**。將節點 114 的 `transparent_rgb_gaming_mouse.png` 換成自有首幀，於節點 115 選擇相符的長寬比。要加尾幀，再用一個 Load Image 接節點 105 的 `last_frame`。節點 105 是子圖，以外層控制項的設定為準。
- **多參考**。節點 137、139 原本選擇 `red_superboy_on_city_roof.png` 和 `mecha_dragon_lightning.png`，請替換為有權使用的圖。在節點 138 的描述中依接入順序寫 `<Picture 1>`、`<Picture 2>`。參考圖不會自動鎖成影片的首尾幀。
- **先做短片**。這兩份原圖預設都關閉上下文視窗和潛空間升頻。顯存吃緊時可試 `enable_context_windows`，先不開升頻。時長按模板算式對齊 `17k + 5` 幀，目標 5 秒會得到 124 幀。支援節點與操作見 [Comfy-Org 原生指南](https://docs.comfy.org/tutorials/video/minimax/minimax-h3-native)。
- **沿用舊環境**。目前原圖選用帶 `pruned` 的主模型及各自配套的 Turbo LoRA。舊的非剪枝主模型、其他秩的 LoRA 或 Qwen 8B 不可僅靠改檔名當作這份清單已通過驗證。H3 和 MAGI-2 使用不同工作流。

## 原圖實際選定的模型

下表路徑相對於 `ComfyUI/models/`。先核對 4 個共用檔，再核對所選圖的 2 個專用檔。升頻器雖然預設不參與運算，兩張圖的節點 117 都明示停用升頻時仍須備妥。Turbo LoRA 隨開關切換，原圖仍宣告該檔，建議保留供模型掃描。提示詞風格 embeddings 和 I2V 註解列出的另款 4 步 LoRA 沒有被原圖選用。

| 適用 | 檔案 | I2V / R2V 節點 |
|---|---|---|
| 共用 | `text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | 13 / 128 |
| 共用 | `vae/minimax_h3_video_vae_int8_convrot.safetensors` | 11 / 119 |
| 共用 | `vae/minimax_h3_audio_vae_fp32.safetensors` | 24 / 120 |
| 共用 | `latent_upscale_models/minimax_h3_latent_upscaler_3d_v1_bf16.safetensors` | 157 / 157 |
| I2V | `diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors` | 6 |
| I2V | `loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors` | 121 |
| R2V | `diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors` | 127 |
| R2V | `loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors` | 145 |

每圖 6 檔，共 42,720,628,151 位元組（39.79 GiB）。兩圖去重後共 8 檔，65,647,200,767 位元組（61.14 GiB）。這是模型檔的磁碟大小，不代表執行時的顯存或主存峰值。檔名、固定版本、原節點網址、大小與各檔 SHA-256 在 [模型及原始碼清單](models-and-source.json)。模型雜湊取自 [Comfy-Org](https://huggingface.co/Comfy-Org/MiniMax-H3/tree/7361244d1a5a44bb6d1b3e72b9b2fe3d7bba968e) 與 [LightX2V](https://huggingface.co/lightx2v/Minimax-h3-Turbo/tree/ff0edf44b7a96e1b1b4a0c84287dfe9f6a7d133e) 的公開 LFS 元資料，沒有下載權重作本機驗證。

## 來源及驗收範圍

固定使用 Comfy-Org/workflow_templates 的 [0b7d926a3ea5e40a26e930dae06813d79c572b45 提交](https://github.com/Comfy-Org/workflow_templates/commit/0b7d926a3ea5e40a26e930dae06813d79c572b45)。[I2V 原始 JSON](https://github.com/Comfy-Org/workflow_templates/blob/0b7d926a3ea5e40a26e930dae06813d79c572b45/templates/video_minimax_h3_i2v.json) 與 [R2V 原始 JSON](https://github.com/Comfy-Org/workflow_templates/blob/0b7d926a3ea5e40a26e930dae06813d79c572b45/templates/video_minimax_h3_r2v.json) 均已與固定提交逐位元組比對。I2V 外層 8 節點、5 條連線，子圖 36 節點、86 條連線。R2V 共 41 節點、56 條連線。已核對連線和載入器，未啟動 ComfyUI 或執行推理。在此目錄可執行 `sha256sum -c SHA256SUMS.txt` 核對本包檔案。

## 使用和再發佈

- **畫布**。兩個 JSON 所屬的 [Comfy-Org 模板倉庫採 MIT](https://github.com/Comfy-Org/workflow_templates/blob/0b7d926a3ea5e40a26e930dae06813d79c572b45/LICENSE)。再分發時請保留 [LICENSE](LICENSE) 的 Comfy Org 版權和完整許可聲明。模型、輸入素材和服務各有獨立條件。
- **權重和輸出**。[MiniMax H3 社群授權原文](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/12253298adb81e36757eabebb81d2ba1c0cc70cc/LICENSE) 與 [本機副本](MiniMax-H3-COMMUNITY-LICENSE.txt) 應連同使用政策一起閱讀。第 I、V 節排除歐盟、英國、韓國及美國，使用與展示輸出亦受地區限制。模型再分發另須遵守第 III 節。附 [NOTICE](NOTICE) 供核對，本包沒有分發模型。
- **商用**。第 IV 節要求使用模型的商業產品或服務在介面標示 MiniMax H3，且商業產品和服務年營收超過 2,000 萬美元時，須事先取得書面授權。[Comfy 官方總覽](https://docs.comfy.org/tutorials/video/minimax/minimax-h3) 對本地生成內容商用另有授權提示。不能只憑營收門檻或畫布的 MIT 授權推定可商用。商業發行或對外託管前，請核對所在地、實際用途與適用版本，必要時向權利方書面確認。
