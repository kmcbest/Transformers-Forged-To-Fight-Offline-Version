import sys
import os
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(SCRIPT_DIR, "runes")
os.makedirs(OUT_DIR, exist_ok=True)

SIZE = 512
SS = 2  # 2x supersampling for razor-sharp edges
S = SIZE * SS
C = S / 2.0


def pt(r, deg):
    rad = math.radians(deg - 90)
    return (C + r * math.cos(rad), C + r * math.sin(rad))


def poly_pts(r, sides, rot_deg=0):
    return [pt(r, rot_deg + i * 360.0 / sides) for i in range(sides)]


def compose_glow(mask_draw_fn, glow_color, core_color, outer_blur=28, mid_blur=10, inner_blur=3,
                 glow_strength=1.35, mid_strength=1.0, core_strength=1.0):
    """Render a crisp supersampled RGBA glowing rune on transparent background."""
    mask_hi = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(mask_hi)
    mask_draw_fn(d)
    mask = mask_hi.resize((SIZE, SIZE), Image.Resampling.LANCZOS)

    def tinted_layer(m_img, rgb, alpha_mult=1.0):
        arr = np.array(m_img, dtype=np.float32) * alpha_mult
        arr = np.clip(arr, 0, 255).astype(np.uint8)
        out = np.zeros((SIZE, SIZE, 4), dtype=np.uint8)
        out[..., 0] = rgb[0]
        out[..., 1] = rgb[1]
        out[..., 2] = rgb[2]
        out[..., 3] = arr
        return Image.fromarray(out, mode="RGBA")

    outer_m = mask.filter(ImageFilter.GaussianBlur(outer_blur))
    mid_m = mask.filter(ImageFilter.GaussianBlur(mid_blur))
    inner_m = mask.filter(ImageFilter.GaussianBlur(inner_blur))

    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    canvas = Image.alpha_composite(canvas, tinted_layer(outer_m, glow_color, glow_strength))
    canvas = Image.alpha_composite(canvas, tinted_layer(mid_m, glow_color, mid_strength))
    canvas = Image.alpha_composite(canvas, tinted_layer(inner_m, core_color, 0.75))
    canvas = Image.alpha_composite(canvas, tinted_layer(mask, core_color, core_strength))
    return canvas


def draw_tick_ring(d, r_in, r_out, count, width=6, skip_angles=()):
    for i in range(count):
        ang = i * 360.0 / count
        if any(abs((ang - s + 180) % 360 - 180) < 6 for s in skip_angles):
            continue
        d.line([pt(r_in, ang), pt(r_out, ang)], fill=255, width=width)


def draw_arc_ring(d, r, width, segments):
    bbox = [C - r, C - r, C + r, C + r]
    for a0, a1 in segments:
        d.arc(bbox, start=a0 - 90, end=a1 - 90, fill=255, width=width)


def draw_accent_layer(mask_draw_fn, color, blur=12, alpha=0.85):
    mask_hi = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(mask_hi)
    mask_draw_fn(d)
    mask = mask_hi.resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    blur_m = mask.filter(ImageFilter.GaussianBlur(blur))

    def tint(m, rgb, mult):
        arr = np.clip(np.array(m, dtype=np.float32) * mult, 0, 255).astype(np.uint8)
        out = np.zeros((SIZE, SIZE, 4), dtype=np.uint8)
        out[..., 0], out[..., 1], out[..., 2], out[..., 3] = rgb[0], rgb[1], rgb[2], arr
        return Image.fromarray(out, mode="RGBA")

    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    canvas = Image.alpha_composite(canvas, tint(blur_m, color, alpha))
    canvas = Image.alpha_composite(canvas, tint(mask, (255, 255, 255), alpha * 0.9))
    return canvas


# 1. 永夜符文 (Eternal Night) — Deep Violet Eclipse + Seal Cross
def make_eternal_night():
    def main(d):
        draw_arc_ring(d, 400, 12, [(12, 78), (102, 168), (192, 258), (282, 348)])
        d.polygon(poly_pts(355, 6, 0), outline=255, width=14)
        for ang in (0, 90, 180, 270):
            cx, cy = pt(400, ang)
            d.polygon([(cx, cy - 22), (cx + 16, cy), (cx, cy + 22), (cx - 16, cy)], fill=255)
        draw_tick_ring(d, 300, 326, 24, width=6, skip_angles=(0, 90, 180, 270))
        d.ellipse([C - 210, C - 210, C + 210, C + 210], fill=255)
        d.ellipse([C - 135, C - 215, C + 245, C + 165], fill=0)
        d.ellipse([C - 245, C - 245, C + 245, C + 245], outline=255, width=12)
        d.line([pt(230, 45), pt(230, 225)], fill=255, width=18)
        d.line([pt(230, 135), pt(230, 315)], fill=255, width=18)
        d.polygon([(C + 35, C - 105), (C + 68, C - 40), (C + 35, C + 25), (C + 2, C - 40)], fill=255)

    def accent(d):
        for ang in (30, 150, 270):
            d.line([pt(355, ang), pt(435, ang)], fill=255, width=10)

    img = compose_glow(main, (155, 77, 255), (242, 222, 255), outer_blur=26, mid_blur=9)
    return Image.alpha_composite(img, draw_accent_layer(accent, (217, 70, 239), blur=10, alpha=0.8))


