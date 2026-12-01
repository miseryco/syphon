"""Prepare website images from the Mac Store captures and iOS simulator tours."""
import argparse
from pathlib import Path

from PIL import Image

site = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--workspace', type=Path, default=site.parent / 'sample-syphon/build',
                    help='Syphon build directory containing the source captures')
build = parser.parse_args().workspace
output = site / 'public/capture'
output.mkdir(exist_ok=True)

mac = build / 'store-screenshots/selected/raw'
screens = [
    ('variations', mac / 'soft-hard.png', (40, 465, 1448, 1030)),
    ('patches', mac / 'hardware.png', (1030, 532, 1654, 1436)),
    ('loop', mac / 'loop-frame.png', (40, 217, 1448, 865)),
]
for name, path, bounds in screens:
    with Image.open(path) as image:
        image.save(output / f'{name}-window.webp', lossless=True, method=6)
        image.crop(bounds).save(output / f'{name}.webp', lossless=True, method=6)

mobile = [
    ('iphone', mac / 'iphone-notes.png'),
    ('ipad', mac / 'ipad-audio.png'),
]
for name, path in mobile:
    with Image.open(path) as image:
        image.save(output / f'{name}-window.webp', lossless=True, method=6)
