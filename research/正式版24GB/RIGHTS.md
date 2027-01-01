# 正式版许可与应用边界

核对时间为 2027 年 1 月 1 日 UTC。这里整理部署风险与条款位置，具体项目的适用性需结合实际业务及已签协议确认。

## 哪种使用需要先取得书面许可

| 使用情形 | 当前协议的影响 |
|---|---|
| 个人在自有或本人独占的设备上学习、非营利创作 | 如果不属于商业使用定义，且遵守可接受使用政策、第三方权利和适用法律，可按社区协议进行。租用通用硬件本身不能替代对实际使用目的的核对。 |
| 营利公司内部选型、员工测试、受托为企业试用或做商业宣传样片 | 属于商业使用的范围，开始前需另签明确授权的书面商业许可。没有按收入或人数设置的最低豁免门槛。 |
| 让其他用户通过网页、工作流、插件、API 或远程应用访问正式版生成能力 | 涉及第三方托管服务。即使免费、不给用户模型副本，仍在协议所述范围。申请时需明确涵盖该种服务和对应主体。 |
| 通过镜像佣金、导流、订阅、广告、付费部署、运维等获取经济利益 | 须核对商业使用和分发授权。把权重拆出镜像、用户自己下载或自行签收条款，无法自动解决提供方的商业使用问题。 |
| 纯通用 GPU、驱动、Python 等基础环境 | 不应把通用依赖的分发权扩大解释为 MAGI-2 的分发或服务权。若产品实际包含专用推理程序、自动部署、托管功能或商业推广，应就实际交付范围核对。 |
| 发布非商业、免费的修改版或衍生模型 | 需满足第 IV 条的协议副本、版权通知、修改说明、衍生来源标注、指定 NOTICE 和对下游的限制。仅上传独立文件也可能构成分发。 |

