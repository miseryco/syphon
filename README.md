# Syphon

The website for Syphon, a sampling app for Mac, iPhone and iPad. [misery.co/syphon](https://misery.co/syphon/)

## Run locally

Use Node.js 24 and npm. A fresh checkout needs the licensed VC Henrietta Regular webfont at `assets/fonts/henrietta.woff2`. To make the website subset from the installed font on a Mac, use FontTools with WOFF2 support.

```sh
pyftsubset "$HOME/Library/Fonts/VCHenrietta-Regular.otf" --flavor=woff2 \
  --unicodes=U+0000-00FF,U+2000-206F,U+2190-21FF,U+2212 \
  '--layout-features=*' --output-file=assets/fonts/henrietta.woff2
npm ci
npm run dev
```

Run `npm run build` and `npm run preview` to serve the production build on localhost. Support and Privacy have their own pages at `/syphon/support/` and `/syphon/privacy/`.

## Publish

A push to `main` in `miseryco/syphon` triggers GitHub Actions. The Pages workflow decrypts `assets/fonts/fonts.tar.gpg` with the repository secret `FONT_ARCHIVE_PASSPHRASE`, builds with Vite, and uploads `dist/`. The archive contains the Henrietta webfont subset. Git ignores the local WOFF2 file. The organization’s Pages domain supplies the project URL.

At release, upload the signed, versioned DMG as a release asset in `miseryco/syphon`, then copy the matching signed `appcast.xml` from the app’s release staging directory to `public/appcast.xml`. Preserve the feed bytes. The build uses Python 3 to read its highest stable Mac build and renders the same DMG URL in the existing-customer link on the home page. Sparkle reads the published feed at `https://misery.co/syphon/appcast.xml`. Future releases use the same sequence.

The old download page redirects existing links to the installer on the home page. An existing `VITE_DOWNLOAD_URL` can supply a fallback link until the first feed ships. The default mount point is `/syphon/`. Use `VITE_BASE_PATH` for a different mount point. Local builds read both settings from `.env.local`.

## Refresh the artwork

The site builds from the checked-in WebP images, PNG favicons and silent MP4s. Run `uv run --with pillow python scripts/prepare-art.py --brand-only` to refresh just the app icons and favicons. This uses Icon Composer from Xcode 27 or later to export the macOS Default and Dark renditions of `../sample-syphon/App/AppIcon.icon`. Set `DEVELOPER_DIR` for an alternate Xcode installation, or pass `--icon-document` to use the same document from another checkout.

To refresh the animated source icons, put Blender and FFmpeg with libx264 on your path. The script renders the light-edition scenes from the sibling `sample-syphon/` app checkout with the same Blender recipe as the native app. Each glass vessel holds its own amber current. The MIDI cable’s current follows its curved bore. Each WebP poster supplies the silhouette for its video. To reuse native light frames, pass `--frames /path/to/light/Frames`. To refresh individual sources, pass `--icon Plugin`, `--icon MIDI-Device` or `--icon Audio-File`. The option is repeatable.

The current Mac, iPhone and iPad captures are in the app checkout’s `build/store-screenshots/selected/raw/`. The mobile lightbox sources are `iphone-notes.png` and `ipad-audio.png`. The capture script generates the inline Mac images and the full-size lightbox views for all three platforms. Mac window captures carry the display’s colour profile, so the script converts them to sRGB. The MIDI patches image is cut 14 px inside the popover, clear of its rounded corners. The inline iPhone and iPad images come from transparent Mockuuups Studio exports saved as `public/capture/iphone-device.webp` and `public/capture/ipad-device.webp`. Pass `--workspace /path/to/build` to use another copy of the app’s build directory.

The iPad Pro frame takes a 1668 × 2388 image. For this 1668 × 2420 capture, remove 32 blank rows starting at y=1920 before importing it into Mockuuups Studio. This preserves the status bar and the space below Generate.

```sh
uv run --with pillow python scripts/prepare-art.py
uv run --with pillow python scripts/prepare-captures.py
```
