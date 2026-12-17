"""Built-in 5 distinct realistic Live Photo motion style prompts."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StylePreset:
    id: str
    name: str
    tagline: str
    badge: str
    prompt: str


DEFAULT_STYLE_PRESETS: list[StylePreset] = [
    StylePreset(
        id="tilt_smile",
        name="轻歪头微笑",
        tagline="自然眨眼 · 轻微歪头浅笑",
        badge="推荐",
        prompt=(
            "真实iPhone前置摄像头自拍实况视频质感，固定机位带极轻微手持呼吸感。"
            "画面中的人物看着镜头自然轻轻眨眼一次，头部缓慢轻微向一侧歪头并露出极轻微的自然微笑，"
            "发丝随动作轻微自然摆动。严格保持人物五官长相、妆容、发型、耳饰项链等配饰、"
            "衣着和背景环境光线与原图完全一致，无滤镜，无慢动作特效，写实自然。"
        ),
    ),
    StylePreset(
        id="soft_breeze",
        name="微风拂面",
        tagline="发丝轻飘 · 户外松弛氛围",
        badge="氛围",
        prompt=(
            "真实iPhone原相机实况视频质感，固定机位带极轻微手持呼吸感。"
            "一阵柔和自然微风轻轻拂过，画面中人物的额前碎发与长发发丝随风轻柔飘动，"
            "衣领或衣角有极轻微的吹动感；人物眼神温柔舒展，自然轻眨眼一次，"
            "唇角带着松弛的浅浅笑意，背景光影有极细微的自然呼吸感。"
            "严格保持人物五官长相、妆容、配饰、服饰与原图背景完全一致，无滤镜，无慢动作特效，真实自然。"
        ),
    ),
    StylePreset(
        id="turn_gaze",
        name="转眸看镜头",
        tagline="侧颜回望 · 灵动眼神定格",
        badge="写真",
        prompt=(
            "真实iPhone原相机抓拍实况视频质感，极轻微手持呼吸感。"
            "画面中人物先保持原图姿态停顿一瞬，随后眼神与头部极缓慢轻微地转向镜头方向并自然眨眼一次，"
            "下颌微收，神情从容灵动，肩颈放松自然。"
            "严格保持人物五官长相、妆容、发型、配饰、服饰与原图背景光线完全一致，"
            "避免大幅度转头导致五官变形，无滤镜，无慢动作特效，写实自然。"
        ),
    ),
    StylePreset(
        id="gentle_nod",
        name="浅笑轻点头",
        tagline="甜美亲和 · 真实日常瞬间",
        badge="日常",
        prompt=(
            "真实iPhone原相机实况视频质感，固定机位带极轻微手持呼吸感。"
            "画面中人物看着镜头自然眨眼，嘴角由平静逐渐舒展成温柔的浅笑，"
            "同时伴随极轻微柔和的点头示意，脸颊随微笑呈现真实自然的细微变化，整体状态轻松有亲和力。"
            "严格保持人物五官长相、妆容、发型、配饰、衣着与原图背景光线完全一致，无滤镜，无慢动作特效，写实自然。"
        ),
    ),
    StylePreset(
        id="calm_breath",
        name="静谧呼吸感",
        tagline="清冷克制 · 杂志感原相机",
        badge="高级",
        prompt=(
            "真实iPhone原相机实况视频质感，固定机位带极轻微手持呼吸感。"
            "画面中人物保持克制沉静的原图神态，不刻意大笑，仅呈现自然的肩颈呼吸起伏、"
            "缓慢而清晰地眨眼一次，以及极轻微的下颌微抬与眼神聚焦，发丝自然轻动，营造安静高级的实况定格瞬间。"
            "严格保持人物五官长相、妆容、发型、配饰、衣着与原图背景光线完全一致，无滤镜，无慢动作特效，写实自然。"
        ),
    ),
]

STYLE_PRESET_MAP: dict[str, StylePreset] = {p.id: p for p in DEFAULT_STYLE_PRESETS}

PRICING_PACKAGES = [
    {
        "id": "pack_1",
        "name": "单次尝鲜",
        "credits": 1,
        "price_yuan": "1.9",
        "unit_text": "¥1.9 / 张",
        "tag": "首单体验",
        "recommended": False,
    },
    {
        "id": "pack_5",
        "name": "常用 5 次包",
        "credits": 5,
        "price_yuan": "8.9",
        "unit_text": "¥1.78 / 张",
        "tag": "最划算",
        "recommended": True,
    },
    {
        "id": "pack_20",
        "name": "达人 20 次包",
        "credits": 20,
        "price_yuan": "29.9",
        "unit_text": "¥1.50 / 张",
        "tag": "博主推荐",
        "recommended": False,
    },
]

AVAILABLE_MODELS = [
    {"id": "doubao-seedance-1-0-pro-fast-251015", "label": "Seedance 1.0 Pro Fast（极速低成本 · 推荐）"},
    {"id": "doubao-seedance-2-0-mini-260615", "label": "Seedance 2.0 Mini（高保真进阶）"},
    {"id": "doubao-seedance-2-5-flash-261115", "label": "Seedance 2.5 Flash（旗舰极速）"},
]