# 2. 流芳符文 (Flowing Legacy) — Energon Cyan-Blue + Purple Shield + Flow Arcs
def make_flowing_legacy():
    def main(d):
        draw_arc_ring(d, 405, 16, [(20, 150), (200, 330)])
        for ang in (150, 330):
            px, py = pt(405, ang)
            t1 = pt(435, ang - 10)
            t2 = pt(375, ang - 10)
            d.polygon([(px, py), t1, t2], fill=255)
        draw_tick_ring(d, 345, 368, 12, width=7)
        shield = [
            (C, C - 275),
            (C + 225, C - 175),
            (C + 195, C + 65),
            (C, C + 285),
            (C - 195, C + 65),
            (C - 225, C - 175),
        ]
        d.polygon(shield, outline=255, width=20)
        shield_in = [
            (C, C - 210),
            (C + 165, C - 135),
            (C + 140, C + 45),
            (C, C + 215),
            (C - 140, C + 45),
            (C - 165, C - 135),
        ]
        d.polygon(shield_in, outline=255, width=10)
        d.rectangle([C - 22, C - 125, C + 22, C + 125], fill=255)
        d.rectangle([C - 125, C - 22, C + 125, C + 22], fill=255)
        d.polygon([(C, C - 58), (C + 58, C), (C, C + 58), (C - 58, C)], fill=0)
        d.polygon([(C, C - 34), (C + 34, C), (C, C + 34), (C - 34, C)], fill=255)

    def accent(d):
        for ang in (45, 135, 225, 315):
            d.line([pt(280, ang), pt(335, ang)], fill=255, width=10)
        d.ellipse([C - 295, C - 295, C + 295, C + 295], outline=255, width=5)

    img = compose_glow(main, (124, 92, 255), (224, 244, 255), outer_blur=26, mid_blur=9)
    return Image.alpha_composite(img, draw_accent_layer(accent, (56, 189, 248), blur=12, alpha=0.9))


# 3. 防爆符文 (Anti-Crit) — Amber Gold Octagon + Reticle + Ban Slash
def make_anti_crit():
    def main(d):
        d.polygon(poly_pts(405, 8, 22.5), outline=255, width=18)
        draw_arc_ring(d, 330, 12, [(15, 75), (105, 165), (195, 255), (285, 345)])
        for ang in (0, 90, 180, 270):
            d.line([pt(435, ang), pt(165, ang)], fill=255, width=20)
            p1 = pt(455, ang)
            p2 = pt(420, ang - 8)
            p3 = pt(420, ang + 8)
            d.polygon([p1, p2, p3], fill=255)
        d.polygon([(C, C - 175), (C + 175, C), (C, C + 175), (C - 175, C)], outline=255, width=20)
        d.line([pt(195, 315), pt(195, 135)], fill=255, width=24)
        for ang in (45, 135, 225, 315):
            d.line([pt(255, ang), pt(305, ang)], fill=255, width=12)

    def accent(d):
        for ang in (45, 225):
            d.polygon([pt(220, ang), pt(245, ang - 12), pt(275, ang), pt(245, ang + 12)], fill=255)

    img = compose_glow(main, (245, 158, 11), (255, 248, 200), outer_blur=26, mid_blur=9)
    return Image.alpha_composite(img, draw_accent_layer(accent, (251, 191, 36), blur=10, alpha=0.85))


# 4. 禁断符文 (Forbidden) — Crimson Red Warning Hex + Triple Lock + Heavy X
def make_forbidden():
    def main(d):
        d.polygon(poly_pts(415, 6, 30), outline=255, width=18)
        d.polygon(poly_pts(345, 6, 30), outline=255, width=10)
        for ang in (45, 135):
            d.line([pt(275, ang), pt(275, ang + 180)], fill=255, width=30)
        for offset in (-54, 0, 54):
            d.rectangle([C + offset - 16, C - 305, C + offset + 16, C - 245], fill=255)
            d.rectangle([C + offset - 16, C + 245, C + offset + 16, C + 305], fill=255)
        d.polygon([(C, C - 115), (C + 92, C), (C, C + 115), (C - 92, C)], fill=0)
        d.polygon([(C, C - 115), (C + 92, C), (C, C + 115), (C - 92, C)], outline=255, width=16)
        d.polygon([(C, C - 48), (C + 36, C), (C, C + 48), (C - 36, C)], fill=255)

    def accent(d):
        for ang in (0, 180):
            p1 = pt(455, ang)
            p2 = pt(390, ang - 10)
            p3 = pt(390, ang + 10)
            d.polygon([p1, p2, p3], fill=255)
        draw_tick_ring(d, 285, 315, 12, width=8, skip_angles=(0, 180))

    img = compose_glow(main, (239, 68, 68), (255, 224, 224), outer_blur=28, mid_blur=9, glow_strength=1.4)
    return Image.alpha_composite(img, draw_accent_layer(accent, (255, 50, 90), blur=10, alpha=0.8))


