#!/usr/bin/env python3
"""
MORENE W27-W30 封面重做 — live feed Y2K 攝影版 v3
策略: 側拍棚拍 JPG (含真實接觸影子) → 色相替換底色 → 加最小文字
"""

import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import colorsys

# =====================
# 路徑常數
# =====================
BASE_PROD = "/Users/morrislin/Desktop/MORENE/03_MORENE/03_Assets/A009：MORENE-產品相關/01.產品相關/01. 產品資料/05. 產品照片/素材/商品大圖/01_精油"
SCENT_ASSETS = "/Users/morrislin/Desktop/MORENE/MORENE_pages/scent_personality_assets"
OUT_BASE = "/Users/morrislin/mw-social-assets/MORENE"

# =====================
# 字體
# =====================
FONT_EN_BOLD = "/System/Library/Fonts/Futura.ttc"
FONT_EN = "/System/Library/Fonts/HelveticaNeue.ttc"
FONT_ZH = "/System/Library/Fonts/STHeiti Medium.ttc"
FONT_MONO = "/Library/Fonts/Arial Unicode.ttf"

def font(path, size, index=0):
    try:
        return ImageFont.truetype(path, size, index=index)
    except Exception:
        return ImageFont.truetype(FONT_EN, size)

# =====================
# 色彩工具
# =====================
def hex2rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def replace_background_color(img_arr, target_rgb, source_rgb=(215, 170, 40), tolerance=60):
    """
    把源色(棚拍黃色背景)換成目標色,保留明度變化(影子)。
    source_rgb: 棚拍底色採樣值(芥末黃 ~215,170,40)
    tolerance: 色相距離閾值
    """
    img = img_arr.astype(np.float32) / 255.0
    # 轉 HSV
    h, w, c = img.shape
    hsv = np.zeros_like(img)
    for i in range(h):
        for j in range(w):
            r, g, b = img[i, j, :3]
            hsv[i, j, 0], hsv[i, j, 1], hsv[i, j, 2] = colorsys.rgb_to_hsv(r, g, b)

    # 源色 HSV
    sr, sg, sb = [x/255 for x in source_rgb]
    src_h, src_s, src_v = colorsys.rgb_to_hsv(sr, sg, sb)

    # 目標色 HSV
    tr, tg, tb = [x/255 for x in target_rgb]
    tgt_h, tgt_s, tgt_v = colorsys.rgb_to_hsv(tr, tg, tb)

    # 遮罩: 色相接近且飽和度>0.2
    h_diff = np.abs(hsv[:, :, 0] - src_h)
    h_diff = np.minimum(h_diff, 1 - h_diff)  # 環形
    mask = (h_diff < tolerance/360.0) & (hsv[:, :, 1] > 0.15)

    # 替換: 保留明度比例,換色相+飽和度
    result = img.copy()
    for i in range(h):
        for j in range(w):
            if mask[i, j]:
                orig_v = hsv[i, j, 2]
                # 明度比例(影子=暗,高亮=亮)
                v_ratio = orig_v / (src_v + 1e-6)
                new_v = min(1.0, tgt_v * v_ratio)
                # 飽和度略微衰減在陰影區
                new_s = tgt_s * min(1.0, v_ratio * 0.9 + 0.1)
                nr, ng, nb = colorsys.hsv_to_rgb(tgt_h, new_s, new_v)
                result[i, j, 0] = nr
                result[i, j, 1] = ng
                result[i, j, 2] = nb
                if c == 4:
                    result[i, j, 3] = img[i, j, 3]

    return (result * 255).astype(np.uint8)

