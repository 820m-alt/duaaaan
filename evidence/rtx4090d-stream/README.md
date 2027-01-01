# 實體 RTX 4090 D 24GB · Stream 8-NFE 驗收

[下載 4090 D 的無聲剪輯版](fox-silent.mp4) · [快捷報告](studio.json) · [原生報告](comfyui.json)

**結論限於這套首幀圖生配置。** RTX 4090 D 單卡已生成雪地赤狐影片，經完整 MP4 解碼和人工抽檢。故事要求回頭的動作不明顯，原始音軌有人聲感，與要求的自然環境聲不符。建議先取無聲版剪輯。這次測試不代表純文生、任意首幀、所有 24 GB 卡、更低顯存、精修或官方 482B 已通過。

## 實機

| 項目 | 本次配置 |
|---|---|
| 顯卡 | NVIDIA GeForce RTX 4090 D、24,564 MiB、SM 8.9，驅動 595.71.05，沒有設定 PyTorch 上限 |
| 環境 | Ubuntu 22.04、Python 3.12、PyTorch 2.12.1+cu130、Triton 3.7.1、PyAV 18.1.1 |
| 資源 | 16 vCPU、cgroup 主存 63,488 MiB、本機 110 GiB 資料盤，驗證時可用約 23 GiB |
| 引擎 | ComfyUI 0.46.0、ND 6e1c64e 分層搬運、PyTorch SDPA、專用 LoRA 224 對、Euler 8-NFE、單分支 |
| 權重 | [Lite 清單](../../source/magi2-studio/resources/models-lite.json)中四個非精修檔，合計 94,338,479,424 位元組，逐一校驗。另有 [8-NFE LoRA](../../source/magi2-studio/resources/adapter.json) 197,150,877 位元組。沒有另外載入分鏡助手。 |
| 輸入 | 內建 snowline.png、896×512、目標 5 秒、種子 42、影像及聲音引導皆為 1，GPU 編碼 |
| 安裝來源 | 同帳號的 Stream v1 私有鏡像還原、升級及克隆後實測。不等同於第三方已從公開商店完成租機。 |

## 執行記錄

按順序執行，設備數據由 nvidia-smi 每 0.5 秒取樣，會漏掉更短的尖峰，也可能含其他程序。引擎秒數以 ComfyUI 回傳的執行事件計，與外層任務完成時間分開。禁用節點快取，保留系統頁面快取。每個入口只計一條，未做速度排名。資料去除本次執行路徑與任務編號，原始檔案摘要保留。

[快捷台報告](studio.json)使用 RC3，以第 05 預設只調整秒數。引擎 291.071 秒，提交到輪詢完成 291.786 秒，顯存峰值 15,514 MiB，主存匿名峰值 12,553 MiB。重啟為 RC4 後查到 done，重新下載 1,624,237 位元組與原檔雜湊相同，Range 讀取回 206。無聲匯出回 200，1,543,351 位元組。

[原生 ComfyUI 報告](comfyui.json)採用 RC4 新的第 06 預設。用受保護的原生 API 送圖，透過實際佇列與歷史事件核實。引擎 271.801 秒，提交到輪詢完成 272.787 秒，顯存峰值 15,510 MiB，取樣 545 次。這是同一台機器更新服務後的第二筆測量。兩次的版本和熱身狀態不同，不能據此斷言原生入口更快。

兩個原始 MP4 均為 H.264 + 44.1 kHz 立體聲 AAC，61 幀、12.5 fps、4.88 秒畫面，完整解碼 4.899 秒音訊。逐幀訊號值因解碼環境略有差別，雜湊與幀數一致。檔案能播放不代表音訊內容正確。附上的無聲檔從 RC4 快捷台新端點匯出，與首條原版解碼得到的 61 幀畫面 SHA-256 均為 `87bed92aa3495b457c441338d90c59b4f122617db4f1530c2d73fcc1d267f31e`。原片與無聲版不共用容器雜湊。

## 手動復驗

1. 依 [部署頁](../../docs/LOW_VRAM.md) 核對權重與適配器。RC4 的 [06 配方](../../source/magi2-studio/examples/stream/06-snow-five.studio.json)和 05 相比改了時長、名稱。在原生 ComfyUI 可用 [可編輯畫布](../../source/magi2-studio/examples/stream/06-snow-five.ui.json)。
2. 兩邊佇列空閒後執行以下命令，標籤不可重複。請等服務顯示就緒才測，兩條都會真正出片。
3. 先比對 report 中的模型版別、實卡、驅動、時長、取樣次數、快取事件和雜湊。再看畫面、聽聲音，檢查人物或動物的肢體、遮擋，以及提示詞要求的動作。媒體結構通過只證明能解碼。

```bash
cd /root/magi2-studio
export OMP_NUM_THREADS=8
STUDIO_COMFY_CACHE_NONE=1 ./studio start
./studio status
./studio probe --wait
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --require-no-cache --tag fox
.venv/bin/python tools/benchmark.py examples/stream/06-snow-five.studio.json --require-no-cache --native --tag canvas
```

[96GB 受限對照](../stream-96-cap24/) · [舊 Pro 失敗案例](../pro-pilot/) · [授權](../../NOTICE.md) · Powered by Stability AI

## 最終系統盤獨立還原

2027-01-01，將送審 v2 的 RC4 系統盤保存為 2.06 GB 私有鏡像後，在另一台 4090 D、595.71.05、24,564 MiB、空 50 GiB 資料盤的主機上建立新實例，不重裝依賴。對照 16 個關鍵檔案的組合 SHA-256，與提交 7a03c5d 相符。新工作區起始沒有 Studio 模型、舊任務或已登入的 Studio 會話。原生工作流 00–06 共七套，第 06 節點匯出 12 個，目標尺寸 896×512，5 秒。

- 系統盤含 LoRA。預檢列出四項缺少的模型，94,338,479,424 位元組。預設 50 GiB 資料盤無法直接放下完整權重。此機只做還原，不重複抓取模型。
- 首次啟動時過早請求原生介面回 503。重新啟動並等候引擎就緒後，原生頁面回 200。未登入的工作區請求回 401。無卡或只有空資料盤時，請先檢查工作區狀態，勿重複排入任務。
- 實卡合成算子、224 對 LoRA 結構和 13 組圖的真驗證器檢查通過。快捷及原生入口的色條都為 6,451 位元組，SHA-256 為 `fbac3f8d0c38651305a74fb42180b2fc6e7e34e9d827c3f6e4276cba1074efd8`。這部分沒有執行模型推理。
- JupyterLab 可能恢復多個空終端頁籤。可關閉不需要的頁籤，在左側回根目錄打開 `00-开始使用-MAGI-2.ipynb`，或直接從一個終端執行前述命令。

以上為同帳號私有還原，公開租用須以 [AutoDL 版本清單](https://www.autodl.art/i/feifeibear/MAGI-2-Preview-Distill/MAGI-2-Preview-Stream-8NFE) 實際可選的版本為準。
