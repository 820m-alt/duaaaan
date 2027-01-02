# MAGI-2 Preview Studio 與 MiniMax H3 · GPU 快捷創作

**[先讀正式 GPU 開機與搭配教學](ops/h3-inspect/GPU.md)** · [H3 創作台 1.2](https://github.com/820m-alt/duaaaan/releases/tag/h3-desk-v1.2.0) · [三呆 Preview Stream](docs/LOW_VRAM.md) · [與第三方 H3 面板的差異](ops/h3-inspect/SETTINGS.md)

**AutoDL 鏡像入口**　[H3 創作台 1.2](https://www.autodl.art/i/820m-alt/duaaaan/H3-ComfyUI-Desk-INT8) · [三呆 Preview Stream](https://www.autodl.art/i/feifeibear/MAGI-2-Preview-Distill/MAGI-2-Preview-Stream-8NFE) 。以平台實際可選版本為準。若下拉顯示「無數據」，此時尚不能從該頁直接租用。已備好 ComfyUI 的機器可直接使用本倉庫工具包。兩者的啟動命令和權重各自獨立。

| 用途 | 影片模型與編碼器 | 生成條件 |
|---|---|---|
| MiniMax H3 首幀／雙圖參考 | 剪枝 INT8 ConvRot + 專用 Qwen3-VL-32B NVFP4 AWQ | 已在 5090 和 5090 D 各完成兩次生成。首圖 8 步，雙圖 4 步，需配套 Turbo LoRA |
| H3 其他精度 | 社群 INT4、W6A8、FP8 或 BF16 主模型，文字編碼器獨立切換 | 可查看清單及編圖。請分別評估相容性、顯存和畫質 |
| MAGI-2 Preview 114B | NVFP4 + Qwen3.5-27B + 8-NFE LoRA | 五款單卡出片證據見下表，3090 需要 Ampere 入口 |

**H3 專用鏡像用法**　在 AutoDL 正式開啟 GPU 後連上 SSH，執行 `/root/h3 plan` 和 `/root/h3 check`。缺件先核實使用授權與磁碟，再用 `/root/h3 fetch --source mirrors`，最後 `/root/h3 start`。自有 ComfyUI 的使用者請看[本地安裝和 SSH 轉發](ops/h3-inspect/GPU.md)。此鏡像與三呆的鏡像是兩個入口，請分開選用。

## 三呆 MAGI-2 Preview Stream

[小顯存部署](docs/LOW_VRAM.md) · [安裝技能](skills/magi2-low-vram/SKILL.md) · [3090 簡易入口](ops/stream-ampere/LAUNCH.md) · [多卡分鏡與剪輯](ops/shot-lanes/) · [工作流](source/magi2-studio/examples/stream/) · [本機分鏡實測](evidence/director/) · [技術試片覆核](evidence/pro-pilot/) · [授權](NOTICE.md)

**直接下載**　[基礎安裝工具包](https://github.com/820m-alt/duaaaan/releases/download/preview-stream-kit-v1.1.0/MAGI2-Stream-kit.zip) · [一頁說明](https://github.com/820m-alt/duaaaan/releases/download/preview-stream-kit-v1.1.0/quickstart.pdf) · [五款顯卡離線比較](https://github.com/820m-alt/duaaaan/releases/download/preview-stream-96gb-v1.0.0/Compare-5.html) · [雨夜紙舟與 96GB 實測包](https://github.com/820m-alt/duaaaan/releases/tag/preview-stream-96gb-v1.0.0) · [H3 原生模板及檢查](https://github.com/820m-alt/duaaaan/releases/download/preview-stream-kit-v1.1.0/H3-ComfyUI.zip) · [SHA-256](https://github.com/820m-alt/duaaaan/releases/download/preview-stream-kit-v1.1.0/SHA256SUMS.txt)

工具包供已有 Stream 的機器更新及離線核對。解壓先讀 START.md。全新安裝請看[部署頁](docs/LOW_VRAM.md)。下載包不含預訓練權重。

在同一個 6006 入口編輯三段分鏡、提交任務、查看進度和下載影片，也可以切到原生 ComfyUI。分鏡助手預設離線，可選用已部署的本機 Qwen 相容服務。影片編碼器仍採用該版指定的 Qwen3.5-27B。

**請先選對版本。** 本專案提供 Preview 114B 社群整合。下方有五種單卡的兩個入口實測。現有 3090 安裝請用[獨立的 Ampere 相容入口](ops/stream-ampere/LAUNCH.md)。舊 96 GB Pro 8 步試片[近乎全黑，未通過畫面驗收](evidence/pro-pilot/exposure.json)。正式 482B 為 [獨立研究](research/)，不包含於此工作流。

```bash
git clone https://github.com/820m-alt/duaaaan.git
cd duaaaan
python3 skills/magi2-low-vram/scripts/preflight.py --edition stream --models /path/to/models
```

將最後一行的路徑換成自己的模型目錄。空目錄回報缺件是正常行為。加入 `--verify` 可重算 SHA-256。此工具只讀取本機資訊，不下載、啟動服務或租用 GPU。

### 不想克隆整個倉庫時

下載 [獨立技能 ZIP](https://github.com/820m-alt/duaaaan/releases/download/preview-stream-kit-v1.1.0/magi2-low-vram-1.1.0.zip) 並解壓。進入 `magi2-low-vram`，執行下列指令，路徑可替換。這份包自帶五份版本清單和原創 MIT 授權，只有 Python 標準庫依賴。若已有 AutoDL 鏡像，另加 `--studio /root/magi2-studio`，可以核對該機內置 LoRA。舊 RC4 的同名 ZIP 需要自行指定 Studio，建議改用此獨立版。

```bash
python3 scripts/preflight.py --edition stream --models /root/autodl-tmp/magi2/models
```

[操作指南](docs/LOW_VRAM.md) · [技能源碼](skills/magi2-low-vram/) · [RC4 升級說明](source/magi2-studio/docs/update.md)

**Powered by Stability AI** · 音訊解碼器使用 [獨立條款](source/magi2-studio/licenses/Stability-AI-Community-License.txt)。使用或提供商業服務前核實適用登記與許可。倉庫不含生成權重、實例映像或存取憑證。接續既有實例請先看 [交接手冊](docs/HANDOFF.md)。

## 六套分鏡預設

[直接看雪林雙鏡無聲樣片](evidence/rtxpro6000-stream/fox-pair-silent.mp4) · [原生檢查與第二鏡測量](evidence/rtxpro6000-stream/)

RTX PRO 6000 96GB 已從下方公開 ZIP 安裝六張畫布，並經快捷台 API 實跑 next 接鏡。第二鏡單次引擎 183.942 秒，設備採樣峰值 17,235 MiB。兩鏡總長 9.76 秒，接點在 4.88 秒。原聲有朗讀，已另存無聲樣片。

[下載 Stream 預設包](https://github.com/820m-alt/duaaaan/releases/download/stream-presets-v1.0.0/Stream-Presets.zip) · [安裝說明](ops/stream-presets/INSTALL.md) · [自製分鏡](ops/stream-presets/) · [H3 與三呆的參數對照](docs/H3-to-MAGI2-Stream.md)

已有 Stream 時，先用 quick 檢查構圖，再選 wide 雪林、rain 紙舟、tall 直幅商品或 story 三段動作。next 已用公開雪林樣片尾幀作為第二鏡首幀。每套都有快捷配方、可編輯畫布及原生 API 圖。這是獨立匯入包，未捆綁第三方雲端畫布或模型。

## MiniMax H3 原生創作台

[獨立下載](https://github.com/820m-alt/duaaaan/releases/download/h3-desk-v1.2.0/h3-inspect-v1.2.0.zip) · [獨立工作區與測速](ops/h3-inspect/LAUNCH.md) · [安裝與 SSH 轉發](ops/h3-inspect/DESK.md) · [技能](ops/h3-inspect/SKILL.md) · [選卡和加速](ops/h3-inspect/HARDWARE.md) · [工作流與首圖](ops/h3-inspect/examples/) · [5090 和 5090 D 實測](ops/h3-inspect/evidence/) · [17 種快捷設定](ops/h3-inspect/SETTINGS.md)

已有 ComfyUI 的使用者可安裝原生擴充套件或使用獨立工作區。主模型與編碼器可分別選擇。已有模型庫先核對檔案內容。套件可按 SHA-256 適配不同子目錄與檔名，保留原工作流與權重。

單張 RTX 5090 與 5090 D 均在 ComfyUI 0.50.0 原生環境以 H3 完成首幀與雙參考，分別為 640×640 和 864×480，24 fps、124 幀。下表為提交到輪詢完成的時間，每項僅一次。兩張卡的 I2V 成片雜湊相同，R2V 成片雜湊不同。3090 和 4090 的 H3 仍待實測。

| 32 GB 實卡 | 首幀 8 步 | 雙參考 4 步 | 設備採樣峰值（首幀／雙參考） |
|---|---:|---:|---:|
| RTX 5090 | [79.161 秒](ops/h3-inspect/evidence/i2v-5090.json) | [72.948 秒](ops/h3-inspect/evidence/r2v-5090.json) | 31,827／31,853 MiB |
| RTX 5090 D | [74.603 秒](ops/h3-inspect/evidence/i2v-5090d.json) | [77.147 秒](ops/h3-inspect/evidence/r2v-5090d.json) | 31,827／31,853 MiB |

[兩張原生 H3 工作流、權重檢查工具與六份雲端模板對照](ops/h3-inspect/)獨立提供。H3 與 Preview 的模型、編碼器、蒸餾和授權分開處理。

## 已完成的實體單卡測量

以下五款顯卡只適用於 MAGI-2 Preview Stream。同一個 06 雪林首幀，896×512、目標 5 秒、61 幀、輸出 4.88 秒。點選機型查看配置與限制。

| 實卡 | 快捷任務 | 原生 API | 兩次中較高的設備採樣峰值 | 樣片 |
|---|---:|---:|---:|---|
| [RTX 3090](evidence/rtx3090-stream/) | 355.755 秒 | 303.630 秒 | 15,706 MiB | [無聲 MP4](evidence/rtx3090-stream/fox-silent.mp4) |
| [RTX 4090](evidence/rtx4090-stream/) | 223.119 秒 | 200.156 秒 | 15,890 MiB | [無聲 MP4](evidence/rtx4090-stream/fox-silent.mp4) |
| [RTX 4090 D](evidence/rtx4090d-stream/) | 291.071 秒 | 271.801 秒 | 15,514 MiB | [無聲 MP4](evidence/rtx4090d-stream/fox-silent.mp4) |
| [RTX 5090](evidence/rtx5090-stream/) | 222.263 秒 | 165.241 秒 | 16,072 MiB | [無聲 MP4](evidence/rtx5090-stream/fox-silent.mp4) |
| [RTX PRO 6000](evidence/rtxpro6000-stream/) | 207.486 秒 | 158.534 秒 | 17,919 MiB | [無聲 MP4](evidence/rtxpro6000-stream/fox-silent.mp4) |

時間採引擎事件，表內每項取一筆。[3090 簡便入口複測](evidence/rtx3090-stream/launcher.json) 另錄 290.123 秒，沒有替換表內第一次的結果。節點快取關閉，硬體和熱身狀態有差異，不推算介面加速比。部分樣本有額外人聲，剪輯時可下載無聲副本。

在倉庫根目錄執行 `python3 evidence/build_compare.py --with-pro6000 --rate rtxpro6000-stream=9.88 --out compare.html`，再用瀏覽器開啟 compare.html。需要 ffprobe 和 Python 3.10 以上。離線頁可挑任意兩張實卡逐幀查看，輸入實際時租計算引擎階段的成本。維護者另可安裝 Node.js 並執行 `python3 evidence/verify_compare.py compare.html --with-pro6000 --rate rtxpro6000-stream=9.88` 核對檔案、時間與互動狀態。

[下載可安裝版本](https://github.com/820m-alt/duaaaan/releases/tag/preview-tools-v1.1.0-rc.4) · [操作手冊](docs/LOW_VRAM.md) · [AutoDL 公開頁](https://www.autodl.art/i/feifeibear/MAGI-2-Preview-Distill/MAGI-2-Preview-Stream-8NFE)（以實際可選版本為準）

## 試用 07 雨夜紙舟

[96 GB 實測與樣片](evidence/rtxpro6000-stream/) · [07 快捷台配方](source/magi2-studio/examples/stream/07-rain-five.studio.json) · [07 ComfyUI 畫布](source/magi2-studio/examples/stream/07-rain-five.ui.json)

新版原始碼已加 07。現有 RC4 可單獨匯入 07，使用內置 boat.png。實測為 Preview 114B Stream，沒有設定分配器上限。紙舟原聲沒有遵從純環境聲要求，另提供[後製雨聲版](https://github.com/820m-alt/duaaaan/releases/download/preview-stream-96gb-v1.0.0/Rain-07-ambience-edit.mp4)。

## 先做一支能判斷效果的片

Stream 新工作區會帶入「雪林赤狐」首幀，896×512、目標 5 秒、種子 42、固定 8 次前向。已有草稿不會被覆蓋。確認權重就緒後，點擊生成。ComfyUI 按 W 開 **06 首幀起步**。原生畫布可單獨下載 [06 的節點圖](source/magi2-studio/examples/stream/06-snow-five.ui.json)，快捷台可匯入 [06 的配方](source/magi2-studio/examples/stream/06-snow-five.studio.json)。較早的鏡像以 05 為起點，把時長改成 5 秒。兩種入口都需要配套模型。

[實際無聲樣片與測速記錄](evidence/stream-96-cap24/)來自 96GB 實卡、PyTorch 分配器上限 24 GiB。這組對照中，移除首幀後出現肢體變形和假字幕，480×272 的兩秒文生也未通過。原音可能出現額外人聲。完成的快捷台 H.264 生成任務可另外「下載無聲 MP4」再剪輯，保留原片。單檔上限 256 MiB。

## 現在有什麼

| 路徑 | 內容 | 目前可信範圍 |
|---|---|---|
| [`source/magi2-studio`](source/magi2-studio/) | 可安裝的 Preview Studio，提供快捷創作台、原生 ComfyUI、工作流、任務佇列、SQLite 歷史、CLI 與 API | 含分鏡功能的隔離軟體測試 **269 passed、90 subtests passed**。這組測試不執行完整模型推理 |
| [`ops/preview-transfer`](ops/preview-transfer/) | 同帳號異機間核對 NVFP4 模型與斷點 | 唯讀舊檔、另建新目錄，只有缺段才需要傳送 |
| [`ops/d36`](ops/d36/) | 多版本模型下載、配對與硬連結腳本快照 | 只適用於原本的 AutoDL 資料目錄。進度是快照，使用前必須重查 |
| [`ops/d55`](ops/d55/) | 四個固定 INT8 分片的續傳腳本 | 已有部分分片，尚未在此輪實跑續傳。腳本不含權重 |
| [`evidence/pro-pilot`](evidence/pro-pilot/) | RTX PRO 6000 96 GB 上的一次真實 Pro 技術試片覆核 | 480×272、10 秒、8 步，耗時 70.39 秒，峰值 79,917 MiB。沒有做美學或爆款評測 |
| [`evidence/rtx3090-synthetic`](evidence/rtx3090-synthetic/) | RTX 3090 的真實 CUDA 合成張量檢查 | 此目錄只驗算子，完整推理另見 [3090 實測](evidence/rtx3090-stream/) |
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

預期分支為 `main`，工作樹乾淨，雜湊檢查沒有失敗並以 0 結束。接著可安裝 CPU 和媒體測試依賴。下列指令適用於目前的 main。若使用舊 RC4 標籤的完整原始碼，安裝指令改為 `python -m pip install -r backend/requirements.txt pytest==9.2.0 av==18.1.1 numpy==1.26.4`。

```bash
cd source/magi2-studio
python3.12 -m venv .venv-review
source .venv-review/bin/activate
python -m pip install -r requirements-review.txt
PYTHONDONTWRITEBYTECODE=1 python -m pytest -p no:cacheprovider
```

撰寫時以 pytest 9.2.0 重跑，含 PyAV 18.1.1 與 NumPy 1.26.4 時實測 `269 passed` 與 `90 subtests passed`，未安裝這兩項時略過依賴媒體程式庫的測試。其他 pytest 版本可能以不同方式計算子測試。這個環境只用於軟體審閱，不能拿來生成影片。deactivate 後可刪除 `.venv-review`，它已被忽略。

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
