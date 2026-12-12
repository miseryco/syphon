"""Prepare website images from the Mac, iPhone and iPad captures."""
import argparse
import io
from pathlib import Path

from PIL import Image, ImageCms

site = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--workspace', type=Path, default=site.parent / 'sample-syphon/build',
                    help='Syphon build directory containing the source captures')
build = parser.parse_args().workspace
output = site / 'public/capture'
output.mkdir(exist_ok=True)

SRGB = ImageCms.createProfile('sRGB')


# Captures too detailed for lossless files, with the WebP quality each one uses.
LOSSY = {'ipad': 90}


def save_capture(image, filename, quality=None):
    # In lossless mode, quality controls compression effort.
    image.save(output / filename, lossless=quality is None, quality=quality or 100, method=6, exact=True)


def to_srgb(image):
    """A Mac window capture carries the display's colour profile, and the WebP files carry
    none, so its colours are converted to sRGB here. The iPhone and iPad captures are sRGB already."""
    profile = image.info.get('icc_profile')
    if not profile:
        return image
    alpha = image.getchannel('A') if 'A' in image.getbands() else None
    converted = ImageCms.profileToProfile(image.convert('RGB'), ImageCms.ImageCmsProfile(io.BytesIO(profile)), SRGB,
                                          renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
    if alpha is not None:
        converted = converted.convert('RGBA')
        converted.putalpha(alpha)
    return converted


mac = build / 'store-screenshots/selected/raw'
screens = [
    ('variations', mac / 'soft-hard.png', (40, 514, 1448, 1079)),
    # 14 px inside the popover on every side, which clears its rounded corners.
    ('patches', mac / 'hardware.png', (920, 686, 1532, 1470)),
    ('loop', mac / 'loop-frame.png', (40, 132, 1448, 862)),
]
for name, path, bounds in screens:
    with Image.open(path) as source:
        image = to_srgb(source)
        save_capture(image, f'{name}-window.webp')
        save_capture(image.crop(bounds), f'{name}.webp')

mobile = [
    ('iphone', mac / 'iphone-notes.png'),
    ('ipad', mac / 'ipad-plugin.png'),
    ('export-formats', mac / 'iphone-format-menu.png'),
]
for name, path in mobile:
    with Image.open(path) as source:
        save_capture(to_srgb(source), f'{name}-window.webp', LOSSY.get(name))

# Transparent Mockuuups Studio exports of the iPhone and iPad captures, at the width each image needs.
framed = [
    ('iphone', mac / 'iphone-notes-framed.png', 485),
    ('ipad', mac / 'ipad-plugin-framed.png', 1084),
    ('export-formats', mac / 'iphone-format-menu-framed.png', 840),
]
for name, path, width in framed:
    with Image.open(path) as source:
        size = (width, round(source.height * width / source.width))
        save_capture(source.resize(size, Image.Resampling.LANCZOS), f'{name}-device.webp', LOSSY.get(name))
