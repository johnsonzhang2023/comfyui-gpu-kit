# ComfyUI 3D 扩展包 v1.1

这个扩展包给现有 ComfyUI 云 GPU 套件增加原生 3D 生成：Pixal3D 多视图、Pixal3D/TRELLIS.2 单图、Hunyuan3D-2mv 多视图几何、Hunyuan3D 2.1 单图几何。v1.1 新增两条高频路线：效果图生成多视图草稿并最终从同一 mesh 渲染正交视图；白模加效果图生成带纹理 3D。模型文件不放进压缩包，首次运行时按清单下载或从 Kaggle Dataset 链接。

## 先选路线

| 路线 | 适合场景 | 模型下载量（约） | 输出 |
|---|---|---:|---|
| `pixal-multiview`（默认推荐） | 已有正面、左侧、背面、右侧四张一致视图，先验几何再看贴图 | 8.7GB | 带 PBR 的 GLB |
| `pixal-single` | 只有一张正面图；工作流内可切换 Pixal3D / TRELLIS.2 | 14.6GB | 带 PBR 的 GLB |
| `hunyuan-multiview` | 四视图白模对照，适合打印前几何检查 | 4.9GB | 无贴图 GLB |
| `hunyuan21-single` | 单图白模快速对照 | 7.4GB | 无贴图 GLB |
| `all` | 全部模型都备齐 | 约 30GB | 全部工作流 |
| `effect-mv-draft` | 一张效果图先生成六张多视图草稿 | 约 7.5GB | `output/mv_draft/` 草稿图 |
| `white-mesh-texture` | 已有白模，把效果图外观回投到白模 | 约 7.5GB | 带纹理模型 |
| `effect-to-3d` | 效果图草稿、多视图 mesh、白模贴图、正交渲染全链路 | 约 16GB | 草稿图、GLB、正交视图 |

Kaggle 优先用文件名带 `kaggle_t4` 的工作流：纹理分辨率 2048、上采样 1024、减面目标 200000。魔搭 A10 可先用不带后缀的官方参数版。两条路线都先跑一张/一组测试输入，确认节点、模型和显存稳定后再提高参数。

## v1.1 高频路线

准备输入：

```bash
python scripts/prepare_v11_inputs.py \
  --comfy-dir /mnt/workspace/ComfyUI \
  --effect /path/effect.png \
  --white-mesh /path/white_mesh.glb
```

效果图生成一致多视图：先运行 `3d_effect_to_mv_draft.json` 得到六张草稿图；选前、左、后、右四张清洗后喂给 Pixal3D 多视图或 Hunyuan3D-2mv 得到 mesh；最后用 Blender 脚本从同一 mesh 渲染正交视图：

```bash
blender -b --factory-startup -P scripts/blender_mesh_to_ortho_views.py -- \
  --input /path/model.glb \
  --output-dir /path/ortho_views \
  --size 1024 \
  --sheet
```

白模贴图回投：先运行 `3d_white_mesh_mv_from_effect.json`，用白模几何和效果图生成多视图与 grid；把 grid 保存为 `ComfyUI/input/mv_grid.png` 后运行 `3d_white_mesh_texture_from_effect.json`。默认纹理尺寸 2048，A10 首轮成功后可改到 4096。

## 输入图准备

工作流默认读取这些文件名：

- `input_3d_front.png`
- `input_3d_left.png`
- `input_3d_back.png`
- `input_3d_right.png`

可用脚本把自己的四张图复制并等比补边到 1024×1024，不裁切主体：

```bash
python scripts/prepare_3d_inputs.py \
  --comfy-dir /mnt/workspace/ComfyUI \
  --front /path/front.png \
  --left /path/left.png \
  --back /path/back.png \
  --right /path/right.png
```

视图要按角色实际朝向对应：正面、左侧、背面、右侧不要只看文件名，要看画面里角色朝向。输入图先清洗摆正；白模脚步、基线或对称性错了，后面的贴图救不回几何。

## 路线 A：魔搭预置版（CPU 准备 + GPU 启动）

预置版把 ComfyUI、3D 节点、Python 依赖和模型都放在持久化的 `/mnt/workspace`，GPU 环境只做预检、启动和隧道，不再重复克隆、装包和下载模型。

1. 启动魔搭 CPU 环境，把仓库放到 `/mnt/workspace/comfyui-gpu-kit`，或把 `comfyui-3d-extension` 上传到 `/mnt/workspace/`。
2. 在 CPU 环境运行一次预置：

```bash
cd /mnt/workspace/comfyui-gpu-kit/extensions/3d
PROFILE=effect-to-3d bash scripts/modelscope_3d_setup.sh
```

CPU 环境里 CUDA 显示 WARN 是正常的；模型、工作流和节点类应为 OK。魔搭 GPU 免费额度是总额，准备阶段不要开 GPU。预置完成后会写入 `/mnt/workspace/.comfy3d_preset_ready_effect-to-3d`，重复运行 setup 会先预检并跳过安装；需要重装时加 `FORCE_SETUP=1`。