def recolor_photo_fast(src_path, target_hex, source_hex="#D7AA28", tolerance=55):
    """
    快速色相替換(向量化版)
    """
    img = Image.open(src_path).convert('RGB')
    arr = np.array(img).astype(np.float32) / 255.0

    # 源/目標 RGB
    sr, sg, sb = [x/255 for x in hex2rgb(source_hex)]
    tr, tg, tb = [x/255 for x in hex2rgb(target_hex)]

    src_h, src_s, src_v = colorsys.rgb_to_hsv(sr, sg, sb)
    tgt_h, tgt_s, tgt_v = colorsys.rgb_to_hsv(tr, tg, tb)

    # 轉 HSV — 向量化
    # PIL 沒有向量 HSV; 用 colorsys 太慢，改用 numpy 公式
    R, G, B = arr[:,:,0], arr[:,:,1], arr[:,:,2]
    Cmax = np.maximum(np.maximum(R, G), B)
    Cmin = np.minimum(np.minimum(R, G), B)
    delta = Cmax - Cmin + 1e-8

    # Hue
    H = np.zeros_like(R)
    mask_r = (Cmax == R) & (delta > 1e-7)
    mask_g = (Cmax == G) & (delta > 1e-7)
    mask_b = (Cmax == B) & (delta > 1e-7)
    H[mask_r] = ((G[mask_r] - B[mask_r]) / delta[mask_r]) % 6
    H[mask_g] = ((B[mask_g] - R[mask_g]) / delta[mask_g]) + 2
    H[mask_b] = ((R[mask_b] - G[mask_b]) / delta[mask_b]) + 4
    H = H / 6.0  # 0-1

    S = np.where(Cmax > 1e-7, delta / Cmax, 0.0)
    V = Cmax

    # 遮罩: 色相接近源色
    h_diff = np.abs(H - src_h)
    h_diff = np.minimum(h_diff, 1 - h_diff)
    px_mask = (h_diff < tolerance / 360.0) & (S > 0.15)

    # 替換
    new_H = np.where(px_mask, tgt_h, H)
    v_ratio = np.where(src_v > 0, V / src_v, 1.0)
    new_V = np.where(px_mask, np.clip(tgt_v * v_ratio, 0, 1), V)
    new_S = np.where(px_mask, np.clip(tgt_s * (v_ratio * 0.85 + 0.15), 0, 1), S)

    # HSV -> RGB
    Hi = (new_H * 6).astype(int) % 6
    f_ = new_H * 6 - np.floor(new_H * 6)
    p = new_V * (1 - new_S)
    q = new_V * (1 - f_ * new_S)
    t_ = new_V * (1 - (1 - f_) * new_S)

    R2 = np.select([Hi==0,Hi==1,Hi==2,Hi==3,Hi==4,Hi==5],
                   [new_V, q, p, p, t_, new_V])
    G2 = np.select([Hi==0,Hi==1,Hi==2,Hi==3,Hi==4,Hi==5],
                   [t_, new_V, new_V, q, p, p])
    B2 = np.select([Hi==0,Hi==1,Hi==2,Hi==3,Hi==4,Hi==5],
                   [p, p, t_, new_V, new_V, q])

    result = np.stack([R2, G2, B2], axis=2)
    result = np.clip(result * 255, 0, 255).astype(np.uint8)
    return Image.fromarray(result)

# =====================
# 構圖函式
# =====================
def fit_bottle(bottle_img, canvas_w, canvas_h, scale=0.72, anchor_bottom_frac=0.88):
    """
    把瓶子圖縮放並貼到畫布,瓶底對齊畫布底部 anchor_bottom_frac 處,水平居中。
    """
    bw, bh = bottle_img.size
    target_h = int(canvas_h * scale)
    target_w = int(bw * target_h / bh)
    bottle_r = bottle_img.resize((target_w, target_h), Image.LANCZOS)
    x = (canvas_w - target_w) // 2
    y = int(canvas_h * anchor_bottom_frac) - target_h
    return bottle_r, x, y

