# 固定版本的上游源代码

此目录保存六个 Git 单提交包。安装程序会先读取对应文件并通过 Git 完整性检查，再按锁定的提交检出。它们仅含这一版的公开代码、素材、许可证和必要的提交对象。构建 Docker 镜像时直接挂载此目录，安装过程不会再访问 GitHub。系统依赖、Python 包、前端依赖和视频模型仍需单独准备。每个仓库的原始 LICENSE 和 NOTICE 可以在检出后查看。

| 上游 | 提交 | SHA-256 |
|---|---|---|
| [Comfy-Org/ComfyUI](https://github.com/Comfy-Org/ComfyUI/tree/a277b5bf213e8a44fa34817b7770b54f86ef4cea) | `a277b5bf213e8a44fa34817b7770b54f86ef4cea` | `042f987d23ff9ba9b7d9083e44fe204637db77a56c498a4c66e228dcbe78dca8` |
| [SandAI-org/MAGI-2-preview](https://github.com/SandAI-org/MAGI-2-preview/tree/f68a0f9bbccbea56e0177a9bd912abc3b18ffe61) | `f68a0f9bbccbea56e0177a9bd912abc3b18ffe61` | `2b0b8fbfcae9ea13862dae8a947917a82e50084465acc5b86e89e0904e9853ae` |
| [Colnb83/comfyui-magi2-native](https://github.com/Colnb83/comfyui-magi2-native/tree/dc3b74587ba03c28463e80ae0ef18a70d7445ba6) | `dc3b74587ba03c28463e80ae0ef18a70d7445ba6` | `4ccb2682a8e9543aac85681ae37b57b72e2c1d3116d66834d6a060afe579e1c7` |
| [neural-dreamer/comfyui-nd-magi2-offload](https://github.com/neural-dreamer/comfyui-nd-magi2-offload/tree/6e1c64eff17e1cd631332336bbb72b6e6ab1a491) | `6e1c64eff17e1cd631332336bbb72b6e6ab1a491` | `6e21be26a0eebd2a50f0053daec2a398d86a38513305c0f111cbaf7dcf4db15e` |
| [feifeibear/MAGI-2-Preview-Distill](https://github.com/feifeibear/MAGI-2-Preview-Distill/tree/9a7c89b0109ef2983ded1a233b198205df4ec7f2) | `9a7c89b0109ef2983ded1a233b198205df4ec7f2` | `e447582d2450756df743b77cffbb8e653e8d24f90aa6705792305382b548fc79` |
| [hiddenswitch/forks-pip-and-uv-installable-ComfyUI](https://github.com/hiddenswitch/forks-pip-and-uv-installable-ComfyUI/tree/bbd354d4a59212c8a725d03437cf9ea38a0f390e) | `bbd354d4a59212c8a725d03437cf9ea38a0f390e` | `d635bc6dabf6ff1fb84f05e1c47923ea7ae95c702dcacad1980ec4a70be1c0a8` |

### 独立检出

将下面的示例提交替换成上表其他完整提交即可检出相应项目。从 Studio 根目录执行，目标路径需要是新目录。

```bash
REV=a277b5bf213e8a44fa34817b7770b54f86ef4cea
mkdir ../upstream-${REV}
git -C ../upstream-${REV} init -q
git -C ../upstream-${REV} index-pack --stdin < "vendor/$REV.pack"
echo "$REV" > "../upstream-${REV}/.git/shallow"
git -C ../upstream-${REV} fsck --no-dangling "$REV"
git -C ../upstream-${REV} checkout --detach "$REV"
```

仅在缺少对应包时，安装程序会尝试通过 GitHub 获取锁定版本。请先验证发行包的 SHA-256，再执行安装。
