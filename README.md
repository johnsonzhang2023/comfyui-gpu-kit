# ComfyUI GPU 组合方案包

这个包把同一套 ComfyUI 工作流拆成两条可复用路线：

- 路线 A：魔搭 CPU 准备 -> GitHub 中转 -> 魔搭 GPU 跑图
- 路线 B：魔搭 CPU 准备 -> GitHub 中转 -> Kaggle GPU 跑图

魔搭 CPU 不需要和 GPU 同时在线。CPU 只负责准备和推送，准备完就可以关；真正跑图时只开魔搭 GPU 或 Kaggle 其中一个。

## 文件放哪里

- GitHub：放脚本、工作流 JSON、模型清单和说明。不要把几个 GB 的模型权重放进 GitHub。
- 魔搭：ComfyUI、模型和输出放在 `/mnt/workspace`。
- Kaggle：模型优先做成 Kaggle Dataset 挂载；没有 Dataset 时，启动脚本会下载 SDXL 基础模型到临时目录。

## 路线 A：魔搭 CPU + GitHub + 魔搭 GPU

1. 在魔搭启动 CPU 环境。
2. 把本文件夹上传到 `/mnt/workspace/comfyui-gpu-kit`。
3. 在 CPU 环境运行：

```bash
cd /mnt/workspace/comfyui-gpu-kit
bash scripts/modelscope_setup.sh
bash scripts/modelscope_download_models.sh
python scripts/modelscope_preflight.py
```

CPU 环境里 CUDA 显示 WARN 是正常的，因为 CPU 环境没有显卡；工作流和模型应显示 OK。下载脚本只拉单文件 checkpoint（约 6.9GB），不再下载整个仓库的组件权重。

4. 如需同步到 GitHub，先在 GitHub 建一个空仓库，然后运行：

```bash
REPO_URL=https://github.com/<你的用户名>/<仓库名>.git bash scripts/push_to_github.sh
```

5. 关闭 CPU 环境，启动魔搭 GPU 环境。
6. 在 GPU 环境运行：

```bash
cd /mnt/workspace/comfyui-gpu-kit
python scripts/modelscope_preflight.py
bash scripts/modelscope_start.sh
```

7. 打开脚本输出的访问地址，进入 ComfyUI，打开 `comfyui_dexterous_hand_product_demo_sdxl.json`。先跑一张 1024 测试图，正常后再恢复 batch=4 和 1536 精修。输出在 `/mnt/workspace/ComfyUI/output/`。首次跑通时可对照 `FIRST_RUN_CHECKLIST.md` 逐项确认。

## 路线 B：魔搭 CPU + GitHub + Kaggle

1. 先按路线 A 的第 1 到第 4 步，把本包推到 GitHub。
2. 在 Kaggle 新建 Notebook，Settings 里选择 GPU，并打开 Internet。
3. 上传并打开 `notebooks/kaggle_comfyui_launcher.ipynb`，把第一段代码里的 `REPO_URL` 改成你的 GitHub 仓库地址。
4. 从上到下运行 Notebook。它会拉取 GitHub 仓库、安装 ComfyUI、准备 SDXL 模型、复制工作流，并输出 ComfyUI 访问地址。
5. 打开访问地址，运行灵巧手工作流。Kaggle 显存比魔搭 A10 小，先用 batch=1 跑 1024，确认稳定后再加大。

Kaggle 模型复用方式：把 `sd_xl_base_1.0.safetensors` 做成 Kaggle Dataset 并挂到 Notebook，启动脚本会自动在 `/kaggle/input` 里找到并链接它。没有 Dataset 时，脚本会从 Hugging Face 下载基础模型，速度取决于 Kaggle 网络。

## 观察结果

- 魔搭：`modelscope_preflight.py` 在 GPU 环境应全部 OK；启动后终端显示 ComfyUI 监听 8188。
- Kaggle：Notebook 最后会打印 `trycloudflare.com` 访问地址；打开后能看到 ComfyUI 界面。
- 两条路线都先跑一张小图验证模型和节点，再跑正式参数。

## 边界

- 临时隧道地址不要长期公开，敏感图片不要走公开隧道。
- GitHub 私有仓库在 Kaggle 拉取时需要 Kaggle Secrets 或改用公开仓库；本包默认按公开仓库写。
- 模型许可证以模型仓库说明为准，能下载不等于可商用。