3. 关闭 CPU 环境，启动 GPU 环境。
4. 在 GPU 环境运行：

```bash
cd /mnt/workspace/comfyui-gpu-kit/extensions/3d
PROFILE=effect-to-3d bash scripts/modelscope_3d_start.sh
```

5. 打开脚本输出的临时访问地址，进入 ComfyUI。效果图路线先跑 `3d_effect_to_mv_draft.json`，草稿合格后再跑 `3d_pixal3d_multiview_separate_views.json`；已有四视图时可直接跑后者。
6. 结果在 `/mnt/workspace/ComfyUI/output/`。先看几何的正面、侧面、背面和脚底，再决定是否提高参数重跑。

## 路线 B：Kaggle GPU

1. 在 Kaggle 新建 Notebook，Settings 选择 GPU T4 x2，打开 Internet。
2. 把 `comfyui-3d-extension` 文件夹上传到 `/kaggle/working/`；或先把扩展推到 GitHub，再在 Notebook 里填写 `REPO_URL`。
3. 打开 `notebooks/kaggle_comfyui_3d_launcher.ipynb`，确认 `PROFILE = "pixal-multiview"`，从上到下运行。
4. Notebook 会准备 ComfyUI、链接或下载模型、运行预检、启动 ComfyUI，并打印临时访问地址。3D 输出会同步备份到 `/kaggle/working/comfyui-3d-output/`。
5. 打开访问地址，优先运行 `3d_pixal3d_multiview_separate_views_kaggle_t4.json`。如果显存不足，先停掉其它占用显存的任务，再降低工作流里的纹理分辨率；不要把两张 T4 当成一张 32GB 卡。

Kaggle 缓存版：第一次在 3D 启动 cell 里加 `os.environ["EXPORT_CACHE"] = "1"`，启动器会在预检通过后自动把模型和自定义节点导出到 `/kaggle/working/comfy3d-cache` 并自己结束，不需要手动停 cell。保存该 Notebook 版本后，在后续 Notebook 里把它的输出作为数据输入添加；启动器会从 `/kaggle/input` 链接模型并复制缓存的自定义节点，省掉大模型下载和节点克隆。没有缓存时仍会从 Hugging Face 下载，速度取决于 Kaggle 网络。

## 观察结果

- 预检脚本输出 `Ready for 3D generation.` 才算准备完成；有 FAIL 时先修 FAIL，不要直接开跑。
- Pixal3D/TRELLIS.2 的 GLB 在 `ComfyUI/output/3d/ComfyUI/`；Hunyuan3D 的 GLB 在 `ComfyUI/output/mesh/` 或工作流 Save 节点显示的目录。
- 第一轮验收只看几何：双脚是否共面、侧面腿是否垂直、鞋底是否水平、背面是否完整、耳罩/天线等小结构有没有假穿透。几何不过关时先换输入图或换几何路线，不要用贴图掩盖。
- 打印前在 Blender 里查非流形边、水密性和自交；TRELLIS.2/Pixal3D 能输出非流形或开放面，打印前需要修复与重拓扑评估。

## 常见问题

- 节点缺失：ComfyUI 版本太旧或启动时节点导入失败。更新 ComfyUI 后重启，再跑 `scripts/preflight_3d.py --require-gpu`。
- 模型找不到：确认文件在清单写的 `models/...` 子目录里，文件名不要改。重新运行下载脚本可补齐缺失文件。
- Kaggle 下载慢：把模型做成 Kaggle Dataset 挂载；脚本会优先链接 Dataset 里的同名文件。
- 魔搭 pip 安装失败：脚本已带阿里云主源和清华备用源；仍失败时看报错包名，单独用清华源补装后重跑 setup。
- 显存不足：Kaggle 先用 `kaggle_t4` 工作流；仍不足时把 Texture Resolution 降到 1024，并确认没有同时运行 SDXL 等其它工作流。

## 许可证提示

Pixal3D 与 TRELLIS.2 按 MIT 路线使用；Hunyuan3D 使用腾讯混元社区许可，欧盟、英国、韩国不在授权区，高 MAU 使用需要另行授权。产品化商用前按目标市场复核模型许可和平台条款。临时隧道地址不要公开分享。

## v1.2 轻量路线（默认）

默认 profile `effect-to-3d` 不再安装 ComfyUI-3D-Pack（其依赖链包含 nvdiffrast、torch_scatter、pytorch3d 等需编译的包，Kaggle 上耗时且易失败）。轻量路线只用 ComfyUI-MVAdapter 与 ComfyUI 原生 Pixal3D 节点：

1. 效果图 → `3d_effect_to_mv_draft.json` 生成多视图草稿。
2. 草稿前/左/后/右 → `3d_pixal3d_multiview_separate_views_kaggle_t4.json` 生成带纹理 mesh。
3. 白模贴图：把草稿视图存为 `front/back/left/right/top/bottom.png`，在 Blender 运行 `scripts/blender_project_texture.py` 投影烘焙到白模 UV，导出带纹理 GLB。
4. 最终正交多视图用 `scripts/blender_mesh_to_ortho_views.py` 从同一 mesh 渲染。
