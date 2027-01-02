# 來源、授權與公開範圍

這是一個交接與研究倉庫，彙整多個獨立上游及不同實驗。根目錄沒有用單一授權覆蓋全部內容，因為軟體、模型、量化衍生品、工作流與素材各有權利人及條件。上游原件隨附的授權、NOTICE 與版權聲明仍分別適用，公開倉庫或未打包模型不會改變這些條件。

## 上游程式

`source/magi2-studio/vendor/README.md` 列出六個固定提交及雜湊。對應程式保留其原有授權，包括 ComfyUI 的 GPL 系列、Sand AI 的專案條款，以及各節點、蒸餾與執行環境的聲明。主要副本位於 `source/magi2-studio/licenses/`，`.pack` 內也保留各自提交的完整檔案。修改或再分發時應先讀具體元件的條款，不能只沿用本頁摘要。

## Preview 模型與量化研究

Preview 模型不同元件的來源、版本與條件記載在 `research/Preview-INT8/NOTICE`、`research/Preview-INT4/NOTICE.md` 和 `source/magi2-studio/docs/credits.md`。公開 INT8 與 INT4 目錄只含工具、設定或少量測試資料，沒有把數百 GB 權重放入 Git。拿取權重的人仍須遵守其模型卡及上游授權。

## 正式版 482B

正式版條款不是 Preview 或寬鬆開源的替代品。`research/正式版24GB/RIGHTS.md` 整理了個人使用、商業測試、對外託管、發布衍生物和生成素材的差異，也列出 TELA 等元件另有的條件。該文是工程核查，不構成法律意見。本倉庫不包含正式版權重，也沒有代任何人接受商業授權。

## 本專案原創開源範圍

Copyright © 2027 820m-alt and contributors.

- 本次新增的 [magi2-low-vram 技能、盤點程式與測試](skills/magi2-low-vram/) 採 [MIT License](skills/magi2-low-vram/LICENSE)。可依該授權修改及再發佈，須保留版權與許可聲明。
- 本次新增的 Studio 分鏡 API、快捷介面修改與配套測試，以及本專案享有再授權權利的 Studio 原創程式碼，依 [GPL-3.0-or-later](source/magi2-studio/licenses/ComfyUI-GPL.txt) 釋出。相應原始碼見 [Studio](source/magi2-studio/)，前端可在 frontend 內執行 `npm ci` 及 `npm run build`。其他作者原有權利及許可保持不變。
- 以上授權不延伸至模型、權重、第三方程式、商標、展示素材及輸出範例。還原及分發前請核對 [Studio 聲明](source/magi2-studio/NOTICE) 和 [依賴清單](source/magi2-studio/docs/credits.md)。**Powered by Stability AI**。音訊元件另依 [Stability AI Community License](source/magi2-studio/licenses/Stability-AI-Community-License.txt) 使用。

[Stream 預設工具](ops/stream-presets/)的原創程式依 GPL-3.0-or-later 釋出。生成的示例圖使用本倉庫的 Stream 節點和自有配方。三張內置素材沿用 Studio 的來源與展示條件，第四張是[既有雪林試片](evidence/rtxpro6000-stream/)解碼後的末幀。程式許可不對素材或生成內容另授權。

## H3 獨立盤點工具與創作台

[H3 檢查工具](ops/h3-inspect/)的原創部分採 MIT。兩個模板來自 Comfy-Org，另保留其 MIT 及版權聲明。模型不隨附，使用權與輸出依[專屬協議](ops/h3-inspect/templates/MiniMax-H3-COMMUNITY-LICENSE.txt)。第三方雲端應用只記錄可核查設定，未移植私有代碼。原創 H3 創作台、技能、路徑適配、示例繪圖及檢查程式按 [MIT](ops/h3-inspect/LICENSE) 提供。[兩份示例工作流與 API 圖](ops/h3-inspect/examples/) 修改自 [Comfy Org 的 MIT 模板](ops/h3-inspect/templates/LICENSE)，已標出改動。原圖和 [NOTICE](ops/h3-inspect/NOTICE) 仍保留。模型、權重、輸出和託管另受社群許可與適用地區限制。公開包不含 H3 模型權重或生成影片。

新增的 [量化方案清單](ops/h3-inspect/quantizations.json) 僅整理 Comfy-Org 與 Merserk 發布的技術檔名、固定修訂、大小及雜湊。INT4 為社群量化，未將其當作已實測的 INT8 組合。下載程式只在操作者明確執行 fetch 後取得所選元件，仍須依據權重、LoRA 與服務各自的許可。H3 與三呆的權重不可互換。

## 原始說明與測試證據

本倉庫新增的交接說明、稽核文字與遠端腳本用於留存和重現目前工作。若要將它們作為獨立產品再授權、接受外部貢獻或商業上架，權利人仍需選定自己原創部分的授權，並保留所有第三方聲明。技術試片與合成測試如實記載範圍，不代表模型作者、平台或任何第三方背書。

## 不公開的資料

清理後的移交不包含模型權重、量化後的大型檔案、5.4 GB 執行映像、AutoDL 帳號、密碼、存取碼、SSH 私鑰、GitHub 憑證、帳單、原始會話、私有提示詞或個人任務資料庫。公開目錄中的示例提示詞與測試輸出是刻意保留的可重現材料。使用過的連線資訊如果曾出現在私人訊息中，仍應更換，不能因未寫入倉庫就視為已安全。

## 多機位、原生入口與文字實驗

Copyright © 2027 820m-alt and contributors. 原創的 `ops/magi-comfy/`、`ops/qwen-62/`、`ops/multi-angle/angles.py` 及其 Python 測試依 [GPL-3.0-or-later](source/magi2-studio/licenses/ComfyUI-GPL.txt) 釋出。ND 修改僅在使用者新建的私有工作區內產生，保留原 [Apache-2.0](source/magi2-studio/licenses/Apache-2.0.txt) 與 [ND NOTICE](source/magi2-studio/licenses/ND-NOTICE.txt)。示例 MAGI 畫布改自已有的 ND 工作流，保留其來源與變更說明。

原創 `ops/multi-angle/build.py`、樣片頁程式與 `angle_stills.py` 依 [MIT](ops/multi-angle/LICENSE) 釋出。圖片工作流另參考 [Comfy-Org 模板](https://github.com/Comfy-Org/workflow_templates/blob/main/templates/templates-1_click_multiple_scene_angles-v1.0.json)，保留其 [MIT 許可與署名](ops/multi-angle/Comfy-Org-LICENSE.txt)。[示例檔案](evidence/rtx3090-angles/) 的影像、聲音及模型權重均不在程式授權內。未重新散布第三方應用、原機節點包或 LoRA 權重。原生輸出使用 Stable Audio Open 的相關元件，音訊授權另見上文，展示用無聲副本不改變模型的使用條件。

[可選的分鏡命令](ops/multi-angle/draft.py) 為本專案原創，依 [GPL-3.0-or-later](source/magi2-studio/licenses/ComfyUI-GPL.txt) 釋出。[Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) 和 [llama.cpp](https://github.com/ggml-org/llama.cpp) 的來源與使用條件以各自上游為準，這裡未打包權重或文字服務二進位檔。
