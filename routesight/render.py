"""Render a map and record the exact visible label bounds."""
from PIL import Image, ImageDraw, ImageFont

COLORS = {"Red": (198, 51, 64), "Blue": (38, 96, 190), "Green": (16, 130, 84),
          "Orange": (223, 119, 21), "Purple": (128, 72, 167)}
GRID = {"easy": 6, "medium": 7, "hard": 8}
SIZE = 900


class LayoutError(ValueError):
    pass


def render(graph, difficulty):
    image = Image.new("RGB", (SIZE, SIZE), "white")
    draw = ImageDraw.Draw(image)
    mask = Image.new("1", image.size)
    occupied = ImageDraw.Draw(mask)
    font = ImageFont.load_default(size={"easy": 24, "medium": 20, "hard": 16}[difficulty])
    def pixel(point):
        return tuple(round(70 + i * 760 / (GRID[difficulty] - 1)) for i in point)
    coords = {name: pixel(p) for name, p in graph["positions"].items()}
    memberships = {name: [] for name in coords}
    for line, names in graph["lines"].items():
        path = [coords[name] for name in names]
        draw.line(path, fill=COLORS[line], width=8)
        occupied.line(path, fill=1, width=12)
        for name in names:
            memberships[name].append(line)
    for name, (x, y) in coords.items():
        lines = memberships[name]
        hub = len(lines) > 1
        r = 10 if hub else 7
        box = (x-r, y-r, x+r, y+r)
        draw.ellipse(box, fill="white" if hub else COLORS[lines[0]],
                     outline="black" if hub else COLORS[lines[0]], width=3)
        occupied.ellipse((x-r-2, y-r-2, x+r+2, y+r+2), fill=1)
    bounds = {}
    for name, (x, y) in sorted(coords.items(), key=lambda item: item[1]):
        l, t, r, b = draw.textbbox((0, 0), name, font=font)
        w, h = r-l, b-t
        candidates = [(x-w//2, y-h-14), (x-w//2, y+14), (x+15, y-h//2),
                      (x-w-15, y-h//2)]
        for gap in (9, 14, 19):
            candidates.extend((xx, yy) for xx in (x+gap, x-w-gap)
                              for yy in (y+gap, y-h-gap))
        for xx, yy in candidates:
            box = (xx, yy, xx+w, yy+h)
            padded = (xx-2, yy-2, xx+w+2, yy+h+2)
            if min(padded) < 0 or max(padded) >= SIZE or mask.crop(padded).getbbox():
                continue
            draw.text((xx-l, yy-t), name, fill=(25, 31, 40), font=font)
            occupied.rectangle(padded, fill=1)
            bounds[name] = list(box)
            break
        else:
            raise LayoutError(name)
    return image, bounds
