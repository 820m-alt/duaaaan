# D55 的四片 INT8 續傳腳本

`fetch-int8-4.py` 是從原 D55 取回的原樣工具，目標目錄固定為 `/root/autodl-tmp/INT8-shards`。它引用原機 `/root/magi2-studio` 的 `tools.models.Fetch` 與 `match`，以 `MAGI_EDITION=pro` 載入固定檔案紀錄。腳本未嵌入權重或憑證。

| 來源修訂 | 檔案 | 固定長度，bytes |
|---|---|---:|
| `appmana/MAGI-2-preview-int8`，`14bd09837669a3921cb4c7d530ab5c20085d4097` | 主模型第 1 片 | 42,164,140,185 |
| 同上 | 主模型第 2 片 | 42,145,020,019 |
| 同上 | 主模型第 3 片 | 31,239,344,872 |
| `appmana/Qwen3.5-27B-int8`，`a266f9737edfef5faf6bcac207b5ae3a27406ec9` | 量化文字模型 | 27,929,049,739 |

四片合計 **143,477,554,815 bytes**。腳本以非阻塞方式取得 `.fetch.lock`，設定八個下載連接、22 次重試與國內來源，要求所在檔案系統總容量至少 150 GiB，最後逐片核對錄入的 SHA-256。總容量檢查不是剩餘空間檢查，不能代替 `df`。它只補這四片，不含精修權重、音訊模型、VAE 或其他配套。

## 上次狀態

原 D55 在交接時已關機，最後進度約 113.653 GB。這是歷史觀察，不是執行本腳本後的結果。此輪只把腳本取回，沒有實跑新的續傳，所以效能、特定當下的續傳輸出及後續可否直接載入都尚未重新驗證。

新電腦不能直接執行這個腳本。先在自己的 AutoDL 控制台確認 D55 的狀態，按 `docs/HANDOFF.md` 檢查程序和分片。確認為原機器、需要續傳、無重複程序且配套工具存在後，可把公開腳本另存成遠端的新檔名再執行。

```bash
scp -P PORT ops/d55/fetch-int8-4.py root@HOST:/root/autodl-tmp/handoff-fetch-int8-4.py
ssh -p PORT root@HOST
cd /root/autodl-tmp
python3 -u handoff-fetch-int8-4.py
```

`HOST`、`PORT` 換成控制台所示值。預期下載器沿用已有分片位元組並寫完缺少部分，最後印出 `4_VERIFIED`。若已有程序持有該目錄的鎖，不要刪 lock 或換目錄繞過。實跑成功後再用原專案的 INT8 清單驗證全部配套檔。
