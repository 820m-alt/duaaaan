# MAGI-2 Studio 社群交接倉庫

這裡整理了三呆科技 MAGI-2 的本地部署程式、ComfyUI 與快捷創作介面、量化研究，以及目前可公開核查的測試證據。倉庫網址是 [820m-alt/duaaaan](https://github.com/820m-alt/duaaaan)。

這是進行中的工程交接，還不是完整模型或已驗證的 24 GB 商品。模型權重、AutoDL 執行映像、帳號與私有工作資料沒有上傳。換電腦後，先讀 [交接手冊](docs/HANDOFF.md)，再按 [新電腦恢復指令](#新電腦先做什麼) 核對。

## 現在有什麼

| 路徑 | 內容 | 目前可信範圍 |
|---|---|---|
| [`source/magi2-studio`](source/magi2-studio/) | 可安裝的 Preview Studio，提供快捷創作台、原生 ComfyUI、工作流、任務佇列、SQLite 歷史、CLI 與 API | 打包來源共 265 個檔案。2027-01-01 從公開倉庫全新克隆，後端、介面、請求與工具測試顯示 **226 passed、90 subtests passed**。這組測試不執行完整模型推理 |
| [`ops/d36`](ops/d36/) | 多版本模型下載、配對與硬連結腳本快照 | 只適用於原本的 AutoDL 資料目錄。進度是快照，使用前必須重查 |
| [`ops/d55`](ops/d55/) | 四個固定 INT8 分片的續傳腳本 | 已有部分分片，尚未在此輪實跑續傳。腳本不含權重 |
| [`evidence/pro-pilot`](evidence/pro-pilot/) | RTX PRO 6000 96 GB 上的一次真實 Pro 技術試片與數據 | 480×272、10 秒、8 步，耗時 70.39 秒，峰值 79,917 MiB。沒有做美學或爆款評測 |
| [`evidence/rtx3090-synthetic`](evidence/rtx3090-synthetic/) | RTX 3090 的真實 CUDA 合成張量檢查 | 只驗證量化格式、Triton 解碼與專家路徑的一部分，沒有完成 3090 全模型成片 |
| [`research`](research/) | Preview INT8、INT4 重新打包、正式版 24 GB 配置、SGLang 配置與技術核查 | 包含可審閱原型和配置產生器，缺少必要模型與部分執行環境，不能當成開箱即用產品 |

## 產品邊界

- Studio 已有兩種入口。同一個服務提供表單式快捷創作，也能進入 `/comfy/` 編輯與執行原生節點圖。首次啟動仍要依機型準備足夠的顯存、主存、SSD 和模型資料。
- Pro、Lite、Stream、Compact 與 INT8 是不同的權重與執行路徑。Preview 的 114B 系列不能當成正式版 482B。任一版本都需要按自己的清單驗證檔案。
- INT8 工作流對應 Preview 114B，需要約 148.76 GB 至 158.38 GB 的 Preview INT8 檔案。INT4 儲存實驗先把權重重新打包，運算時再還原到 INT8，並沒有宣稱原生 INT4 矩陣加速。
- 正式版 482B 的 24 GB 方案引用外部作者在 RTX 4090 搭配約 61 GB 主存與高速 NVMe 的結果。本倉庫提供可核查的配置與來源，沒有在本地重現這個結果，也沒有把方案變成已封裝的即時服務。
- 模型與程式分屬不同授權。商業使用、對外託管、發布量化權重与生成素材前，先讀 [NOTICE](NOTICE.md) 和各研究目錄的權利說明。

## 新電腦先做什麼

需要 Git、Bash 和可建立虛擬環境的 Python 3.12。CPU 審閱不需要 NVIDIA 顯卡。若新電腦執行 Windows，建議在 WSL 的 Linux 目錄工作，遠端部署則使用平台提供的 Linux 主機。若 `python3.12 -m venv` 回報沒有 `ensurepip`，先安裝發行版提供的 `python3.12-venv` 套件。

```bash
git clone https://github.com/820m-alt/duaaaan.git
cd duaaaan
git status --short --branch
sha256sum --check --quiet SHA256SUMS.txt
```

預期分支為 `main`，工作樹乾淨，雜湊檢查沒有失敗並以 0 結束。接著可只安裝後端測試所需的小型依賴。

```bash
cd source/magi2-studio
python3.12 -m venv .venv-review
source .venv-review/bin/activate
python -m pip install -r backend/requirements.txt pytest
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider
```

撰寫時以 pytest 9.2.0 重跑，預期包含 `226 passed` 與 `90 subtests passed`。其他 pytest 版本可能以不同方式計算子測試。這個環境只用於軟體審閱，不能拿來生成影片。deactivate 後可刪除 `.venv-review`，它已被忽略。

原 AutoDL 帳號的資料仍留在平台上。新電腦登入同一個帳號，打開容器實例列表，再依 [交接手冊的遠端章節](docs/HANDOFF.md#接回遠端資料) 先做只讀檢查。GitHub 不包含那批資料，也不包含本次使用過的 SSH 密碼。

## 完整檔案導覽

- [新電腦交接手冊](docs/HANDOFF.md)
- [原始安裝、驗證與日常操作](source/magi2-studio/docs/commands-checklist.md)
- [命令列與 HTTP API](source/magi2-studio/docs/api-usage.md)
- [介面、佇列與歷史實作](source/magi2-studio/docs/architecture.md)
- [Docker、掛載、埠口與倉庫發布](source/magi2-studio/docs/container.md)
- [常見問題與資源排查](source/magi2-studio/docs/faq.md)
- [實測範圍總表](source/magi2-studio/docs/verification.md)
- [Pro 技術試片說明](evidence/pro-pilot/README.md)
- [RTX 3090 合成檢查說明](evidence/rtx3090-synthetic/README.md)
- [量化研究索引](research/README.md)

`SHA256SUMS.txt` 覆蓋公開檔案，不含它自己。原始模型、映像與下載進度不受這個清單管轄。
