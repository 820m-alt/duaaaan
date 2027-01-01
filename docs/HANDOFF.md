# 新電腦交接手冊

**後續更新**　已完成 [3090 配合 Ampere 相容層](../evidence/rtx3090-stream/)、[普通 4090](../evidence/rtx4090-stream/)、[實體 4090 D 首幀實測](../evidence/rtx4090d-stream/)、[5090 首幀實測](../evidence/rtx5090-stream/)、[RTX PRO 6000 96 GB 未設限額測試](../evidence/rtxpro6000-stream/) 和 [96 GB 受限對照](../evidence/stream-96-cap24/)。舊 Pro 試片複核為近黑。從 [部署頁](LOW_VRAM.md) 開始。以下為歷史交接點，不能直接拿它估計現在的連線、餘額或下載狀態。

交接檢查時間為 2027-01-01 11:54 UTC。以下區分已上傳的靜態檔案與留在 AutoDL 的動態資料。遠端進度會隨下載改變，不能把本頁當成即時監控。

## 倉庫與執行範圍

公開倉庫是 <https://github.com/820m-alt/duaaaan>，預設分支 `main`。原始工作目錄與 AutoDL 實例不會一起搬移。新電腦只要有這個倉庫、自己的 GitHub 授權和原先的 AutoDL 帳號，就能繼續審閱、開發與遠端維護。

| 層次 | 所在位置 | 搬移後要做的事 |
|---|---|---|
| 軟體、文件、小原型、測試證據 | GitHub 倉庫 | 克隆後核對 SHA-256 |
| 模型權重、續傳分片與執行環境 | AutoDL 原帳號的資料盤 | 登入控制台核對，不經 GitHub 搬運 |
| 5.4 GB Linux 執行映像 | 原工作機的 `outputs/` | 不在本次公開移交，需要時另行備份或重建 |
| 帳號憑證、SSH 金鑰、任務資料與會話 | 原帳號或本機 | 不公開。換電腦後自行登入和更換曾外流的密碼 |

Studio 的目標平台是 Linux x86-64。CPU 克隆只用來讀程式和跑輕量測試。真正生成影片需要合適的 NVIDIA GPU、驅動、記憶體、磁碟及已驗證權重，詳見來源目錄的 `docs/commands-checklist.md`。

## 在新電腦恢復本地副本

先安裝 Git、Bash 與 Python 3.12。Windows 使用者可在 WSL 的 Linux 家目錄執行下面命令，避免換行與執行權限差異。

```bash
git clone https://github.com/820m-alt/duaaaan.git
cd duaaaan
git remote -v
git status --short --branch
sha256sum --check --quiet SHA256SUMS.txt
```

預期 `origin` 指向自己的公開倉庫，分支為 `main`，工作樹沒有未提交變更，校驗命令沒有輸出且結束碼為 0。若之後在另一台電腦修改再推送，先用自己的 GitHub 帳號重新登入，不要把憑證寫入檔案。

```bash
git switch main
git pull --ff-only
git config user.name
git config user.email
```

前兩條預期已是最新或快進成功。後兩條要顯示新電腦自己的提交身分，未設定時用 `git config --global` 設定自己的名稱和 GitHub 地址。

### 不用 GPU 就能重跑軟體測試

```bash
cd source/magi2-studio
python3.12 -m venv .venv-review
source .venv-review/bin/activate
python -m pip install -r requirements-review.txt
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider
```

若系統的 `python3.12 -m venv` 回報 `ensurepip is not available`，先安裝發行版的 `python3.12-venv` 套件。2027-01-01 從公開倉庫全新克隆，再用 Python 3.12、鎖定的後端依賴及 pytest 9.2.0 重跑，結果是 **226 passed、90 subtests passed**，只有依賴的棄用警告。其他 pytest 版本可能以不同方式計算子測試。這裡檢查後端、佇列、請求驗證、工作流與工具行為，沒有下載模型，也不等於實際 GPU 成片。完成後可執行 `deactivate`。`.venv-review`、快取與執行產物都在忽略清單。

## 接回遠端資料

登入 <https://www.autodl.com/console/instance/list>，使用與原工作相同的 AutoDL 帳號。控制台顯示的是帳號下的實例，不需要本次舊電腦的 SSH 登入密碼。需要 SSH 時，從控制台重新複製自己實例目前的主機、埠口和密碼，只輸入到本機終端或密碼提示。舊連線資料已出現在私人對話，不應在公開文件或新機器命令歷史中保留密碼。

本次交接時有兩台與資料延續特別相關的機器。

| 工作標記 | 位置與用途 | 控制台所見 | 已保存的內容 |
|---|---|---|---|
| D36 | 原本的多版本下載協調機 | 檢查時以 **無卡模式運行中** | 資料盤原生生態、Pro 基礎支援檔與多個部分下載。適合接續，不能當成全部完成 |
| D55 | INT8 分片下載機 | 檢查時已關機 | `/root/autodl-tmp/INT8-shards` 約 113.65 GB，未完成。關機不會把資料搬到 GitHub |

