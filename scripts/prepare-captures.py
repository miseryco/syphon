"""Prepare website images from the Mac Store captures and iOS simulator tours."""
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


def to_srgb(image):
    """A Mac window capture carries the display's colour profile, and the WebP files carry
    none, so its colours are converted to sRGB here. Simulator captures are sRGB already."""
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
    ('variations', mac / 'soft-hard.png', (40, 465, 1448, 1030)),
    # 14 px inside the popover on every side, which clears its rounded corners.
    ('patches', mac / 'hardware.png', (1032, 530, 1644, 1434)),
    ('loop', mac / 'loop-frame.png', (40, 217, 1448, 865)),
]
for name, path, bounds in screens:
    with Image.open(path) as source:
        image = to_srgb(source)
        image.save(output / f'{name}-window.webp', lossless=True, method=6)
        image.crop(bounds).save(output / f'{name}.webp', lossless=True, method=6)

mobile = [
    ('iphone', mac / 'iphone-notes.png'),
    ('ipad', mac / 'ipad-audio.png'),
]
for name, path in mobile:
    with Image.open(path) as source:
        to_srgb(source).save(output / f'{name}-window.webp', lossless=True, method=6)