# 5. 夜莺符文 (Nightingale) — Ice Cyan / Silver Wings + Execution Blade
def make_nightingale():
    def main(d):
        draw_arc_ring(d, 385, 10, [(20, 160), (200, 340)])
        blade = [
            (C, C - 415),
            (C + 46, C - 140),
            (C + 24, C + 190),
            (C, C + 360),
            (C - 24, C + 190),
            (C - 46, C - 140),
        ]
        d.polygon(blade, fill=255)
        d.polygon([(C, C - 280), (C + 14, C - 80), (C, C + 115), (C - 14, C - 80)], fill=0)

        for sgn in (-1, 1):
            w1 = [
                (C + sgn * 62, C - 80),
                (C + sgn * 285, C - 225),
                (C + sgn * 415, C - 175),
                (C + sgn * 265, C - 65),
                (C + sgn * 82, C - 15),
            ]
            d.polygon(w1, fill=255)
            w2 = [
                (C + sgn * 68, C + 5),
                (C + sgn * 330, C - 75),
                (C + sgn * 245, C + 25),
                (C + sgn * 72, C + 62),
            ]
            d.polygon(w2, fill=255)
            w3 = [
                (C + sgn * 58, C + 78),
                (C + sgn * 235, C + 45),
                (C + sgn * 175, C + 135),
                (C + sgn * 55, C + 135),
            ]
            d.polygon(w3, fill=255)

        d.polygon([(C, C - 105), (C + 105, C), (C, C + 105), (C - 105, C)], outline=255, width=14)

    def accent(d):
        for dy in (-310, -255):
            d.line([(C - 95, C + dy + 55), (C, C + dy), (C + 95, C + dy + 55)], fill=255, width=10)

    img = compose_glow(main, (34, 211, 238), (235, 250, 255), outer_blur=26, mid_blur=9)
    return Image.alpha_composite(img, draw_accent_layer(accent, (125, 211, 252), blur=12, alpha=0.85))


RUNES = [
    ("rune_eternal_night.png", "永夜符文", "M1-L1-L2-M2 · 禁回血/不朽", make_eternal_night),
    ("rune_flowing_legacy.png", "流芳符文", "M1-L1-L2-L3-L4 · 蓝盾转紫盾", make_flowing_legacy),
    ("rune_anti_crit.png", "防爆符文", "R1-M1-L1 · 禁止暴击", make_anti_crit),
    ("rune_forbidden.png", "禁断符文", "L1-M1-L2-M2 · 锁定SP3", make_forbidden),
    ("rune_nightingale.png", "夜莺符文", "R1-R2-R3 / SP3 · 10%斩杀", make_nightingale),
]


def main():
    imgs = []
    for fn, title, sub, builder in RUNES:
        im = builder()
        out_p = os.path.join(OUT_DIR, fn)
        im.save(out_p, "PNG")
        imgs.append((fn, title, sub, im))
        print(f"Saved {out_p} ({os.path.getsize(out_p)} bytes)")

    W, H = 1280, 760
    sheet = Image.new("RGBA", (W, H), (10, 14, 24, 255))
    sd = ImageDraw.Draw(sheet)

    for x in range(0, W, 40):
        sd.line([(x, 0), (x, H)], fill=(22, 34, 56, 120), width=1)
    for y in range(0, H, 40):
        sd.line([(0, y), (W, y)], fill=(22, 34, 56, 120), width=1)

    font_title = font_sub = font_hdr = None
    for fp in [
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
    ]:
        if os.path.exists(fp):
            font_hdr = ImageFont.truetype(fp, 28)
            font_title = ImageFont.truetype(fp, 22)
            font_sub = ImageFont.truetype(fp, 15)
            break
    if font_hdr is None:
        font_hdr = font_title = font_sub = ImageFont.load_default()

    sd.text((40, 24), "赛天骄 (Solus Prime) · 5 大透明发光符文预览（512x512 RGBA）", fill=(210, 232, 255, 255), font=font_hdr)

    positions = [
        (220, 95), (640, 95), (1060, 95),
        (430, 425), (850, 425),
    ]
    thumb = 230
    for (cx, top_y), (fn, title, sub, im) in zip(positions, imgs):
        sd.rounded_rectangle([cx - 185, top_y, cx + 185, top_y + 305], radius=14,
                             fill=(14, 21, 36, 220), outline=(45, 72, 110, 180), width=1)
        t_img = im.resize((thumb, thumb), Image.Resampling.LANCZOS)
        sheet.alpha_composite(t_img, (cx - thumb // 2, top_y + 8))
        tw = sd.textlength(title, font=font_title)
        sw = sd.textlength(sub, font=font_sub)
        sd.text((cx - tw / 2, top_y + 240), title, fill=(240, 248, 255, 255), font=font_title)
        sd.text((cx - sw / 2, top_y + 272), sub, fill=(148, 178, 214, 255), font=font_sub)

    preview_path = os.path.join(OUT_DIR, "solus_runes_preview.png")
    sheet.convert("RGB").save(preview_path, "PNG")
    print(f"Saved preview sheet: {preview_path}")


if __name__ == "__main__":
    main()
