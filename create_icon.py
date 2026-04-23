"""
create_icon.py — Helper script to generate the app icon as .ico file.
Run this once to create assets/icon.ico from a PNG source.
"""

from PIL import Image, ImageDraw, ImageFont
import os


def create_icon():
    """Generate a guitar-pick shaped icon for the app."""
    sizes = [256, 128, 64, 48, 32, 16]

    # Create the main 256x256 image
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Background circle with gradient effect
    bg_color = (13, 17, 23, 255)  # #0D1117

    # Draw guitar pick shape
    pick_color = (0, 230, 118, 255)  # #00E676
    glow_color = (0, 230, 118, 80)

    # Outer glow
    for offset in range(12, 0, -2):
        alpha = int(30 * (1 - offset / 12))
        glow = (0, 230, 118, alpha)
        draw.ellipse(
            [30 - offset, 20 - offset, 226 + offset, 200 + offset],
            fill=glow
        )

    # Main pick body (ellipse + triangle)
    draw.ellipse([30, 20, 226, 200], fill=pick_color)
    draw.polygon([(88, 180), (168, 180), (128, 248)], fill=pick_color)

    # Smoothing triangle transition
    draw.ellipse([80, 160, 176, 210], fill=pick_color)

    # Add "GH" text
    try:
        font = ImageFont.truetype("arialbd.ttf", 72)
    except (OSError, IOError):
        try:
            font = ImageFont.truetype("arial.ttf", 72)
        except (OSError, IOError):
            font = ImageFont.load_default()

    # Center text
    bbox = draw.textbbox((0, 0), "GH", font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (size - tw) // 2
    ty = (200 - th) // 2 + 10

    draw.text((tx, ty), "GH", fill=(255, 255, 255, 255), font=font)

    # Save as .ico with multiple sizes
    output_path = os.path.join(os.path.dirname(__file__), "assets", "icon.ico")

    # Create resized versions
    icon_images = []
    for s in sizes:
        resized = img.resize((s, s), Image.LANCZOS)
        icon_images.append(resized)

    # Save as .ico
    icon_images[0].save(
        output_path,
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=icon_images[1:],
    )

    print(f"Icon saved to {output_path}")
    return output_path


if __name__ == "__main__":
    create_icon()