def make_card(
    bottle_src,          # 側拍 JPG 路徑
    out_path,            # 輸出 PNG 路徑
    bg_hex,              # 目標底色
    w, h,                # 尺寸
    text_lines,          # [(text, font_path, size, color_hex, x_frac, y_frac, anchor)]
    src_bg_hex="#D7AA28",# 棚拍底色
    bottle_scale=0.70,
    bottle_bottom_frac=0.90,
    tolerance=55,
):
    """
    通用製卡函式
    anchor: 'tl' | 'tc' | 'tr' | 'bl' | 'bc' | 'br' | 'ml' | 'mc' | 'mr'
    x_frac/y_frac: 相對畫布比例座標
    """
    # 1. 色相替換
    recolored = recolor_photo_fast(bottle_src, bg_hex, src_bg_hex, tolerance)

    # 2. 裁切 + 縮放至目標尺寸(保持等比,再填色)
    orig_w, orig_h = recolored.size
    # 先把照片縮到高度等於目標高度,再取中間 w 寬
    scale_h = h / orig_h
    new_w = int(orig_w * scale_h)
    recolored = recolored.resize((new_w, h), Image.LANCZOS)
    # 裁中間
    left = (new_w - w) // 2
    recolored = recolored.crop((left, 0, left + w, h))

    canvas = recolored

    # 3. 文字疊加
    draw = ImageDraw.Draw(canvas)
    for (text, fpath, fsize, color_hex, xf, yf, anchor_str) in text_lines:
        f = font(fpath, fsize)
        color = hex2rgb(color_hex)
        px = int(w * xf)
        py = int(h * yf)
        # PIL ImageDraw.text anchor
        anchor_map = {
            'tl': 'la', 'tc': 'ma', 'tr': 'ra',
            'ml': 'lm', 'mc': 'mm', 'mr': 'rm',
            'bl': 'ld', 'bc': 'md', 'br': 'rd',
        }
        a = anchor_map.get(anchor_str, 'la')
        draw.text((px, py), text, font=f, fill=color, anchor=a)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    canvas.save(out_path, 'PNG', optimize=True)
    print(f"  saved: {out_path}")

# =====================
# 各卡定義
# =====================

# 共用色票
C_CREAM   = "#EDE7DC"
C_BLACK   = "#1A1714"
C_TERRA   = "#A85539"   # 陶土
C_CARAMEL = "#C9853E"   # 焦糖
C_MUSTARD = "#E8CE8C"   # 芥末黃(VIS)
C_SAGE    = "#8DBFBE"   # 霧藍綠
C_LEMON   = "#E2C93A"   # 檸檬黃(接近 feed)
C_ORANGE  = "#E8622A"   # 飽和橘(feed 用,非 Savor 商標色; task 明確指定)
C_GREEN   = "#3A7D44"   # 草綠(feed)
C_WHITE   = "#FFFFFF"

# 棚拍底色(所有側拍都是同一組棚拍,芥末黃 bg)
SRC_BG = "#D7AA28"

def get_bottle(eo_name):
    """找側拍 JPG"""
    dirs = {
        "玫瑰天竺葵": f"{BASE_PROD}/5MOEO025_玫瑰天竺葵/MORENE_精油瓶_側拍_玫瑰天竺葵.jpg",
        "伊蘭":       f"{BASE_PROD}/伊蘭/MORENE_精油瓶_側拍_伊蘭.jpg",
        "乳香":       f"{BASE_PROD}/5MOEO009_乳香/MORENE_精油瓶_側拍_乳香.jpg",
        "甜橙":       f"{BASE_PROD}/甜橙/MORENE_精油瓶_側拍_甜橙.jpg",
        "苦橙葉":     f"{BASE_PROD}/苦橙葉/MORENE_精油瓶_側拍_苦橙葉.jpg",
    }
    return dirs.get(eo_name)

