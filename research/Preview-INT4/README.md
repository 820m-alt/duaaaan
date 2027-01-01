# MAGI-2 Preview 114B 專家層 INT4 儲存實驗

這個工具可把已下載的 Preview ConvRot INT8 三片模型另存為約 **67.99 GB** 的 G16 檔案，保留原始三片。運算時，CPU 按需還原單個專家頭的 INT8 權重，再交給 HiddenSwitch 的 W8A16 路徑。它會產生量化誤差。先保留原 INT8 版作基準。分發前請閱讀[來源與授權](NOTICE.md)。

**0.1.1 已驗證**　兩種 CPU 後端在遠端 Linux x86-64 主機編譯並通過 20 項單元測試。RTX PRO 6000 Blackwell（96GB）已通過單頭合成資料的 CUDA 回歸。其他已驗項目有真實權重片段、跨片重打包、合成小模型、HiddenSwitch 節點註冊與原生/API 工作流檢查。全量模型的顯存與成片品質另以完整推理為準。此工具不宣稱原生 INT4 矩陣乘法或特定卡型的加速。

0.1.0 的 CUDA 單頭檢查可能受原生 scatter 加法順序影響。請使用 0.1.1，檢查會在獨立進程內啟用確定性計算，仍保留相同的相對誤差門檻。權重格式和編碼器均未變更。

[實測方法與數據](EXPERIMENT.md)涵蓋 534,773,760 個公開 INT8 數值及 2 個完整專家頭。[容量、費用與驗收](OPERATIONS.md)列出轉換成本、記憶體規劃和停止方式。

## 準備環境

