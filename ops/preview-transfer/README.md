# 跨區只補缺段

只供操作者在自己同一個 AutoDL 帳號、可信的兩台 Linux 實例使用。工具本身只處理本機檔案、二進位標準輸入輸出，不查詢主機、接觸密碼、開關實例或發出網路請求。兩端需有相同的 `bridge.py` 和 Python 3.10+，不需要 GPU。執行時不要有其他程序寫入涉及的模型目錄。

## 先檢查兩個目標卷

本例把主檔與文字編碼器放到資料盤，兩個 VAE 放到獨立系統盤目錄。先以 `df -B1 /root/autodl-tmp /root` 看實際可用量。請同時核對資料盤配額，底層檔案系統空閒量可能高於個人配額。

| 位置 | 模型位元組 | 含 3 GiB 預留的首次可用空間要求 |
|---|---:|---:|
| 資料盤 | 88,075,189,448 | 91,296,414,920 B，約 85.03 GiB |
| 系統盤 | 6,263,289,976 | 9,484,515,448 B，約 8.84 GiB |

若資料盤 130 GiB 已用 41 GiB，剩餘 89 GiB 在此估計下可行，仍須確認系統盤。工具依實際裝置編號合併同卷目錄，只算一次可用量並留一份 3 GiB。兩卷都必須通過判斷，否則停止，不會開始接收模型。跨卷路徑請勿在中斷後變更。若系統盤日後重置、換鏡像或輔助目錄被移動，資料盤的模型連結會失效，請另作備份。

## 適用條件

來源端需要已有經過授權的完整 Stream/Lite 四個檔案。範例假設主模型已有 646 個完整分塊，先用低顯存技能核對，再按實際目標設定 `--min-good`。兩端各用同一個腳本，校驗摘要確認一致。此工具不處理原始媒體、Studio 歷史或任何帳號檔案。若只需要在同一區移機，優先用平台原生的關機資料盤複製。異地傳輸速度和費用因主機而異。

## 一次 SSH 連線

以下放在**目標端的互動終端**，需 Bash 4.1+。兩端腳本位置假設為 `/root/autodl-tmp/bridge.py`。依自己的來源資料盤填寫來源主機與埠，確認 SSH 主機身分。登入認證由本機 OpenSSH 正常透過終端處理。請勿輸入密碼到變數或命令列。

```bash
(
  set +m
  read -r -p '來源主機名，不含用戶名及埠：' host
  read -r -p '來源埠：' port
  [[ $host =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ && $port =~ ^[0-9]{1,5}$ ]] || exit 2
  coproc SOURCE {
    exec ssh -T -p "$port" "root@$host" \
      'python3 -B /root/autodl-tmp/bridge.py send --models /root/autodl-tmp/source/models'
  }
  pid=$SOURCE_PID
  rx=${SOURCE[0]}
  tx=${SOURCE[1]}
  result=0
  python3 -B /root/autodl-tmp/bridge.py receive \
    --existing /root/autodl-tmp/magi2/models \
    --models /root/autodl-tmp/verified-preview/models \
    --aux-models /path/to/separate/volume/vae-cache <&"$rx" >&"$tx" || result=$?
  exec {tx}>&- {rx}<&-
  wait "$pid" || result=1
  exit "$result"
)
```

標準輸出是二進位資料，不加 `-t`、`2>&1` 或 `tee`。兩端的狀態都走標準錯誤。若遠端啟動腳本把歡迎詞寫到標準輸出，協定核對會中止。SSH 中斷時用同一命令重試，保留新目錄中的 `.preview-bridge-v1`。程序會先對已有暫存重新計算分塊摘要。傳輸端不使用任何上一輪的成功標記。

## 接收範圍與容量

