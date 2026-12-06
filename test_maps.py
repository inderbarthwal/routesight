"""Render five example maps into preview_maps/ using a fixed seed."""
import random
from pathlib import Path

from routesight.generate import LEVELS, make_map
from routesight.render import LayoutError, render


def main():
    out = Path("preview_maps")
    out.mkdir(exist_ok=True)
    rng = random.Random(42)
    for i in range(5):
        level = tuple(LEVELS)[i%3]
        for _ in range(1000):
            try:
                image,_ = render(make_map(rng,level),level)
            except LayoutError:
                continue
            image.save(out/f"{i+1}-{level}.png")
            break
        else:
            raise RuntimeError("Could not place labels")
    print(out.resolve())


if __name__=="__main__":
    main()
