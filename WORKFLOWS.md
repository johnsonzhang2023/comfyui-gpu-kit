# SDXL 工作流扩展包

全部工作流只使用当前模型 `sd_xl_base_1.0.safetensors` 和 ComfyUI 核心节点，不需要额外下载模型。

- `comfyui_dexterous_hand_product_demo_sdxl.json`：灵巧手产品主图。
- `comfyui_desktop_biped_robot_sdxl.json`：桌面双足机器人概念图，无手臂无夹爪。
- `comfyui_moon_astronaut_toy_sdxl.json`：月球宇航员潮玩产品图。
- `comfyui_smart_speaker_product_sdxl.json`：智能音箱产品主图。
- `comfyui_product_lifestyle_scene_sdxl.json`：横版生活场景图。
- `comfyui_poster_background_sdxl.json`：竖版海报背景，上半部留标题空间。
- `comfyui_material_color_variants_sdxl.json`：三色/材质方案并排对比。
- `comfyui_product_detail_closeup_sdxl.json`：指尖触觉模块等局部特写。

使用方式：在 ComfyUI 里打开对应 JSON，先保持 batch=1 或 2 跑通；T4 上不要直接把 1536 精修开到 batch=4。需要换产品时，只改正向提示词里的产品描述，负向词保留。结构要求很强的图，仍建议用 CAD 渲染图做 img2img/ControlNet 锁形。