其他已關機的測試機不是恢復工作的必要條件。平台控制台在交接時提示，連續關機 15 天會釋放實例並清除資料。釋放或刪除實例是不可逆的，操作前先備份。停止 GPU 運算與保存資料是兩件事，資料盤可能持續計費。本次沒有充值，之後的費用由實際持有者按控制台結算，GitHub 移交不代表結束計費。

### 先做只讀核查

透過控制台進入原機器的 Jupyter Terminal。以下命令只讀當下狀態。不要在不知道路徑是否仍相同時套用舊腳本。

```bash
date -u
hostname
df -h /root/autodl-tmp
pgrep -af '[t]ools/models.py|[f]etch-int8-4.py|[l]ite-assets.py|[i]nt8-assets.py|[f]itq-assets.py' || true
```

預期看到目前 UTC 時間、主機名和資料盤容量。程序清單若為空表示沒有相符的下載程序，若有一行或多行要先記錄再去重。不要把 `grep` 指令本身或 Studio 的推理解釋為權重下載。

在原 D36，於同一終端再讀進度尾端。

```bash
tail -n 5 /root/autodl-tmp/magi2/logs/fetch.log
tail -n 5 /root/autodl-tmp/magi2/logs/lite.log
tail -n 5 /root/autodl-tmp/magi2/logs/int8.log
tail -n 5 /root/autodl-tmp/magi2/logs/fitq.log
cat /root/autodl-tmp/magi2/models/.progress.json
```

預期有下載器進度、檔名、已完成位元組或錯誤訊息，`.progress.json` 應是可解析的 JSON。日誌可能已輪替或不存在，缺少一個日誌不能證明模型齊全。完成狀態以原工具重新驗證每個固定檔名、大小及雜湊為準。

在原 D55 查看已取回的部分。

```bash
du -sh /root/autodl-tmp/INT8-shards
find /root/autodl-tmp/INT8-shards -maxdepth 3 -type f \
  -printf '%s %p\n' | sort -k2 | tail -n 30
```

預期看到 `diffusion_models/` 的三個主模型分片與 `text_encoders/` 的量化文字模型，也可能看到下載器的臨時或中繼檔。最後一列出現於 113.653 GB 附近是上次觀察，不是驗收標準，也不能把 `.part` 改名為成品。

### D36 的續傳邊界

`ops/d36/` 是原機器協調腳本的原樣快照，目錄裡有用途表。這些程式硬編碼 `/root/autodl-tmp/magi2`、`/root/magi2-studio` 和原安裝結構。新電腦的克隆路徑不同，因此不能雙擊或直接在本機執行。

只有確定仍在使用原 D36、遠端程式與快照相符、日誌沒有互相矛盾、沒有下載程序佔用相同目標，而且資料盤有餘量時，才考慮在原機執行相應協助程式。`start-data.sh` 靠日誌字串分流，並非完整的鎖與健康檢查，不提供無條件重啟口令。若控制台顯示仍在無卡下載，先讓它繼續，不重送。若狀態已改變，部署一次已驗證的 `./studio weights` 命令通常比直接重播全部舊協調腳本容易核對，但必須先確認 edition 和目標目錄，不能把不同版本混在同一安裝。

### D55 的條件式續傳

`ops/d55/fetch-int8-4.py` 固定了兩個來源倉庫、修訂、四個檔案與 SHA-256，總長 143,477,554,815 bytes。它只負責把現有 `/root/autodl-tmp/INT8-shards` 續傳完成，自帶非阻塞 `.fetch.lock`、磁碟總容量門檻、八個下載連接與最後全檔驗證。它不會安裝引擎、開卡或下載其餘配套檔。

這次只取回原腳本並保存，沒有重新執行續傳，因此下列是條件式恢復方法，不是已重新的效能驗證。先完成上方只讀手動檢查，確認是原 D55、無相符下載程序、仍為 RTX PRO 6000 環境所需的無卡模式，且 `/root/magi2-studio/tools/models.py` 存在。把腳本上傳成獨立的新名稱，避免覆蓋未知版本。

```bash
scp -P PORT ops/d55/fetch-int8-4.py root@HOST:/root/autodl-tmp/handoff-fetch-int8-4.py
ssh -p PORT root@HOST
cd /root/autodl-tmp
python3 -u handoff-fetch-int8-4.py
```

把 `HOST` 和 `PORT` 換成控制台目前顯示的值。預期下載器續寫現有分片，失去的位元組會補回，最後印出 `4_VERIFIED` 並以成功結束。`.fetch.lock` 能阻止第二個實例同時使用同一目錄，遇到 `BlockingIOError` 或 lock 失敗時不要繞過。拿到 `4_VERIFIED` 也只表示這四片完整，其他輔助檔仍要各自驗證。

