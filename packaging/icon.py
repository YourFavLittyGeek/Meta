"""Draws the app icon: a small forest plot."""

import sys

from PIL import Image, ImageDraw

S = 1024
image = Image.new("RGBA", (S, S), (0, 0, 0, 0))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((60, 60, S - 60, S - 60), 210, fill="#000000", outline="#3a3a3a", width=8)
draw.line((512, 220, 512, 804), fill="#6b6b6b", width=14)
for y, left, right, size in ((300, 300, 600, 34), (430, 390, 760, 26), (560, 330, 560, 42)):
    middle = (left + right) // 2
    draw.line((left, y, right, y), fill="#ffffff", width=20)
    draw.rectangle((middle - size, y - size, middle + size, y + size), fill="#ffffff")
draw.polygon(((360, 715), (460, 660), (560, 715), (460, 770)), fill="#ffffff")
image.save(sys.argv[1])
