# GeForce RTX 4090 24 GB · 首幀實測

[無聲試片](fox-silent.mp4) · [快捷台原始報告](studio.json) · [原生 API 原始報告](comfyui.json) · [06 畫布](../../source/magi2-studio/examples/stream/06-snow-five.ui.json)

這一組來自普通 NVIDIA GeForce RTX 4090，24,564 MiB，SM 8.9，驅動 595.91.07。主存上限 90 GiB，nproc 回報 8，資料盤 110 GiB，系統盤 30 GiB。另有[獨立的 RTX 4090 D 資料](../rtx4090d-stream/)。本次在同區克隆已驗證的 RC4 環境和模型，另建乾淨工作區，不含此前測試任務。克隆時系統盤先就緒，資料盤仍在複製。先驗證硬體、224 組 LoRA、13 組工作流與兩個入口的色條。四件模型均在最終檔名下通過 SHA-256 校驗才開始生成。

**軟體**　MAGI-2 Preview 114B Stream 8-NFE，Studio 1.1.0-rc.4，ComfyUI 0.46.0，PyTorch 2.12.1+cu130、Triton 3.7.1、PyAV 18.1.1。使用專用 NVFP4 權重和 Qwen3.5-27B NVFP4，Wan2.2 和 Stable Audio Open VAE，另加內置蒸餾 LoRA。未另裝 3090 的 Ampere 相容層，沒有設定顯存配額。

| 先後 | 引擎事件 | 提交到完成輪詢 | 設備採樣峰值 | 採樣次數 | 主存匿名峰值 |
|---|---:|---:|---:|---:|---:|
| 1 · 快捷任務 API | 223.119 秒 | 224.798 秒 | 15,542 MiB | 449 | 11,454 MiB |
| 2 · 原生 ComfyUI API | 200.156 秒 | 202.257 秒 | 15,890 MiB | 404 | 17,486 MiB |

使用同一雪林首幀、種子 42、標準橫向 896×512、目標 5 秒。兩次均關閉 ComfyUI 節點快取且檢查事件。後一筆在相同服務執行，未清除作業系統頁面快取。每個入口各測一次，不能推算最低顯存、穩定加速比和其他主機耗時。設備每 0.5 秒採樣，可能錯過短暫峰值。含檔案快取的主存採樣峰值分別為 31,708 和 37,755 MiB。

兩條原始影片各 61 幀、12.5 fps、4.88 秒、44.1 kHz AAC，解碼音訊長 4.899 和 4.899 秒。兩個原檔均在本機完整解碼，也分別抽查開頭、中間與結尾。首幀到尾幀可見赤狐在雪林中往右走，前景樹枝掃過，結尾有抬頭或轉動，但沒有明確向後回望。兩條音軌實聽均帶有非預期人聲，不符合純環境聲描述。

## 服務重啟後驗收

兩個真實任務完成後停止 Studio 和 ComfyUI，再從相同工作區啟動。未登入狀態查詢得到 401。登入後快捷頁與原生入口各回 200，服務回報 registered、gpu_ok、ready 均為 true。原快捷任務仍為 done，重新下載的 1,577,698 位元組與報告 SHA-256 一致。讀取頭 128 位元組回應 206 且內容匹配。無聲匯出回應 200，收到 1,496,852 位元組。

原生測速影片 1,587,547 位元組在磁碟保留且雜湊相符。原生工作流 00 輸出的色條在「找回原生影片」端點讀回 6,451 位元組，SHA-256 前 16 碼為 `fbac3f8d0c386513`，與重啟前一致。原生測速器把真片寫入 Studio 目錄，未將其誤當作找回清單中的原生模板。這次確認的是文件持久化，沒有復原原生歷史中的所有提示詞。

公開 MP4 由第一筆原版移除音軌，沒有重編碼。與原版逐幀解碼的影像摘要一致，SHA-256 為 `0427c387492062b4411549fc929785aec0a8ddbd3257a95c69a4a7b2046a301c`。

## 復驗

依[部署說明](../../docs/LOW_VRAM.md)準備模型和獨立目錄。在兩個入口隊列都空閒時執行，按實際目錄調整 MAGI_HOME 和 WEIGHTS_DIR。請勿重複使用已有標籤。只計入 cache_audit.accepted 為 true、cached_nodes 為空而且能完整解碼的任務。

```bash
cd /root/magi2-studio
export OMP_NUM_THREADS=8
./studio weights --verify
./studio gpu-check
STUDIO_COMFY_CACHE_NONE=1 ./studio start
./studio status
./studio probe --wait
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --require-no-cache --tag fox
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --native --require-no-cache --tag canvas
```

確認任務均已完成，執行 `./studio stop` 並到控制台關機。本文記錄的是作者的租機驗證，公開商店的建立流程仍須單獨驗證。

[3090](../rtx3090-stream/) · [4090 D](../rtx4090d-stream/) · [5090](../rtx5090-stream/) · [授權](../../NOTICE.md) · Powered by Stability AI