## 在新 GPU 主機部署

原有 D36 已安裝過多個上游，不需要再解壓覆蓋。以下只供全新且乾淨的 Linux GPU 主機使用。先閱讀 Preview 與目標元件的權利說明，再把自己的 Clone 中固定版本安裝到新的 `/root/magi2-studio`。

```bash
cd /root
git clone https://github.com/820m-alt/duaaaan.git magi2-handoff
test ! -e /root/magi2-studio
cp -a /root/magi2-handoff/source/magi2-studio /root/magi2-studio
cd /root/magi2-studio
python3 --version
nvidia-smi --query-gpu=name,memory.total,memory.free,driver_version,compute_cap --format=csv
df -h /root /root/autodl-tmp
```

預期 Python 為 3.12，GPU 查詢只在真的開了卡後成功，資料盤有足夠空間。AutoDL 通常用含有 Python、Git、PyTorch 的基礎映像，不要選 TensorFlow、JAX 或 Paddle。原專案的安裝器會建立自己的環境。每種 edition 用不同安裝目錄或全新主機，不要把 Pro 的環境改成 Lite 後繼續共用。

```bash
cd /root/magi2-studio
./studio setup pro
./studio doctor
./studio weights --plan --refiner
```

Pro 是 Preview 96 GB 路線。Lite、Stream、Compact、INT8 分別改成 `setup lite`、`setup stream`、`setup fitq`、`setup int8`，對應要求見 `docs/commands-checklist.md`。`doctor` 與 `weights --plan` 會列出環境、缺檔和容量。這裡沒有執行下載或接受模型授權。確認目標、空間和權利後，才按該 edition 的說明下載。模型與映像不屬於 Git Clone。

## 啟動、圖形介面與自檢

在已安裝且權重驗證完成的遠端專案執行。

```bash
cd /root/magi2-studio
./studio start
./studio status
./studio key
```

`status` 應逐步回報管理服務與推理引擎。首次載入可能先看到尚未連線。`key` 是個人存取碼，只在私有終端輸入，不能貼到 Issue、文件或截圖。然後在自己的新電腦開另一個終端，使用控制台目前的 SSH 值建立隧道。

```bash
ssh -N -p PORT -L 127.0.0.1:6006:127.0.0.1:6006 root@HOST
```

保持該視窗，瀏覽器打開 <http://127.0.0.1:6006>。快捷創作台可填描述、設種子與首幀、提交任務、看進度及歷史。點上方 ComfyUI 或打開 <http://127.0.0.1:6006/comfy/> 進入原生畫布，按 W 選 MAGI-2 Studio 工作流。不要把未鑑權的引擎 8188 直接暴露到公網。

```bash
./studio validate
./studio gpu-check
./studio probe --wait
```

`validate` 靜態核對工作流，合成 GPU 檢查不載入完整模型，`probe` 生成的是自檢色條與靜音軌。三者都不能證明某次付費生成的效果或速度。只有檔案與引擎就緒才執行真實推理。

```bash
./studio run --prompt '雪地里一只赤狐狸向右缓步行走，近处有踩雪声，远处有松涛，无配乐。' --preset draft --seed 42 --wait
./studio history
```

這條 Pro draft 首次執行會讀入大型權重，耗時依機型、快取與樣式而異，不能用本次 96 GB 的結果推廣到 24 GB。完成後用 `history` 找到任務，下載或備份影片。結束時先確認佇列已完成或取消，再停止本站程序。

```bash
./studio cancel 任務編號
./studio stop
./studio status
```

第一條只有在中止某個已知任務時才需要。最後一條應顯示服務不再運行。下載器用獨立背景程序啟動時不隨 `studio stop` 一起結束。停止實例或 GPU 要再回自己的 AutoDL 控制台處理，保留資料時不要按釋放。

## 品質與後續方向

本倉庫已保存一個真實 Pro 有聲短片試片，其原始數據在 `evidence/pro-pilot/`。它證明當時環境能完成該次輸出，未經人眼品質評分或大量對照，不能稱為最佳模型、爆款保證或 24 GB 完成版。

RTX 3090 舊 synthetic 目錄的兩個 JSON 只證明合成張量能執行部分實際 CUDA 路徑。8 至 12 GB 的 Stream 方案和正式版 24 GB 配置應分開評估。低顯存通常以更多主存、高速順序讀取、較低解析度或更多離線步驟換取空間，不能靠改檔名或把 16 步數字縮小就當成同等畫質。後續若做可上架的量化版本，至少補齊目標卡的完整成片、音畫同步、重複冷啟動、許可、安裝時間、記憶體峰值與同條件品質對照，再談速度或宣傳。