- 只接受版本鎖定的 Preview NVFP4 主檔、Qwen3.5-27B NVFP4、Stable Audio Open 及 Wan2.2 VAE。來源端先對全檔及每個 64 MiB 區段計算 SHA-256。只傳 45,088 bytes 的摘要、控制資料及目標需要的區段。從標準流不接收檔名、路徑、外部指令或封存包。
- 舊版 `.part`、`.parts` 只讀。舊紀錄中的每一段須實際比對通過才採用。預設主模型至少沿用 646 段，少於此值會在傳送權重前停止。若紀錄有壞段，先檢查來源、檔案與容量，不要盲目降低門檻。
- 合格 646 段可將主檔傳輸縮至 425 段。視是否含最後一個短段，主檔還需 28.477 至 28.521 GB，三件配套共 22.509 GB，合計約 50.99 至 51.03 GB。假定實際資料傳輸速度 10 MB/s，約 85 分鐘，另計讀盤與校驗。這只是按速度估算，實際跨區測量見下文。未量測 SSH 協定的額外流量。
- 若不帶 --aux-models，四件都在新資料盤目錄，需可用約 90.86 GiB，含一份 3 GiB 預留。舊盤僅餘 89 GiB 時不適合此選項。工具不擴容。請另預估後續推理快取與輸出。
- 新目錄由操作者專用，不能是舊資料的上層或子目錄。固定的最終檔名若存在，只做完整核對，內容不符即停止。新寫的每個區段先核對、寫後同步。四項完整 SHA-256 均通過才用同檔案系統的硬連結逐項發布，以免多占一份空間，不會跨機硬連。發布成功後只移除對應暫存名，不覆蓋舊成品。若檔案系統不支援硬連，暫存仍保留。
- 本工具不寫 Studio 的 `.ok`，也不傳精修模型或蒸餾 LoRA。雙卷模式完成後，在已安裝的 Studio 目錄執行以下命令，讓 Studio 自行重算 SHA-256、建立兩個已驗 VAE 軟連結和四件的校驗標記。此命令不下載權重。單卷模式請刪去 --reuse 與其目錄。使用 Stream 另確認內置或外置 LoRA。生成時務必讓 Studio 的 WEIGHTS_DIR 指向新模型目錄。

```bash
MAGI_EDITION=lite ./studio weights --root /root/autodl-tmp/verified-preview/models --reuse /path/to/separate/volume/vae-cache --verify
```

## 離線驗證

`python3 -B -m unittest -v test_bridge` 共 20 項測試，僅使用本機合成資料和匿名雙向管道。獨立卷的限額以模擬方式檢查。Bash 範例是可移植的示意。實測使用兩端已裝好的 Studio Python，並驗證 SSH 主機指紋。


## 兩台無卡機的跨區記錄

2027-01-01 UTC，從西北 B 區傳往內蒙 B 區。接收端原資料盤容量 130 GiB，系統盤 30 GiB，按上面的雙卷方式部署。只有兩個 VAE 另放系統盤。沒有釋放實例、擴容或更改既有部分檔。

| 項目 | 位元組 |
|---|---:|
| 主模型表面長度 | 71,829,599,560 |
| 逐段比對後沿用的 646 個區段 | 43,352,326,144 |
| 剩下的 425 個主模型區段 | 28,477,273,416 |
| 文字編碼器和兩個 VAE | 22,508,879,864 |
| SSH 傳送與接收的權重資料量 | 50,986,153,280 |
| 目標端四個檔案總計 | 94,338,479,424 |

首輪嘗試因遠端預設 Python 不合需求在傳送權重前停止。改用虛擬環境絕對路徑後，從 14:50:23 到 18:16:15，共 3 小時 25 分 52 秒，包含來源端全檔及分段雜湊、舊檔區段核對、搬入新目錄、網路傳輸與接收端全檔驗證。傳送和接收返回碼都為 0。傳輸期間讀取計數的增量約 4.7 MB/s，僅為這兩台機器的觀察。此結果不代表 GPU 推理速度。兩卷最終分別剩約 7.2 GiB 和 23 GiB。舊檔仍保留，創作時要檢查快取和成片空間。另用 Studio 於 18:16:25 至 18:21:37 UTC 重驗並連結兩個 VAE，missing 與 unverified 均為空。使用這批檔案完成了 [3090 雙入口實測](../../evidence/rtx3090-stream/)。

## 只讀分塊核對

以下工具只讀資料，會輸出 JSON，不會修改模型或傳輸檔案。先在有完整 NVFP4 主模型的電腦執行第一個命令，保存標準錯誤中顯示的摘要。在另一台機器使用該摘要與參照表。兩邊要使用相同的受信任清單。避免對正在寫入中的檔案計算摘要。

```bash
python3 verify_ranges.py --full /path/to/model.safetensors > blocks.json
python3 verify_ranges.py --part /path/to/model.safetensors.part \
  --catalog blocks.json --catalog-sha256 SHA256_FROM_SOURCE > comparison.json
```

`valid_blocks` 和 `missing_blocks` 是比對後的結果。查 `bad_recorded_offsets` 可找出記錄過但已損壞的區段，查 `recovered_offsets` 可找到舊表漏記的有效內容。退出碼 0 代表全檔驗證通過，1 表示尚有缺段，2 代表輸入或讀取失敗。舊表缺失時不自動重寫。核對工具與雙向傳輸工具可分別使用。