判断依据见 [MAGI Model Community License v1.0，第 I 至 III 条](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/LICENSE#L7-L43)及[第 IV 至 VI 条](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/LICENSE#L45-L75)。申请、报价、付款或对方未回复都不能替代明确书面授权。官方联系邮箱为 `opensource@sand.ai`。

## 权重、程序和输出要分开看

1. **权重与模型衍生物**　[正式版模型协议](https://huggingface.co/sand-ai/MAGI-2/blob/b2622a9d6c127c66ca73d28a73fdd7050f9e171c/LICENSE)覆盖量化、剪枝、格式转换及基于该模型的 LoRA 或增量组件。单独提供的 LoRA 也受条款约束。[Mamad 量化权重](https://huggingface.co/Mamad8/MAGI-2-experts-1-2-4-bit/blob/0a5f83eb31ea4a8ac06aff92d7aec9d7d384ea66/LICENSE)、[Alisson 的模型仓库](https://huggingface.co/Alissonerdx/MAGI-2-ComfyUI/blob/779c34e843616c5d485be68ba2c516f01a937bb0/LICENSE)、[UD-EXL3](https://huggingface.co/sfumato-ai/MAGI-2-UD-EXL3-2.5/blob/2aa6c132a1dfb74dad1031ad4d6ba48eac3b5b81/LICENSE)、[Dynamic-NVFP4](https://huggingface.co/sfumato-ai/MAGI-2-Dynamic-NVFP4/blob/58ed563375faf10e0d5724ba457027ebf7ea0d22/LICENSE)以及[官方 TurboVAED 权重](https://huggingface.co/sand-ai/MAGI-2-TurboVAED/blob/e71461270f40d2d3f0105961213ba959e06d668b/LICENSE)在本次核对版本中都带有相同协议文本。
2. **推理源代码**　[SandAI 官方仓库](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/LICENSE)、[Mamad 节点](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/LICENSE)和 [Alisson 节点](https://github.com/alisson-anjos/MAGI-2-ComfyUI/blob/ff1651ba0ff699a66b2719bc91eee39fe4ee9bf3/LICENSE)也有该协议。以上核对过的协议文件 SHA-256 均为 `c00b2ca0614dfd10165748d87413e9c9fabf2675a17f5ffdb4651f6beb459616`。部分第三方程序另按其原有许可证，见[官方第三方清单](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/THIRD_PARTY_LICENSES.md)与 [Mamad 第三方清单](https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/3d935c918392c71fdb098dbc1f1b3e1431da1ab6/THIRD_PARTY_LICENSES.md)。官方 TurboVAED 的部分代码采用 Apache-2.0，训练后的检查点另有 MAGI 协议。
3. **通用组件**　[ComfyUI](https://github.com/Comfy-Org/ComfyUI/blob/908b255d84823bcd8449ce149bdd1ef3706a6490/LICENSE)使用 GPL-3.0。[Qwen3.5-27B 原始模型](https://huggingface.co/Qwen/Qwen3.5-27B/blob/81a287ca484a5e71148f5beb7f367bb5286d70f9/LICENSE)、[EAR VAE](https://huggingface.co/earlab/EAR_VAE/blob/5950873f1bca6d105fb873af8b68f43b05380093/LICENSE)和 [Wan 2.2 配套档案](https://huggingface.co/Comfy-Org/Wan-2.2/tree/5df3a4a3ed0628002308022198249dbbbd045d09)另按各自条款。判断经第三方修改的特定量化包时，同时核对具体文件的上游声明与改动来源。
4. **输出**　社区协议限制生成结果的商业使用。剪辑、混合或重新编码不会自动解除对原生成部分的限制。不得在未经专项许可的情况下使用模型、输出、特征、嵌入或日志训练或改进其他 AI 模型。第 V.2 条对非商业地制作或改进基于 MAGI-2 权重的衍生模型规定了特定例外。[输出条款](https://github.com/SandAI-org/MAGI-2/blob/7d76568cc97cae2c9788b4173a9a31cbf7e2f91c/LICENSE#L55-L65)
5. **提供服务时的额外义务**　向他人提供生成服务需要合规措施、内容标识、投诉渠道和对违规内容的处置。涉及真实可识别人物的形象、声音和动作等还需核实明确同意。即使仅提供功能、不交付授权材料副本，也只有特定随附文档要求可能获免。[第 IV.4、VI 条及附录](https://huggingface.co/sand-ai/MAGI-2/blob/b2622a9d6c127c66ca73d28a73fdd7050f9e171c/LICENSE)

## TELA 还要单独核对程序许可

[TELA 当前固定版的 BSL 1.1](https://github.com/sfumato-ai/tela/blob/98308fc8e1dab686b26a53da081a8b7abd69039a/LICENSE)区分非生产用途和附条件的生产许可。

- 个人非商业用途、指定学术或非营利研究用途，以及符合金额条件的使用者，按附加许可的不同条款判断。金额条件为合并口径下总财务指标**严格低于 100 万美元**，计算时比较收入、累计外部融资及年度运营预算等指标，取规定的最高值。
- 为达到门槛的第三方进行白标或托管，以及主要与许可方直接竞争的通用托管推理 API 或算力服务，存在额外排除条款。对已获适用许可后成长到门槛的情况，协议另列 60 天过渡期。不能只看自身收入。
- 本版本列明转换日期 2030 年 12 月 7 日，届时按该版本约定切换到 Apache-2.0。此项只涉及 TELA 程序。MAGI-2 的商业授权及权重条款继续单独适用。
- TELA 授权联系邮箱为 `enterprise@scrapegraphai.com`。

## 如果计划对外提供产品

申请时建议明确列出运营主体、关联方、收费和推广方式、地区、期限、机器和并发规模、用户自行下载或预装方式、是否运行远程生成、修改和分发的节点与模型、输出的商业用途、用户限制和合规措施。请逐项取得所需权利并保存许可和实际使用记录。未确认前，可仅审阅本包的公开元数据和离线配置，暂缓正式版商业部署、商业试用、代客调试和上架。

