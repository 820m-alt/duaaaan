# D36 下載協調腳本快照

這些檔案取自已安裝多版本環境的原 D36 AutoDL 資料區，保留原樣供核對。它們不是可移植到新電腦的安裝器，也不會在倉庫或 GitHub Actions 中運行。原機器使用 `/root/autodl-tmp/magi2` 儲存多個版本，`/root/magi2-studio` 是已經佈置好的程式。

| 腳本 | 用途 | 主要條件 |
|---|---|---|
| `start-data.sh` | 用日誌關鍵字決定是否開始基礎、Lite 額外檔、INT8 輔助檔與 FITQ 下載 | 需要原目錄、原安裝及日誌。不是完整健康檢查，不要用來重播未知狀態 |
| `resume.sh` | 寫入時間與網卡位元組標記，視安裝標記啟動安裝，再執行 Pro 核心下載 | 會背景啟動程序，沒有跨所有版本的總鎖 |
| `lite-assets.py` | 只補 Lite 相對 Pro 缺少的兩個檔案，鎖住 `lite/models` | 依賴目前固定清單，成功會印出 `LITE_EXTRAS_VERIFIED` |
| `fitq-assets.py` | 下載固定 FITQ Preview 主模型到 `fitq/models` | 需要 FITQ 空間，成功會印出 `FITQ_PREVIEW_READY` |
| `int8-assets.py` | 將共用檔案硬連結至 INT8 目錄，再下載小型輔助檔 | 需要既有已驗證 Pro 檔案與約 330 GB 總容量門檻，完成印出 `INT8_AUX_READY` |
| `join-models.py` | `support`、`lite`、`check` 三個操作，核對 `.ok` 及大小、搬移共用支援檔或建立硬連結 | 來源組必須完成，互斥鎖應可用。不是下載器 |
| `join-extra.py` | 將獨立完成且驗證過的 FITQ 或 INT8 群組對齊到目標目錄 | INT8 的 `--incoming` 必須在原資料根下。使用真實硬連結，不會把不同檔案系統當成可連結 |

## 上次可見進度

下表是 2027-01-01 11:36 至 11:39 UTC 左右的快照，之後可能增加。它不是目前狀態或可用模型清單。

| 群組 | 上次可見狀態 |
|---|---|
| Pro 主幹固定 24 檔 | 共 135,088,386,849 bytes 已齊。Pro 的不含主幹支援檔已搬到 `models/magi2` 與 `models/vae` |
| Pro refiner | 80.934 至 85.314 GB，檔案尚未完成 |
| Lite | 共用支援檔已見，尚有 Lite 專用檔案未完成，其中 `wan2.2_vae.safetensors` 曾見 16.769 至 17.655 GB |
| FITQ Preview | `magi2_preview_fitq2_ultra.safetensors` 曾見 19.368 至 35.409 GB |
| INT8 輔助檔 | `magi2_refiner_int8_convrot.safetensors` 曾見 5.140 至 10.045 GB |

這台機器在交接檢查時仍以無卡模式運行。若下載仍在推進，不要另開一批相同工作。程序、lock、日誌與檔案三者應一起核對。

## 新電腦如何判定是否能續傳

新電腦只保存腳本，不能訪問原資料盤。先在自己的 AutoDL 控制台登入同帳號，再按 `docs/HANDOFF.md` 的只讀命令查看進度和程序。使用 Go 版 `flock` 工具或 `lslocks` 可再查 lock 持有者，但不要把查看 lock 當成檔案驗證。

只有下列條件全部成立才考慮執行原始 `start-data.sh`。

1. 核實路徑確實是原 D36 的資料目錄，且 `/root/magi2-studio` 的相容版本仍在。
2. 沒有相符下載程序。日誌不是唯一真相，不能只憑「沒有完成字串」就重啟。
3. 知道要補哪個群組，並確認磁碟有新增檔案和暫存所需空間。
4. 遠端腳本與此快照一致，或已人工審閱差異。不要把新克隆中的副本覆蓋原遠端版本。

本倉庫不提供一鍵重啟所有背景任務。`join-extra.py int8 --incoming ...` 要等同層資料完成並核對所有必要檔案，成功會印出 `ALIGNED`。任何 `.part`、長度不符、缺少 `.ok` 或重新驗證失敗的檔案都不可交給 Studio 推論。
