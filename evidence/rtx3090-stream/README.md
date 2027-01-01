# GeForce RTX 3090 24 GB · 首幀實測

[無聲試片](fox-silent.mp4) · [快捷台原始報告](studio.json) · [原生 API 原始報告](comfyui.json) · [06 畫布](../../source/magi2-studio/examples/stream/06-snow-five.ui.json)

實卡為 GeForce RTX 3090，24,576 MiB，SM 8.6，驅動 595.71.05。主存上限 90 GiB，nproc 回報 8，資料盤 130 GiB，系統盤 30 GiB。先在無卡模式[重用分段及雙卷校驗](../../ops/preview-transfer/)，四件模型共 94,338,479,424 位元組，另有內置蒸餾 LoRA。沒有以分配器上限模擬小顯存。

**版本條件**　這次使用已裝好的 Stream v1、獨立 RC4 更新目錄及 [Ampere 相容層](../../ops/stream-ampere/)，包含 ND24 的位元組解碼、Qwen mmap 及 CPU 音訊權重載入。ComfyUI 0.46.0，PyTorch 2.12.1+cu130、Triton 3.7.1、PyAV 18.1.1。低顯存路徑逐層載入，提示詞編碼器在聯合採樣前離開 GPU，注意力後端為 PyTorch SDPA。Transformers 曾提示缺少快速路徑依賴並回退 PyTorch。硬體算子與 224 組適配通過後先跑色條。這次沒有從公共商店重新租用鏡像。

| 先後 | 引擎事件 | 提交到完成輪詢 | 設備採樣峰值 | 採樣次數 | 主存匿名峰值 |
|---|---:|---:|---:|---:|---:|
| 1 · 快捷任務 API | 355.755 秒 | 358.426 秒 | 15,372 MiB | 716 | 10,015 MiB |
| 2 · 原生 ComfyUI API | 303.630 秒 | 305.508 秒 | 15,706 MiB | 610 | 11,397 MiB |

主存含檔案快取的兩次採樣峰值分別為 90,096 和 90,112 MiB。首輪聯合採樣從送出約 20.9 秒時開始，首步完成約在第 118.8 秒，後續步距約 31–33 秒。讀取快取會占用大量主存，不能只看上表的匿名頁。

兩次使用同一雪林首幀、種子 42、標準橫向 896×512、目標 5 秒，Stream 8-NFE。兩次均關閉 ComfyUI 節點快取並檢查事件。後一筆在相同服務執行，未清除作業系統頁面快取。每種入口各測一次，不能推算兩個入口的因果加速比、最低顯存或其他主機耗時。設備每 0.5 秒採樣，可能錯過短暫峰值。

兩條原始影片各 61 幀、12.5 fps、4.88 秒、44.1 kHz AAC，兩支音訊完整解碼後均為 4.899 秒。檢視首、中、尾幀時，雪地與赤狐清楚，前景樹枝移過，回頭動作不明顯。實聽兩條音軌都有非預期人聲，未滿足只保留環境聲的提示，剪輯建議先取無聲版。公開 MP4 由第一筆原版移除音軌，沒有重編碼。與原版逐幀解碼的影像摘要一致，SHA-256 為 `2a1d53bce4e2c9a4c133418b2ff50647abde2f7b23454dce88a6addf2ad35dfb`。

## 簡便入口另一次驗證

[簡便入口測速](launcher.json)採用相同配方與實卡，但另建全新私人工作區。以固定提交 f6a1dff 中的 [launch.py](../../ops/stream-ampere/LAUNCH.md) 先預檢再用 --create 建置。載入時從原模型目錄重算四份檔案雜湊，兩卷以連結重用。無卡驗證於 18:54:15 至 19:01:24 UTC 執行，含再次核驗、連結及 13 組圖檢查。切回 GPU 以全新終端執行 `ampere gpu-check`、`ampere start --no-cache`、`ampere probe --wait` 及 `ampere benchmark --tag confirm`，最後使用 `ampere stop`。

這筆快捷 API 的引擎時間 **290.123 秒**、輪詢 291.550 秒，582 次採樣，設備峰值 15,358 MiB。快取命中清單為空。原片可完整解碼，61 幀，音軌仍有多餘的人聲。只把此筆作為獨立啟動驗收，沒有替換首輪 355.755 秒的比較資料。兩次主存頁面快取與主機狀態未控制，不能宣稱啟動器帶來等比例加速。

## 復驗

先按[相容環境說明](../../ops/stream-ampere/)準備和核對模型，固定好同一組工作區與路徑。在停妥舊版且空閒的實例啟動服務，再用空白標籤執行。以下指令在更新目錄執行。

```bash
export OMP_NUM_THREADS=8
bash scripts/use_v1.sh gpu-check
STUDIO_COMFY_CACHE_NONE=1 bash scripts/use_v1.sh start
bash scripts/use_v1.sh status
bash scripts/use_v1.sh probe --wait
"$STUDIO_LEGACY_ROOT/.venv/bin/python" tools/benchmark.py examples/stream/06-snow-five.studio.json --tag fox --require-no-cache
"$STUDIO_LEGACY_ROOT/.venv/bin/python" tools/benchmark.py examples/stream/06-snow-five.studio.json --native --tag canvas --require-no-cache
```

任務均結束後使用 `bash scripts/use_v1.sh stop`，另到控制台關機。保留跨卷連結目標，重置系統盤後需要重新連結兩個 VAE。

[4090 D 結果](../rtx4090d-stream/) · [5090 結果](../rtx5090-stream/) · [授權](../../NOTICE.md) · Powered by Stability AI