- 僅識別 [AppMana 的 Preview INT8 ConvRot](https://huggingface.co/appmana/MAGI-2-preview-int8/tree/14bd09837669a3921cb4c7d530ab5c20085d4097) 這個固定修訂。三個分片和原始索引放在同一個資料夾。工具全程讀本地檔案，不下載權重。
- Linux 64 位元、Python 3.12、GCC、libgomp、NumPy。重打包本身不需要 GPU、Torch、管理員權限、帳號或金鑰。原片需有讀權限，測試資料夾需有寫權限。原機已有完整三片時，額外至少預留 70.14 GB，實際建議多留 80 GB 以上給大模型與暫存。
- Comfy 節點與單頭測試使用 [HiddenSwitch 0.50.0.4](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/tree/bbd354d4a59212c8a725d03437cf9ea38a0f390e) 專用環境。目標 GPU 依賴是 Torch 2.12.1+cu130、TorchVision 0.27.1+cu130、Triton 3.7.1、comfy-kitchen 0.2.45、safetensors 0.8.0。CPU 實測使用 2.12.1+cpu。依賴版本見 [GPU 鎖定清單](requirements-cu130.txt)。
- 最簡便的做法是使用已裝好的獨立 INT8 引擎環境。現有 Studio 服務的自檢目錄只允許其自有插件，本工具另建全新的 Comfy base。請勿把實驗節點放進原本的 `engine-int8/custom_nodes`。
- 現有 Studio 的下載目錄如有不同，調整下列變數即可。兩個終端都在解壓後的工具根目錄執行，變數用同一組值。請使用有足夠空間的本機 SSD。測試時避免並行執行另一個推理服務。

```bash
export STUDIO=/opt/magi2-studio
export STORE=/data/magi2
export MODELS="$STORE/models"
export SRC="$MODELS/diffusion_models"
export PACKED="$STORE/preview-g16"
export LAB="$STORE/comfy-s4-lab"
export PY="$STUDIO/.int8-venv/bin/python"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OTEL_SDK_DISABLED=true
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
```

若僅需離線轉換，可在本工具的獨立 CPU 環境執行下列三行。切回 Comfy 測試前把 `PY` 換回上方的 HiddenSwitch Python。安裝依賴這一步需要可用套件來源，或自行指定本地 wheel 目錄。

```bash
python3.12 -m venv .venv-codec
export PY="$PWD/.venv-codec/bin/python"
"$PY" -m pip install -r requirements-cpu.txt
```

若沒有已安裝的專用引擎，可另建隔離的 x86-64 GPU 環境。以下假設 `FORK` 指向現有本地源碼，這些指令不會下載權重。安裝前請確認可使用相應軟體來源和主機驅動。

```bash
export FORK=/opt/hiddenswitch-comfyui
test "$(git -C "$FORK" rev-parse HEAD)" = bbd354d4a59212c8a725d03437cf9ea38a0f390e
python3.12 -m venv .venv-s4-comfy
export PY="$PWD/.venv-s4-comfy/bin/python"
"$PY" -m pip install --index-url https://download.pytorch.org/whl/cu130 torch==2.12.1+cu130 torchvision==0.27.1+cu130
"$PY" -m pip install -r requirements-cu130.txt "$FORK"
"$PY" -m pip check
```

## 1. 不用權重就能先做 CPU 自檢

```bash
sha256sum --check --quiet SHA256SUMS
"$PY" src/compile_cpu.py
PYTHONPATH="$PWD/src" "$PY" -m unittest discover -s tests -v
"$PY" src/preview_s4.py profile
```

預期兩種 CPU 後端都顯示 OK。編譯產生本機用的 `build/s4_native.so` 與通用版本。每次換 CPU 平台或機器先重新編譯，避免攜帶其他主機的指令集。profile 只讀隨包附帶的三段檔頭，G16 預計三片共 67,985,087,852 bytes。全套 CPU 單元測試不需要原模型。

## 2. 在真正重打包前，先測單頭

```bash
"$PY" src/preview_s4.py plan --src "$SRC"
"$PY" src/preview_s4.py pilot --src "$SRC" --threads 4 --iterations 3
"$PY" src/smoke.py --device cpu --tmp-dir "$STORE"
```

plan 驗證固定索引、三片長度、檔頭與量化標籤，pilot 讀取第 20 層第 5 頭的本地資料，測 CPU 吞吐和推算純編碼工時。完整 SHA-256 會在 pack 時檢查。smoke 需要 HiddenSwitch Python，預設產生合成權重並在臨時目錄內測試。預期 `ok=true`、`original_head_views_match=true`、`relative_l2=0`。

具備單卡 CUDA 裝置存取權且已獲准使用該機器時，再於該主機執行下一段。選第一張可見 GPU，先以合成權重測試，再用本地單頭。每次臨時資料約 400 MB，程式結束時清理。

```bash
export CUDA_VISIBLE_DEVICES=0
"$PY" src/smoke.py --device cuda --tokens 128 --token-chunk 64 --tmp-dir "$STORE"
"$PY" src/smoke.py --device cuda --src "$SRC" --tokens 512 --token-chunk 256 --tmp-dir "$STORE"
```

兩次均須通過。這裡比較的是**相同還原 INT8 數值**的原生前向及逐頭前向，CUDA 的輸出相對 L2 與重跑差異上限均為 0.001，屬於接入回歸門檻。輸出包括首次與第二次執行時間和本進程 Torch 峰值。若 Triton、型別、驅動或精度不匹配，先停下排除。此測試無法判斷影片品質。

## 3. 轉換到新資料夾，再自檢

```bash
"$PY" src/preview_s4.py pack --src "$SRC" --out "$PACKED" --group 16 --mode fit --threads 4
"$PY" src/preview_s4.py verify --src "$PACKED"
```

pack 先驗證可用空間與原始三片完整 SHA-256，逐片轉成三個 `.s4store`。輸出附 `s4store.json`、`ORIGIN.txt`、模型授權。資料保留在臨時資料夾，三片齊備才一起改名。輸出目錄已存在會拒絕執行，不會覆寫原始檔案。verify 重新讀取三片做雜湊與結構比對。若已在 GPU 主機，可隨後用實際壓縮包做單頭測試。這條額外測試也會完整掃描三片。

```bash
"$PY" src/smoke.py --device cuda --bundle "$PACKED" --tokens 512 --token-chunk 256 --tmp-dir "$STORE"
```

## 4. 接入原生 ComfyUI

下面兩個載入器都輸出一個 `MODEL`。新節點只接受 G16 fit。它不支援專家 LoRA、動態補丁、訓練、模型匯出、多卡或流水線分片。

| 用途 | class_type | 本地輸入 | 核心參數 |
|---|---|---|---|
| 原始 INT8 基準 | `UNETLoader` | `$MODELS/diffusion_models/magi2_preview_int8_convrot.safetensors.index.json` 和三片原檔 | `unet_name` 為索引檔名，`weight_dtype=default` |
| 逐頭 G16 實驗 | `Magi2PreviewS4PagedLoader` | `$PACKED/s4store.json` 和三片 `.s4store` | `s4_bundle=preview-g16`、`threads=4`、`token_chunk=512` |
| 另行還原到 W8 檔案 | `UNETLoader` | 另一個全新模型根目錄下的 `diffusion_models/magi2_preview_s4_to_i8.safetensors.index.json` | 還原後的索引檔名、`weight_dtype=default` |

```bash
"$PY" src/install_node.py --base "$LAB"
"$PY" src/launch_hidden.py check --base "$LAB" --models "$MODELS" --device cpu --port 8204
```

第一行只能用全新的實驗目錄。第二行在 127.0.0.1 啟動一次隔離的 HiddenSwitch，檢查兩個載入器的 `/object_info` 後自行停止。正常會列出兩個 class 名。此步沒有載入模型。

只在準備好 GPU 測試時，讓以下命令在前景執行。啟動器會指定 `PREVIEW_S4_ROOT`、`PREVIEW_S4_ENABLE_CUDA=1` 和預設 `PREVIEW_S4_IO=map`。在這個版本，直接打開 `--disable-all-custom-nodes` 會讓 fork 提早返回，實驗插件也無法載入。啟動器要求全新的專用插件目錄，保留原本 Studio 服務目錄不動。

```bash
CUDA_VISIBLE_DEVICES=0 "$PY" src/launch_hidden.py serve --device cuda --base "$LAB" --models "$MODELS" --bundle "$PACKED" --port 8204
```

遠端機只監聽回環。用既有 SSH 通道將 8204 轉到本機，瀏覽器打開本地對應端口，拖入 `examples/paged.ui.json`。原始基準圖為 `examples/native.ui.json`。也可在第二個終端執行下方 CLI。inspect 只查本機節點，submit 才提交一個試驗工作。請勿讓基準與實驗圖同時排隊，記憶體比較時分開重啟兩次並使用相同環境。

```bash
"$PY" src/run_example.py inspect --variant paged --port 8204
"$PY" src/run_example.py submit --variant paged --port 8204 --wait-seconds 1200
```

程式使用固定測試圖，目標 480×272、2 秒、8 步、seed 42。[官方 Preview 文檔](https://huggingface.co/sand-ai/MAGI-2-preview)描述的標準片長為 10 秒，這個短片設定屬於本 fork 的回歸測試參數。等候逾時只停止查詢，不取消工作，也不關閉租用實例。用 `"$PY" src/run_example.py status --job JOB_UUID --port 8204` 查同一工作，避免重複提交。輸出在 `$LAB/output/S4Lab/paged/`。原生基準改選 `--variant native`，需要保留原本的三片和原始索引。比較完整流程需另有 Qwen、Turbo VAE 與合法取得的音訊模型，詳見 [運行條件](OPERATIONS.md)。

試驗完畢，先確認沒有產生中的任務，再在服務前景終端按 Ctrl+C。只有看到 `Isolated server stopped.` 才表示本工具已關閉服務。電腦關機、計費和磁碟費用由租用平台控制。

## 5. 原有工作流轉接

```bash
"$PY" src/rewrite_graph.py --input "$STUDIO/examples/int8/01-text-draft.api.json" --out "$STORE/test-s4.api.json"
"$PY" src/rewrite_graph.py --input "$STUDIO/examples/int8/01-text-draft.ui.json" --out "$STORE/test-s4.ui.json"
```

只替換一個指向原始 Preview 索引的預設 UNETLoader。其他模型、精修節點、取樣參數和連線保持原狀。已存在的輸出檔會被拒絕。圖生影片須把參考圖放到新 base 的 input 目錄。

## 6. 選用的離線還原

只有確實需要傳統 UNETLoader 且擁有額外約 118 GB 可用空間時，才執行下列命令。新模型根與原始模型根分開。還原後有資訊損失，恢復的是 W8 形式，無法逐位還原原始權重。

```bash
export RESTORED="$STORE/restored-s4-models"
mkdir "$RESTORED"
"$PY" src/preview_s4.py restore --src "$PACKED" --out "$RESTORED/diffusion_models" --threads 4
"$PY" src/rewrite_graph.py --input examples/native.api.json --out "$STORE/restored.api.json" --restored
```

需要載入其他元件時，另把合法取得的 text_encoders、checkpoints、vae 路徑提供給該隔離模型根。若只需回退，最簡單的做法是直接選原有 `UNETLoader` 和原始索引。
