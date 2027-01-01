# GeForce RTX 5090 32 GB · 首幀實測

[無聲試片](fox-silent.mp4) · [快捷台原始報告](studio.json) · [原生 API 原始報告](comfyui.json) · [可編輯畫布](../../source/magi2-studio/examples/stream/06-snow-five.ui.json)

單張 GeForce RTX 5090（32,607 MiB，驅動 595.91.07），25 vCPU，cgroup 90 GiB 主存，110 GiB 本地資料盤。這兩次均為實體卡，沒有設定分配器限額。使用同帳號的私有 RC4 環境，在西北 B 區克隆已驗證的工作環境，另設空白工作目錄。全模型逐檔計算 SHA-256 後再測。原生成片的雜湊保留在報告中，已去除任務路徑。

## 操作和數據

測的是 114B Preview、Stream RC4、ComfyUI 0.46.0、PyTorch 2.12.1+cu130、Triton 3.7.1、PyAV 18.1.1。兩次都使用 [第 06 個工作流](../../source/magi2-studio/examples/stream/06-snow-five.studio.json) 的內建雪林首幀，種子 42，896×512，目標 5 秒，8 次單分支 Euler 前向，GPU 編碼。四件基礎檔約 94.34 GB，另有專用 LoRA。

| 先後 | 引擎事件 | 提交到完成輪詢 | 設備峰值 | 採樣次數 | 主存匿名峰值 |
|---|---:|---:|---:|---:|---:|
| 1 · 快捷任務 API | 222.263 秒 | 223.807 秒 | 15,736 MiB | 447 | 12,041 MiB |
| 2 · 原生 ComfyUI API | 165.241 秒 | 167.223 秒 | 16,072 MiB | 334 | 16,837 MiB |

- 先執行色條，再依序提交真實任務。節點快取關閉，原生事件顯示兩次命中清單都是空的。未清空頁面快取，第二次屬於同服務後續執行。每種入口只有一個樣本，不能認定兩者的差異來自介面。
- 硬體資料由 nvidia-smi 每 0.5 秒採樣，含同卡其他程序，可能漏掉更短的峰值。此記錄不能推算最低顯存、最低主存或所有 5090 D 的表現。
- 兩個 MP4 均有 61 幀 H.264、12.5 fps、4.88 秒畫面和雙聲道 44.1 kHz AAC。解碼音訊長 4.899 秒。本機逐幀復核，未出現整片近黑或近白。樣本中的狐狸與雪林可辨認，回頭動作不夠明確，音軌有非預期人聲感，未通過自然音效要求。
- 所附 MP4 以第一筆原檔去除音軌，不重編碼。FFmpeg 完整解碼兩者的影像 SHA-256 均為 `77bd0508c297a60639e7aa22aac6169e122681f35ed9e2b4ea13ad28cb93f07b`。沒有補幀、調色或音樂替換。

## 復驗

請使用獨立、已有完整模型的 Stream 工作區，先確認兩個入口的佇列都空閒。按 [部署說明](../../docs/LOW_VRAM.md) 準備後操作。在啟動前設定 OMP_NUM_THREADS=8。環境要與硬體相容。

```bash
cd /root/magi2-studio
export OMP_NUM_THREADS=8
./studio weights --verify
STUDIO_COMFY_CACHE_NONE=1 ./studio start
./studio status
./studio probe --wait
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --tag fox --require-no-cache
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --native --tag canvas --require-no-cache
```

檢查後用 `./studio stop` 停服務，另到控制台關機。這是作者的實例驗證。第三方從商店啟動的路徑取決於公開版本審核。

[4090 D 24 GB 實測](../rtx4090d-stream/) · [96 GB 受限測試](../stream-96-cap24/) · [授權](../../NOTICE.md) · Powered by Stability AI
