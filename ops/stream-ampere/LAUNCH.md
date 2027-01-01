# RTX 3090 的私人 Stream 入口

適用於 **已安裝的 MAGI-2 Preview Stream**，包括 v1、v2 映像和已完成 `./studio setup stream` 的新安裝。需要 Linux x86-64、Python 3.12、原有虛擬環境、ComfyUI 0.46.0 和 ND 6e1c64ef。舊安裝若缺少新版工具，請另備當前倉庫或完整 RC4 更新包。不要拿 Lite、Pro 或正式版 482B 安裝冒用。

## 第一次使用

以下在倉庫根目錄執行。先讓原安裝停止寫入，確認舊工作區和原生佇列沒有任務。程式只讀既有環境，不會自動停止舊服務。

```bash
python3 -B ops/stream-ampere/launch.py
```

核對畫面列出的應用、原安裝、ComfyUI、權重來源及新目錄。預檢比對固定程式版本和模型長度，沒有讀取 94 GB 權重做完整校驗。預設優先使用倉庫中的應用程式，舊版安裝通常在 `/root/magi2-studio`，模型通常在 `/root/autodl-tmp/magi2/models`。路徑正確時建立一次。

```bash
python3 -B ops/stream-ampere/launch.py --create
```

如實際路徑不同，兩次命令均加相同參數。以下以已驗證的雙卷模型目錄及完整 RC4 更新包為例。模型目錄中的兩個 VAE 連結須仍能讀取。

```bash
python3 -B ops/stream-ampere/launch.py --create \
  --studio /root/magi2-studio-update --legacy /root/magi2-studio \
  --comfy /root/ComfyUI --models /root/autodl-tmp/verified3090/models \
  --out /root/autodl-tmp/ampere-private
```

- 新安裝可同時用 `--legacy "$PWD/source/magi2-studio" --comfy "$PWD/source/ComfyUI"`。自訂的模型來源必須存在。若尚無模型，省略 `--models`。
- 需要改埠可在建立時加 `--port 6106 --engine-port 8198`。預設為 6006 和 8188。不要讓兩個服務搶同一張卡或同一個埠。
- 新目錄的父目錄須存在、可寫、能執行程式。目標不可存在或放在來源內。建立中斷時請保留現場，確認原因後另選全新目錄。此工具不會覆寫、清理或刪除既有資料。

## 之後只用一個入口

下次登入直接使用 `/root/autodl-tmp/ampere-private/ampere`。下方第一行是可省略的終端縮寫。使用自訂目錄時請按實際位置替換。

```bash
A=/root/autodl-tmp/ampere-private/ampere
"$A" weights --plan
"$A" weights --verify
"$A" doctor
"$A" validate
```

`weights` 單獨執行只預覽。私人目錄初次為空，計畫會列出缺件。核驗時會逐一檢查來源的 SHA-256，把合格檔案連結到私人目錄，並在私人目錄寫校驗標記。第一次校驗可能讀取大型檔案兩遍。若另有配套目錄可用 `weights --verify --reuse /完整路徑`。原有 .part、.parts 不會自動接手，請先在原下載處處理斷點，避免重複抓取。

只有明確給 `--download` 才會透過入口下載。核對模型條款、容量及來源後，僅缺 LoRA 可用 `"$A" weights --download --only adapter`，整批缺件可用 `"$A" weights --download --source cn`。下載到私人工作區，另備約 95 GB 及快取餘量。完成後重跑 `weights --verify` 與 `weights --plan`。啟用私有入口時已關閉網頁權重下載。

有可用 GPU 後逐條執行。先確認 `NVFP4 PASS` 與 `STREAM_LORA_PASS 224`，再啟動服務。等待 `status` 回報引擎連線、節點註冊和權重就緒。色條只驗證流程。

```bash
"$A" gpu-check
"$A" start
"$A" status
"$A" key
"$A" probe --wait
```

只在私人終端查看存取碼。沿用 [Studio 連線指南](../../docs/LOW_VRAM.md)，原生畫布位於 `/comfy/`，按 W 選 06 首幀範例。不要公開 8188。要做對照計時，待兩邊佇列都空閒，停止後以 `"$A" start --no-cache` 啟動，再明確提交 `"$A" benchmark --tag fox` 或 `"$A" benchmark --tag canvas --native`。每次提交會實際生成一段影片並消耗算力。若遇顯存不足，停止服務後可改用 `"$A" start --safe`。

```bash
"$A" history
"$A" stop
```

支援 Studio 的 `probe`、`run`、`get`、`wait`、`save` 和 `cancel` 等操作。使用 `--image` 時請傳絕對路徑，`--save` 或 `--export` 只給新檔名，結果放在私人目錄的 `exports/`。服務的影片與報告分別在 `home/output/` 和 `home/benchmarks/`。不提供重新安裝、切換 INT4、開關雲主機或帳單操作。停止 Studio 後仍要到平台核對算力及儲存計費。

## 可選本機分鏡助手

預設使用離線規則，無須另外安裝語言模型。如果同一台機器已有相容文字服務，在原工作區空閒且服務已停止時，使用以下任一啟動命令。請填該服務真實的模型 ID。僅明確要求改寫時才會把分鏡文字發給指定的本機服務。若只想編輯分鏡可另加 `--portal`，此時不會執行影片生成。

```bash
"$A" start --director qwen2.5:1.5b
# 或使用在 8080 已部署的模型
"$A" start --director Qwen3-8B --director-port 8080
```

這兩條指令不會安裝或自動下載語言模型。已測本地 [Qwen2.5 1.5B 分鏡](../../evidence/director/)，未驗證 8B 推理。若使用同一張卡，生成影片前先從文字服務卸載常駐模型。影片仍要求版本對應的 Qwen3.5-27B 編碼器。

## 保留與測試

入口呼叫同目錄的 [prepare.py](prepare.py) 建立獨立 ComfyUI、ND 相容節點及 Stream runtime。既有 Python、內置 LoRA 和可用模型仍透過連結使用，應用程式仍從指定源碼或 RC4 目錄執行。請保留來源、虛擬環境和雙卷檔案，不要移動私人目錄、公開其內容或把它包入共享映像。程式 SHA-256 核對範圍見 [相容層說明](README.md)。

在本目錄以 `python3 -B -m unittest test_prepare test_launch` 執行離線自測。測試使用臨時檔與替代環境，不啟動服務或發送請求。另在 RTX 3090 24 GB、90 GiB 主存的實機驗收了私人入口，從既有權重到 06 出片，見 [實測說明](../../evidence/rtx3090-stream/) 和 [獨立報告](../../evidence/rtx3090-stream/launcher.json)。這次採用預設分鏡設定，沒有另行載入 8B。
