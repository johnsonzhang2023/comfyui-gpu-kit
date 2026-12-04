# 路线 A 首次跑通检查表

目标：先证明 ComfyUI 能打开、模型能加载、能出一张图。第一次不要直接跑 batch=4 和 1536 精修。

## CPU 环境

- [ ] `comfyui-gpu-kit` 已上传到 `/mnt/workspace/comfyui-gpu-kit`
- [ ] `bash scripts/modelscope_setup.sh` 结束时显示 `Setup done`
- [ ] `bash scripts/modelscope_download_models.sh` 结束时显示 `Checkpoint ready`
- [ ] `python scripts/modelscope_preflight.py` 里工作流和模型为 `OK`，CUDA 为 `WARN`

常见卡点：

- `No such file or directory`：先确认当前目录是 `/mnt/workspace/comfyui-gpu-kit`，再运行脚本。
- 下载很慢或中断：重新运行 `bash scripts/modelscope_download_models.sh`，已下载的 checkpoint 会被跳过。
- preflight 里模型 `FAIL`：看 `/mnt/workspace/ComfyUI/models/checkpoints/` 里是否有 `sd_xl_base_1.0.safetensors`。

## GPU 环境

- [ ] `python scripts/modelscope_preflight.py` 全部为 `OK`，CUDA 显示显卡名
- [ ] `bash scripts/modelscope_start.sh` 显示 `ComfyUI is responding`
- [ ] 终端出现 `trycloudflare.com` 地址
- [ ] 浏览器打开地址后能看到 ComfyUI 界面

常见卡点：

- CUDA 仍为 `WARN`：确认当前开的是 GPU 环境，不是 CPU 环境。
- ComfyUI 没响应：看 `/mnt/workspace/comfyui.log` 最后几行，重点找缺模块、端口占用、模型加载错误。
- 没有隧道地址：脚本会自动下载 cloudflared；如果下载失败，先用 Notebook 的端口预览，或把终端输出发回排查。

## ComfyUI 里

- [ ] 打开 `comfyui_dexterous_hand_product_demo_sdxl.json`
- [ ] Checkpoint 节点显示 `sd_xl_base_1.0.safetensors`
- [ ] 先用 batch=1 跑一张 1024 图
- [ ] 输出图出现在 `/mnt/workspace/ComfyUI/output/`

验收通过后，再恢复 batch=4 和 1536 精修。跑完下载输出图，并关闭 GPU 环境省时长。
