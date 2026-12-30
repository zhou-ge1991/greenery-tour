---
name: greenery-tour
display_name: 绿化定妆照
display_name_en: Greenery Tour
description: 物业项目绿化"定妆照"交付件制作：从项目施工图蓝图（PDF/DWG）建绿化白模与拍摄机位规划，渲染模拟全景，可选替换现场实景照片，合成单文件离线"XX项目绿化定妆照"3D 看房网页（分区切换、机位热点跳转、手机+PC 通用）。触发词：绿化定妆照、绿化白模、3D看房、景观漫游、机位规划。适用：物业各项目绿化品质展示、样板区定妆、交付预演。
description_zh: 把项目施工图蓝图变成像中介 3D 看房一样的绿化漫游网页：绿化白模、机位规划、模拟全景渲染，支持实景照片替换，产出单文件离线"XX项目绿化定妆照"HTML，手机电脑通用。
description_en: "Turn landscape construction blueprints into a single-file offline 3D walkthrough HTML (greenery glamour shot) - white model, camera-spot planning, mock panorama rendering, optional real-photo replacement. Works on phone and desktop."
examples_zh:
- "帮XX项目做绿化定妆照，图纸在桌面《项目施工图蓝图》文件夹"
- "先出模拟版3D看房给我看效果，实景照片拍好后再替换"
- "按导入内容说明核对图纸齐不齐，先跑A区白模试一遍"
examples_en:
- "Build the greenery tour for this project from the blueprint folder on desktop"
- "Render a mock panorama tour first; I will replace panoramas with real photos later"
- "Check the blueprints against the import checklist and try Zone A first"
version: 1.0.0
author: zhou-ge1991
---

# 绿化定妆照

## Overview

把项目施工图蓝图转化为类似中介 3D 看房的交互式绿化交付件：白模 + 机位规划 → 模拟全景渲染 → （可选）实景照片替换 → 单文件 HTML 定妆照。整链路已在示范项目实测跑通。

## 何时使用

- 用户给出项目施工图蓝图（PDF/DWG），要求做绿化白模、点位规划、绿化定妆照、3D 看房
- 用户已拍好实景全景照片，要求替换进定妆照定稿
- 要求检查本机建模环境是否就绪

## 环境自检（每次开始前先跑）

```bash
python <skill>/scripts/env_check.py
```

依赖：Python 包 `PyMuPDF / ezdxf / Pillow / scipy / numpy`，Blender 3.2.2+（PATH），ODA File Converter（DWG 图纸时必需）。缺项按脚本提示补齐后再开工。

## 使用人需备料的材料

按 `references/导入内容说明.md` 向使用人收集：分区索引平面图、分区植物平面图、苗木清单 DWG（三项必需，含比例尺等 5 条硬性要求）、项目名称与分区编号、（实景版）2:1 等距柱状全景照片及命名规则。

## 全链路流程（五步）

工作目录约定：`<base>/output/` 下 `white_model_v2/`（白模+点位）、`tour_v1/`（全景+HTML）、`drawing_preview/`（图纸预览）。`--base=<路径>` 可指定工作区。

### 第 1 步：图纸提取 → 白模 + 机位规划

```bash
python scripts/batch_white_model.py [--pdf-root=<图纸PDF目录>] [--base=<工作区>]
```

产出：分区 OBJ、合并 OBJ、机位规划 CSV（分区/机位ID/坐标/朝向，交拍摄人）、`white_model_data.json`、交互校验 HTML。

> **每个新项目必查的头部常量**（示范项目实测值，换项目须按新图纸调整）：
> `PT_TO_M`（图签比例，1:300 → 0.105833 m/pt）、`OX/OY`（统一原点）、`ZONES`（分区编号）、图纸文件名模式（如 `LP-1-101`/`LP-1-701`）、树冠圆识别阈值、页面旋转校正角度。改完先用单分区试跑目检，再批量。

### 第 2 步：苗木清单提取（真实品种/数量/规格）

```bash
python scripts/extract_nursery_list.py   # 输入 DWG 需先用 ODA 转 DXF
```

产出：苗木清单核对表 CSV（乔木/球类/灌木数量与 H/W/D）。与 PDF 树冠圆位置配准用 scipy cKDTree 严格最近邻（示范项目吻合率 31%，**不做逐株映射**，按数量权重+品种均值模拟分配）。

### 第 3 步：模拟全景渲染（Blender 无头）

```bash
blender -b --python scripts/render_tour_panos.py -- [--base=<工作区>] [--test] [--zone=A] [--missing]
```

产出：`panos/<分区>_<机位ID>_pano.jpg`（1280×640，2:1 等距柱状，1.70 m 视高）+ `panos_meta.json`。渲染含树冠球体与建筑轮廓的相机避障；机位越界自动夹紧到图幅。

### 第 4 步：合成定妆照 HTML

```bash
python scripts/build_tour_html.py --base=<工作区> --project=<项目名> --stamp=v1_<日期>
```

产出：`<项目名>项目绿化定妆照_<stamp>.html`（单文件、离线、热点跳转/分区切换/总览图/实景试看、转场淡入淡出与跳转回望来路）。桌面端 1440×900 与手机端 390×844 用 Edge headless 截图目检。

### 第 5 步（实景版）：照片替换定稿

使用人按 `<分区>_<机位ID>_pano.jpg` 命名覆盖 `tour_v1/panos/` 同名文件后，重跑第 4 步即定稿。照片规格与拍摄要求见 `references/导入内容说明.md`。

## 交付口径（每次必做）

1. 产物命名一律「XX项目绿化定妆照_v版本_日期」；`--project` 参数决定名称
2. 原图纸全程只读，不修改任何用户提供文件
3. 说明文档随交付（参照示范项目版：观看方式/替换口径/MLA 来源/事实与假设区分）
4. 明确告知：模拟版非实景；品种-位置对应为数量权重模拟，非逐株映射

## 参考实现边界（如实声明）

- `scripts/` 内脚本为示范项目参考实现，图纸编号/比例/旋转等常量绑定该图纸结构；新项目按第 1 步"必查常量"清单调整
- 交互内核改编自 WorkBuddy `digital-tour` 技能 `make_pano_viewer.py`
- 机位间距 3–8 m、拍摄光线规范为行业经验值，首次实拍后回检再固化