def make_all():

    # -----------------------------------------------------------------------
    # W29 / INFP — 玫瑰天竺葵 / 陶土粉 / 1080×1350
    # -----------------------------------------------------------------------
    print("W29 INFP...")
    make_card(
        bottle_src=get_bottle("玫瑰天竺葵"),
        out_path=f"{OUT_BASE}/W29/IG/MORENE_W29_INFP.png",
        bg_hex=C_TERRA,
        w=1080, h=1350,
        src_bg_hex=SRC_BG,
        bottle_scale=0.74,
        bottle_bottom_frac=0.92,
        tolerance=58,
        text_lines=[
            # MORENE 字標 — 左上
            ("MORENE", FONT_EN_BOLD, 38, C_CREAM, 0.055, 0.052, "tl"),
            # 型號大字
            ("INFP", FONT_EN_BOLD, 120, C_CREAM, 0.055, 0.12, "tl"),
            # 副標
            ("未完成的詩", FONT_ZH, 42, C_CREAM, 0.055, 0.285, "tl"),
            # 引用
            ('「我棲居於可能──一座比散文更美的屋宇」', FONT_ZH, 22, C_CREAM, 0.055, 0.355, "tl"),
            ("— Emily Dickinson, 詩 466", FONT_EN, 18, C_CREAM, 0.055, 0.395, "tl"),
            # 底部小字
            ("ROSE GERANIUM · SCENT PERSONALITY", FONT_EN, 20, C_CREAM, 0.055, 0.945, "tl"),
        ],
    )

    # -----------------------------------------------------------------------
    # W29 / ENFP — 伊蘭 / 橘 / 1080×1350
    # -----------------------------------------------------------------------
    print("W29 ENFP...")
    make_card(
        bottle_src=get_bottle("伊蘭"),
        out_path=f"{OUT_BASE}/W29/IG/MORENE_W29_ENFP.png",
        bg_hex=C_ORANGE,
        w=1080, h=1350,
        src_bg_hex=SRC_BG,
        bottle_scale=0.74,
        bottle_bottom_frac=0.92,
        tolerance=58,
        text_lines=[
            ("MORENE", FONT_EN_BOLD, 38, C_BLACK, 0.055, 0.052, "tl"),
            ("ENFP", FONT_EN_BOLD, 120, C_BLACK, 0.055, 0.12, "tl"),
            ("點燃全場的火花", FONT_ZH, 42, C_BLACK, 0.055, 0.285, "tl"),
            ('「我歌唱自己,我讚美自己」', FONT_ZH, 22, C_BLACK, 0.055, 0.355, "tl"),
            ("— Walt Whitman, Song of Myself", FONT_EN, 18, C_BLACK, 0.055, 0.395, "tl"),
            ("YLANG YLANG · SCENT PERSONALITY", FONT_EN, 20, C_BLACK, 0.055, 0.945, "tl"),
        ],
    )

    # -----------------------------------------------------------------------
    # W27 / IG p1 — 瓶+滴管 / 奶白 / 1080×1350
    # 用玫瑰天竺葵側拍替代(最完整)
    # -----------------------------------------------------------------------
    print("W27 IG p1...")
    make_card(
        bottle_src=get_bottle("玫瑰天竺葵"),
        out_path=f"{OUT_BASE}/W27/IG/MORENE_W27_p1.png",
        bg_hex="#E8E0D0",   # 奶白接近 C_CREAM 但稍飽和
        w=1080, h=1350,
        src_bg_hex=SRC_BG,
        bottle_scale=0.72,
        bottle_bottom_frac=0.90,
        tolerance=58,
        text_lines=[
            ("MORENE", FONT_EN_BOLD, 38, C_BLACK, 0.055, 0.052, "tl"),
            ("SCENT", FONT_EN_BOLD, 96, C_BLACK, 0.055, 0.12, "tl"),
            ("PERSONALITY", FONT_EN_BOLD, 64, C_BLACK, 0.055, 0.245, "tl"),
            ("16 TYPES", FONT_EN_BOLD, 52, C_TERRA, 0.055, 0.330, "tl"),
            ("香氣人格", FONT_ZH, 36, C_BLACK, 0.055, 0.405, "tl"),
            ("你是哪一型?", FONT_ZH, 28, C_BLACK, 0.055, 0.455, "tl"),
            ("MORENE.COM.TW", FONT_EN, 20, C_BLACK, 0.055, 0.945, "tl"),
        ],
    )

    # -----------------------------------------------------------------------
    # W27 / FB hero — 芥末黃 / 1080×1080
    # -----------------------------------------------------------------------
    print("W27 FB hero...")
    make_card(
        bottle_src=get_bottle("玫瑰天竺葵"),
        out_path=f"{OUT_BASE}/W27/FB/MORENE_W27_FB_hero.png",
        bg_hex=C_MUSTARD,
        w=1080, h=1080,
        src_bg_hex=SRC_BG,
        bottle_scale=0.68,
        bottle_bottom_frac=0.92,
        tolerance=58,
        text_lines=[
            ("MORENE", FONT_EN_BOLD, 38, C_BLACK, 0.055, 0.052, "tl"),
            ("你是哪一型", FONT_ZH, 68, C_BLACK, 0.055, 0.105, "tl"),
            ("香氣人格?", FONT_ZH, 68, C_BLACK, 0.055, 0.185, "tl"),
            # 老子引用
            ('"知人者智,自知者明。"', FONT_ZH, 22, C_BLACK, 0.055, 0.280, "tl"),
            ("— 老子《道德經》三十三章", FONT_ZH, 18, C_BLACK, 0.055, 0.315, "tl"),
            ("SCENT PERSONALITY · 香氣人格 · W27", FONT_EN, 18, C_BLACK, 0.055, 0.940, "tl"),
        ],
    )

    # -----------------------------------------------------------------------
    # W27 / Reels cover — 草綠 / 1080×1920
    # -----------------------------------------------------------------------
    print("W27 Reels cover...")
    make_card(
        bottle_src=get_bottle("苦橙葉"),
        out_path=f"{OUT_BASE}/W27/Reels/MORENE_W27_Reels_cover.png",
        bg_hex=C_GREEN,
        w=1080, h=1920,
        src_bg_hex=SRC_BG,
        bottle_scale=0.62,
        bottle_bottom_frac=0.88,
        tolerance=58,
        text_lines=[
            ("MORENE", FONT_EN_BOLD, 42, C_WHITE, 0.055, 0.045, "tl"),
            ("3 秒", FONT_ZH, 110, C_WHITE, 0.055, 0.10, "tl"),
            ("測香氣人格", FONT_ZH, 68, C_WHITE, 0.055, 0.255, "tl"),
            ("16 TYPES · 8 QUESTIONS · 1 SCENT", FONT_EN, 24, C_WHITE, 0.055, 0.345, "tl"),
            ("MORENE.COM.TW", FONT_EN, 22, C_WHITE, 0.055, 0.940, "tl"),
        ],
    )

    # -----------------------------------------------------------------------
    # W28 / IG p1 — 四瓶並排 / 草綠 / 1080×1350
    # 製作四瓶橫排合圖
    # -----------------------------------------------------------------------
    print("W28 IG p1 (4-bottle)...")
    make_w28_p1()

    # -----------------------------------------------------------------------
    # W29 / Reels cover — 橘 / 1080×1920
    # -----------------------------------------------------------------------
    print("W29 Reels cover...")
    make_card(
        bottle_src=get_bottle("玫瑰天竺葵"),
        out_path=f"{OUT_BASE}/W29/Reels/MORENE_W29_Reels_cover.png",
        bg_hex=C_ORANGE,
        w=1080, h=1920,
        src_bg_hex=SRC_BG,
        bottle_scale=0.60,
        bottle_bottom_frac=0.86,
        tolerance=58,
        text_lines=[
            ("MORENE", FONT_EN_BOLD, 42, C_BLACK, 0.055, 0.045, "tl"),
            ("拆解", FONT_ZH, 110, C_BLACK, 0.055, 0.10, "tl"),
            ("一型", FONT_ZH, 110, C_BLACK, 0.055, 0.235, "tl"),
            ("INFP × ENFP  花香家族", FONT_ZH, 30, C_BLACK, 0.055, 0.370, "tl"),
            ("SCENT PERSONALITY W29", FONT_EN, 22, C_BLACK, 0.055, 0.940, "tl"),
        ],
    )

    # -----------------------------------------------------------------------
    # W30 / IG p1 — 三瓶並排 / 草綠 / 1080×1350
    # -----------------------------------------------------------------------
    print("W30 IG p1 (3-bottle)...")
    make_w30_p1()

    # -----------------------------------------------------------------------
    # W30 / FB closing — 奶白 / 1080×1080
    # -----------------------------------------------------------------------
    print("W30 FB closing...")
    make_card(
        bottle_src=get_bottle("甜橙"),
        out_path=f"{OUT_BASE}/W30/FB/MORENE_W30_FB_closing.png",
        bg_hex="#EDE7DC",
        w=1080, h=1080,
        src_bg_hex=SRC_BG,
        bottle_scale=0.66,
        bottle_bottom_frac=0.90,
        tolerance=58,
        text_lines=[
            ("MORENE", FONT_EN_BOLD, 38, C_BLACK, 0.055, 0.052, "tl"),
            # 小王子引用
            ('「只有用心才能看清;', FONT_ZH, 26, C_BLACK, 0.055, 0.10, "tl"),
            ('真正重要的東西,肉眼是看不見的。」', FONT_ZH, 26, C_BLACK, 0.055, 0.143, "tl"),
            ("— Antoine de Saint-Exupéry, Le Petit Prince", FONT_EN, 18, C_BLACK, 0.055, 0.190, "tl"),
            ("謝謝一起玩香氣人格", FONT_ZH, 36, C_BLACK, 0.055, 0.255, "tl"),
            ("找到你的命定香氣了嗎?", FONT_ZH, 28, C_BLACK, 0.055, 0.308, "tl"),
            ("MORENE.COM.TW · W30", FONT_EN, 20, C_BLACK, 0.055, 0.940, "tl"),
        ],
    )

    print("\n全部完成。")


