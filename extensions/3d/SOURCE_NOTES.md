# 来源与改编说明

- 工作流基于 ComfyUI 官方 `Comfy-Org/workflow_templates` 模板改编，核查时模板仓库提交为 `28534f74305d5a47d3e4872873813413c20ddf48`。
- Pixal3D 多视图模板原版使用一张四视图拼图并按固定像素裁切；本包改为四个独立 LoadImage 输入，分别对应正面、左侧、背面、右侧。
- Kaggle T4 工作流只降低纹理分辨率、上采样分辨率和减面目标，其余节点连接保持官方模板结构。
- 模型下载地址来自官方模板内的模型链接与 ComfyUI 文档目录；模型文件本身不包含在本包内。
- v1.1 的 `3d_effect_to_mv_draft.json` 基于 ComfyUI-MVAdapter 的 `i2mv_sdxl_ldm.json` 示例改编；`3d_white_mesh_mv_from_effect.json` 与 `3d_white_mesh_texture_from_effect.json` 基于 ComfyUI-3D-Pack 的 MV-Adapter IG2MV 与 Texturing 示例改编。
- Hunyuan3D 模型使用腾讯混元社区许可；Pixal3D 与 TRELLIS.2 使用 MIT 路线；SDXL、MV-Adapter 与 ComfyUI-3D-Pack 商用前请复核上游许可与平台条款。
