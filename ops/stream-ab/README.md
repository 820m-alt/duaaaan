# Stream 雪林赤狐的 VAE 對照

這張圖只適用於固定版 MAGI-2 Preview Stream。它用一次採樣結果比較兩種解碼運算精度，可協助定位黑片。此工具只產生 JSON，不提交任務。若另行在原生 ComfyUI 執行工作流，會使用 GPU。

## 離線產生

在倉庫根目錄執行下列命令。若工具另放一處，改用工具的完整路徑。輸入固定為原版 `examples/stream/01-text-draft.api.json`，倉庫模式會查 `source/magi2-studio`。原件雜湊不符或輸出同名時會停止。

```bash
python3 ops/stream-ab/make_stream_ab.py
python3 -B ops/stream-ab/test_stream_ab.py
```

預設生成 `stream-01-vae-ab-f12.api.json`，只存第 13 幀的兩張 PNG。可用 `--frame 0` 至 `--frame 24` 改選一幀，或用 `--all-frames` 保存兩組各 25 幀。先完整解碼再選幀。原圖的 480×272、2 秒、12.5 fps、seed 42、8-NFE 及聲音保留，沒有寫出 latent。此檔是原生 ComfyUI API 請求圖，不能直接當作 Studio 的配方送給 benchmark.py。

## 判讀

若執行，按該次原生任務的輸出清單取用 `output/PreviewStudio/AB/` 中的 `A-video-f12`、`A-default-f12` 和 `B-fp32-f12`。核對同一幀，避免混用不同輪次的自動編號。先確認原有 VAE 日誌的運算精度。若已為 FP32，此次對照沒有精度差。若曾遇到顯存不足並自動分塊，需記下這項差異。

| 觀察 | 下一個檢查 |
|---|---|
| A 圖正常，A 影片同幀近黑 | 檢查封裝、色彩範圍與播放端。 |
| A 圖近黑，B 圖正常 | 優先核查 VAE 精度、非有限數值與分塊方式。 |
| 兩圖均近黑 | 先以同一 VAE 做已知亮圖的編解碼，再查採樣輸出及正規化。 |
| 單幀正常但影片閃爍 | 用全幀模式看亮度時序。單幀不能代表全片。 |

## 驗證邊界

ComfyUI 0.46.0 的 `VAEComputeDtype` 會複製 VAE 包裝與 patcher，替 B 指定 `fp32`，兩支仍共用底層權重。兩個 VAEDecode 都取 9 號採樣器的輸出 0，預設支路接原 MP4。B 改運算精度，無法恢復權重儲存時已損失的精度。請使用單佇列按原生機制執行，避免同時修改共用模型。

已核對固定來源、執行五項離線測試，並以 CPU 小型模型和合成張量檢查節點複製及選幀行為。未在 GPU 執行真實 Wan VAE，無法由此確認黑片成因。需更換 ComfyUI 版本時，重新核對節點與介面。