def make_w28_p1():
    """
    W28: 四瓶並排 (伊蘭/乳香/苦橙葉/甜橙) on 草綠 1080×1350
    """
    canvas_w, canvas_h = 1080, 1350
    bg_hex = C_GREEN
    bg_rgb = hex2rgb(bg_hex)

    canvas = Image.new('RGB', (canvas_w, canvas_h), bg_rgb)
    draw = ImageDraw.Draw(canvas)

    bottles = ["伊蘭", "乳香", "苦橙葉", "甜橙"]
    n = len(bottles)
    margin = 40
    spacing = 18
    bottle_target_h = int(canvas_h * 0.50)
    avail_w = canvas_w - 2 * margin - (n - 1) * spacing
    per_w = avail_w // n

    y_bottle_bottom = int(canvas_h * 0.82)

    for i, name in enumerate(bottles):
        src = get_bottle(name)
        if not src or not os.path.exists(src):
            print(f"  warning: 找不到 {name} 側拍,跳過")
            continue
        recolored = recolor_photo_fast(src, bg_hex, SRC_BG, 58)
        # 縮到目標高度
        orig_w, orig_h = recolored.size
        scale = bottle_target_h / orig_h
        bw = int(orig_w * scale)
        bottle_r = recolored.resize((bw, bottle_target_h), Image.LANCZOS)
        # 裁寬到 per_w(取中)
        if bw > per_w:
            crop_l = (bw - per_w) // 2
            bottle_r = bottle_r.crop((crop_l, 0, crop_l + per_w, bottle_target_h))
        x = margin + i * (per_w + spacing) + (per_w - bottle_r.width) // 2
        y = y_bottle_bottom - bottle_target_h
        canvas.paste(bottle_r, (x, y))

    # 文字
    draw.text((int(canvas_w * 0.055), int(canvas_h * 0.052)), "MORENE",
              font=font(FONT_EN_BOLD, 38), fill=hex2rgb(C_WHITE), anchor="la")
    draw.text((int(canvas_w * 0.055), int(canvas_h * 0.10)), "四大",
              font=font(FONT_ZH, 92), fill=hex2rgb(C_WHITE), anchor="la")
    draw.text((int(canvas_w * 0.055), int(canvas_h * 0.215)), "香氣家族",
              font=font(FONT_ZH, 68), fill=hex2rgb(C_WHITE), anchor="la")
    draw.text((int(canvas_w * 0.055), int(canvas_h * 0.308)),
              "FLORAL · RESINOUS · CITRUS · GREEN",
              font=font(FONT_EN, 22), fill=hex2rgb(C_WHITE), anchor="la")
    draw.text((int(canvas_w * 0.055), int(canvas_h * 0.945)),
              "SCENT PERSONALITY · 香氣人格 · W28",
              font=font(FONT_EN, 20), fill=hex2rgb(C_WHITE), anchor="la")

    out_path = f"{OUT_BASE}/W28/IG/MORENE_W28_p1.png"
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    canvas.save(out_path, 'PNG', optimize=True)
    print(f"  saved: {out_path}")


