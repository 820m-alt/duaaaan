# Stream 在 RTX 3090 上的相容環境

這個工具將倉庫已有的 [ND24 修正](../../source/magi2-studio/tools/prepare_nd24.py) 接到 **Preview 114B Stream 8-NFE**，保留原版單卡設定和時間表。它在獨立目錄建立一份 ComfyUI 及 ND 節點，連到既有虛擬環境與已驗內置 LoRA。使用原版 Stream 的虛擬環境與四個權重，不需要再裝 Torch 或下載另一份主模型。工具不啟動服務，不操作雲端帳單。

已用相同路徑完成 [RTX 3090 實卡首幀出片](../../evidence/rtx3090-stream/)。先核對該次主存、版本和限制。

### 建議用法

已有相容的 Stream 安裝時，在倉庫根目錄執行 `python3 -B ops/stream-ampere/launch.py` 預檢。確認來源及路徑後加 `--create` 建立私人入口。之後可直接執行 `/root/autodl-tmp/ampere-private/ampere weights --verify`。簡便入口已另做[實卡出片驗收](../../evidence/rtx3090-stream/launcher.json)。請依[簡便入口說明](LAUNCH.md)操作，支援本機分鏡模型和無快取測速。下方是可供手動檢查的另一種配置，請勿重複建立。

### 為什麼要這一步

一般 RC4 更新沿用舊機的 ND 節點和執行環境。若兩個檔案仍是上游原版，Triton 在 SM 8.6 上處理 E4M3 縮放時有相容性風險。已經有的合成測試來自帶修正的程式。這裡同時選用相容版的專家解碼與 Qwen 解碼，Ampere 以原始位元組查表。這個改動也會套用 ND24 其他修改，見安裝後的 `comfyui-nd-magi2-offload/STUDIO_CHANGES.json`。沒有開啟實驗性注意力、分配器顯存上限或三卡分片。

### 安裝前

只支援本人信任的固定上游版本、Linux、Python 3.12、ComfyUI 0.46.0、ND 6e1c64ef 和 Stream。先按 [部署指南](../../docs/LOW_VRAM.md) 安裝 Stream，或用已裝 Stream 的 AutoDL 私有實例。不要在正在寫入的原安裝上操作。此工具檢查 ComfyUI 入口、RC4 三個工具和 ND 七個待修改檔案的 SHA-256，不為整套第三方安裝背書。原始碼有改動時先核實來源。工具只供本機使用，新目錄含絕對連結，不可打包為公開鏡像。

在倉庫根目錄開 Bash。範例的舊安裝在 `/root/magi2-studio`，旁邊有 `/root/ComfyUI`。用新倉庫做的乾淨安裝可改為 `OLD="$PWD/source/magi2-studio"` 與 `ENGINE="$PWD/source/ComfyUI"`。模型目錄換成已有四個檔案的正確路徑。若是 RC4 升級壓縮包，將 APP 改為解壓後的 magi2-studio-update。

```bash
APP="$PWD/source/magi2-studio"
OLD=/root/magi2-studio
ENGINE=/root/ComfyUI
export WEIGHTS_DIR=/root/autodl-tmp/magi2/models
export MAGI_HOME=/root/autodl-tmp/ampere-run
export STUDIO_LEGACY_ROOT=/root/ampere-stream
export COMFY_DIR="$STUDIO_LEGACY_ROOT/ComfyUI" OMP_NUM_THREADS=8
unset STREAM_LIMIT_GIB STUDIO_PORTAL MAGI_LOCAL
python3 -B ops/stream-ampere/prepare.py --studio "$APP" --legacy "$OLD" --comfy "$ENGINE" --out "$STUDIO_LEGACY_ROOT"
```

只在首次建置執行最後一行。目的地必須不存在，父目錄要可寫。後續登入請重設同一組變數。已有 Stream 後只改設定即可回到原環境。

### 驗收順序

```bash
cd "$APP"
bash scripts/use_v1.sh weights --plan
bash scripts/use_v1.sh weights --verify
bash scripts/use_v1.sh validate
```

缺件要先處理。沒有內置 LoRA 時，預期在模型目錄內有 `loras/lora_v2_8nfe.pt`。validate 用虛擬模型名做圖驗證。完成資料準備後才切 GPU，在相同環境下逐步執行。

```bash
bash scripts/use_v1.sh gpu-check
STUDIO_COMFY_CACHE_NONE=1 bash scripts/use_v1.sh start
bash scripts/use_v1.sh status
bash scripts/use_v1.sh probe --wait
```

先確認 NVFP4 PASS 及 STREAM_LORA_PASS 224，待引擎就緒再執行色條。失敗就停在該步。存取碼只在自己的終端機用 `bash scripts/use_v1.sh key` 查看。工作區沿用 [快捷台與 ComfyUI 指南](../../docs/LOW_VRAM.md)。若使用嚴格測速，用 `"$STUDIO_LEGACY_ROOT/.venv/bin/python"` 來執行 tools/benchmark.py。完成後在兩端佇列均空閒時執行 `bash scripts/use_v1.sh stop`，再到控制台關機。

本地回歸測試在本目錄執行 `python3 -B -m unittest test_prepare`。只測檔案和目錄處理。[合成張量證據](../../evidence/rtx3090-synthetic/)也不能用作完整出片證明。原創工具按 [GPL-3.0-or-later](../../source/magi2-studio/licenses/ComfyUI-GPL.txt) 提供。第三方內容各依[原授權](../../NOTICE.md)。Powered by Stability AI
