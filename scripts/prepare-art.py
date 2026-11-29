"""Prepare the website stills and loops from Syphon’s approved renders."""
import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops, ImageOps

site = Path(__file__).resolve().parents[1]
loops = {'Plugin': ('plugin-swirl', 415), 'MIDI-Device': ('midi-swirl', 332),
         'Audio-File': ('audio-swirl', 382)}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--artwork', type=Path, default=site.parent / 'sample-syphon/artwork')
parser.add_argument('--icon-document', type=Path, default=site.parent / 'sample-syphon/App/AppIcon.icon',
                    help='Icon Composer document for the website app icons and favicons')
selection = parser.add_mutually_exclusive_group()
selection.add_argument('--brand-only', action='store_true', help='refresh the app icons and favicons only')
selection.add_argument('--icon', choices=loops, action='append', help='refresh just this source (repeatable)')
parser.add_argument('--frames', type=Path, help='reuse a light Frames directory rendered for the native app')
parser.add_argument('--audio-frames', type=Path, help='reuse the light Audio File frames rendered for the app')
args = parser.parse_args()
artwork = args.artwork
art = site / 'public' / 'art'
art.mkdir(parents=True, exist_ok=True)


def export_brand(document):
    developer = Path(os.environ.get('DEVELOPER_DIR', '/Applications/Xcode.app/Contents/Developer'))
    if developer.suffix == '.app':
        developer /= 'Contents/Developer'
    ictool = developer.parent / 'Applications/Icon Composer.app/Contents/Executables/ictool'
    if not ictool.is_file():
        parser.error('Icon Composer is required. Set DEVELOPER_DIR to an Xcode installation with Icon Composer.')
    if not (document / 'icon.json').is_file():
        parser.error(f'Icon Composer document not found: {document}')

    with TemporaryDirectory(prefix='.syphon-app-icons-', dir=art) as work:
        staging = Path(work)
        exports = []
        for appearance, rendition in [('light', 'Default'), ('dark', 'Dark')]:
            render = staging / f'{appearance}.png'
            subprocess.run([
                str(ictool), str(document.resolve()), '--export-image', '--output-file', str(render),
                '--platform', 'macOS', '--rendition', rendition, '--width', '1024', '--height', '1024',
                '--scale', '1', '--design-generation', '27',
            ], check=True)
            with Image.open(render) as source:
                image = source.convert('RGBA')
                profile = source.info.get('icc_profile')
            # Keep the full square so each appearance retains its system mask and artwork spacing.
            display = staging / f'syphon-app-{appearance}.webp'
            favicon = staging / f'favicon-{appearance}.png'
            image.resize((640, 640), Image.Resampling.LANCZOS).save(
                display, quality=94, method=6, icc_profile=profile)
            image.resize((64, 64), Image.Resampling.LANCZOS).save(
                favicon, icc_profile=profile)
            exports.extend((display, favicon))
        for export in exports:
            export.replace(art / export.name)


def export_loop(folder, stem, max_width):
    paths = sorted(folder.glob('frame-*.png'))
    if len(paths) != 48:
        raise ValueError(f'Expected all 48 frames in {folder}, found {len(paths)}')
    frames = [Image.open(p).convert('RGBA') for p in paths]
    # Use the same canvas for the poster and every animation frame.
    boxes = [im.getchannel('A').getbbox() for im in frames]
    bounds = (min(b[0] for b in boxes)-2, min(b[1] for b in boxes)-2,
              max(b[2] for b in boxes)+2, max(b[3] for b in boxes)+2)
    frames = [im.crop(bounds) for im in frames]
    for frame in frames:
        frame.thumbnail((max_width, frame.height), Image.Resampling.LANCZOS)
    width, height = frames[0].size
    frames = [ImageOps.expand(frame, (0, 0, width % 2, height % 2)) for frame in frames]
    width, height = frames[0].size
    # The glass and cabling keep the same outline. The poster supplies the alpha
    # mask for every video frame, so a standard H.264 file can carry the moving colour.
    alpha = frames[0].getchannel('A')
    if any(ImageChops.difference(alpha, frame.getchannel('A')).getbbox() for frame in frames[1:]):
        raise ValueError(f'{stem} needs a changing alpha mask')
    target = art / stem
    frames[0].save(target.with_suffix('.webp'), quality=94, method=6)
    inside = alpha.point(lambda value: 255 if value else 0)
    video = bytearray()
    for frame in frames:
        colour = Image.new('RGB', frame.size, '#f6f1e6')
        colour.paste(frame.convert('RGB'), mask=inside)
        video.extend(colour.tobytes())
    subprocess.run([
        'ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pixel_format', 'rgb24',
        '-video_size', f'{width}x{height}', '-framerate', '24', '-i', 'pipe:0',
        '-an', '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-threads', '2',
        '-vf', 'scale=out_color_matrix=bt709', '-pix_fmt', 'yuv420p',
        '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'iec61966-2-1',
        '-movflags', '+faststart', str(target.with_suffix('.mp4')),
    ], input=video, check=True)


if not args.icon:
    export_brand(args.icon_document)
if args.brand_only:
    raise SystemExit(0)

light_edition = artwork / 'workflow-light-concepts-2026-11-18'
sources = args.icon or list(loops)
folders = {name: args.frames / name for name in sources} if args.frames else {}
if args.audio_frames:
    folders['Audio-File'] = args.audio_frames
with TemporaryDirectory(prefix='syphon-source-frames-') as work:
    missing = [name for name in sources if name not in folders]
    if missing:
        subprocess.run([
            'blender', '--background', '--factory-startup', '--python-exit-code', '1',
            '--python', str(site / 'scripts/source_motion.py'),
            '--python', str(light_edition / 'light_variants.py'),
        ], env={**os.environ, 'ICONS': ','.join(missing), 'ANIM': '1', 'OUT': work,
                'SIZE': '512', 'SAMPLES': '64'}, check=True)
        folders.update({name: Path(work) / 'Frames' / name for name in missing})
    for name in sources:
        export_loop(folders[name], *loops[name])