def make_w30_p1():
    """
    W30: 三支單方並排 (玫瑰天竺葵/伊蘭/甜橙) on 芥末黃 1080×1350
    """
    canvas_w, canvas_h = 1080, 1350
    bg_hex = C_MUSTARD
    bg_rgb = hex2rgb(bg_hex)

    canvas = Image.new('RGB', (canvas_w, canvas_h), bg_rgb)
    draw = ImageDraw.Draw(canvas)

    bottles = ["玫瑰天竺葵", "甜橙", "伊蘭"]
    n = len(bottles)
    margin = 55
    spacing = 22
    bottle_target_h = int(canvas_h * 0.52)
    avail_w = canvas_w - 2 * margin - (n - 1) * spacing
    per_w = avail_w // n

    y_bottle_bottom = int(canvas_h * 0.84)

    for i, name in enumerate(bottles):
        src = get_bottle(name)
        if not src or not os.path.exists(src):
            print(f"  warning: 找不到 {name},跳過")
            continue
        recolored = recolor_photo_fast(src, bg_hex, SRC_BG, 58)
        orig_w, orig_h = recolored.size
        scale = bottle_target_h / orig_h
        bw = int(orig_w * scale)
        bottle_r = recolored.resize((bw, bottle_target_h), Image.LANCZOS)
        if bw > per_w:
            crop_l = (bw - per_w) // 2
            bottle_r = bottle_r.crop((crop_l, 0, crop_l + per_w, bottle_target_h))
        x = margin + i * (per_w + spacing) + (per_w - bottle_r.width) // 2
        y = y_bottle_bottom - bottle_target_h
        canvas.paste(bottle_r, (x, y))

    draw.text((int(canvas_w * 0.055), int(canvas_h * 0.052)), "MORENE",
              font=font(FONT_EN_BOLD, 38), fill=hex2rgb(C_BLACK), anchor="la")
    draw.text((int(canvas_w * 0.055), int(canvas_h * 0.10)), "人氣 TOP",
              font=font(FONT_ZH, 82), fill=hex2rgb(C_BLACK), anchor="la")
    draw.text((int(canvas_w * 0.055), int(canvas_h * 0.225)), "命定組合",
              font=font(FONT_ZH, 60), fill=hex2rgb(C_BLACK), anchor="la")
    draw.text((int(canvas_w * 0.055), int(canvas_h * 0.310)),
              "BEST SELLERS · SCENT PERSONALITY W30",
              font=font(FONT_EN, 22), fill=hex2rgb(C_BLACK), anchor="la")
    draw.text((int(canvas_w * 0.055), int(canvas_h * 0.945)),
              "MORENE.COM.TW",
              font=font(FONT_EN, 20), fill=hex2rgb(C_BLACK), anchor="la")

    out_path = f"{OUT_BASE}/W30/IG/MORENE_W30_p1.png"
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    canvas.save(out_path, 'PNG', optimize=True)
    print(f"  saved: {out_path}")


if __name__ == "__main__":
    make_all()
