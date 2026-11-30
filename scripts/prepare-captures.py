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
    ('variations', mac / 'soft-hard.png', (40, 470, 1448, 1035)),
    ('patches', mac / 'hardware.png', (1022, 380, 1668, 1470)),
    ('loop', mac / 'loop-frame.png', (40, 217, 1448, 865)),
]
for name, path, bounds in screens:
    with Image.open(path) as image:
        image.save(output / f'{name}-window.webp', lossless=True, method=6)
        image.crop(bounds).save(output / f'{name}.webp', lossless=True, method=6)

tours = build / 'light-selections'
mobile = [
    ('iphone', tours / 'iphone-tours/iPhone-light/5E74D760-7C6B-45D8-94B9-0BA7FADDC82B.png'),
    ('ipad', tours / 'ipad-tours/iPad-light/8832EE76-66D9-4AA7-9CE6-998D105BF3B7.png'),
]
for name, path in mobile:
    with Image.open(path) as image:
        image.save(output / f'{name}-window.webp', lossless=True, method=6)
        image.thumbnail((800, 1000), Image.Resampling.LANCZOS)
        image.save(output / f'{name}.webp', quality=90, method=6)
