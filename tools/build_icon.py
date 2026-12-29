"""Создаёт минималистичную иконку приложения assets/app.ico."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ICON_PATH = ROOT / "assets" / "app.ico"


def build_icon() -> None:
    """Рисует иконку и сохраняет многоразмерный ICO-файл.

    Returns:
        None.
    """
    size = 256
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((16, 16, 240, 240), radius=60, fill="#F59E0B")
    draw.rounded_rectangle((78, 48, 178, 208), radius=16, fill="#FFFFFF")
    for y, right in ((98, 158), (130, 158), (162, 142)):
        draw.line((100, y, right, y), fill="#F59E0B", width=14)
    ICON_PATH.parent.mkdir(parents=True, exist_ok=True)
    image.save(
        ICON_PATH,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Создано: {ICON_PATH}")


if __name__ == "__main__":
    build_icon()
