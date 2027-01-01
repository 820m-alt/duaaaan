# 來源、範圍與分發注意事項

這是非官方、離線優先的研究工具。它只處理指定的 114B Preview 主幹模型，不提供任何權重、二進位 GPU 算子、服務器憑證或雲端接口。合成測試與示例不表示上游作者或平台認證了這種格式。

- [Sand AI MAGI-2 Preview](https://huggingface.co/sand-ai/MAGI-2-preview) 與 [AppMana INT8 ConvRot](https://huggingface.co/appmana/MAGI-2-preview-int8/tree/14bd09837669a3921cb4c7d530ab5c20085d4097) 的模型卡標示 Apache-2.0。隨包只保留三份 JSON 檔頭及分段校驗紀錄。原始檔頭與衍生模型所對應的授權文本見 [Apache 2.0](licenses/Apache-2.0.txt)。轉換結果增加來源與變更標示，原有尊重權利聲明及適用 NOTICE 也應一併保存。
- 示例改編自 [HiddenSwitch ComfyUI 的 Preview 工作流](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/tree/bbd354d4a59212c8a725d03437cf9ea38a0f390e/comfy/ldm/magi2/workflows) 與 Studio 的 INT8 可編輯工作流，涉及節點編號、提示詞、測試規格、中文布局、檔案前綴與主載入器。示例 JSON 按 GPL-3.0-or-later 提供可編輯源檔，詳見 [GPL 文本](licenses/ComfyUI-GPL-3.0.txt)。工具未包含上游 ComfyUI 代碼或其執行環境。若一起分發 fork、修改或依賴該 fork 的組件，須核對原始聲明和對應源碼提供義務。
- [Qwen3.5-27B INT8](https://huggingface.co/appmana/Qwen3.5-27B-int8/tree/a266f9737edfef5faf6bcac207b5ae3a27406ec9) 另有其[授權文本](licenses/Qwen35-INT8-LICENSE.txt)。
- [Stable Audio Open 模型檔案](https://huggingface.co/Comfy-Org/stable-audio-open-1.0/tree/3eb100708b423cf59fc5bf2a152f5cc1e7718062) 使用獨立的 [Stability AI Community License](licenses/Stable-Audio-Open-LICENSE.md)。音訊模型的使用、商業登記、可接受用途和分發條件須另行核對。Preview 模型的授權不涵蓋全部元件。

Powered by Stability AI

This Stability AI Model is licensed under the Stability AI Community License, Copyright © Stability AI Ltd. All Rights Reserved.

The preceding attribution concerns the separately obtained Stable Audio Open checkpoint. No audio model or recording is bundled.
