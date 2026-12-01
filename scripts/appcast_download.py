"""Print the latest stable Mac installer in Syphon's Sparkle feed for the download page."""
import sys
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from xml.etree import ElementTree

sparkle = '{http://www.andymatuschak.org/xml-namespaces/sparkle}'
builds = {}
for item in ElementTree.parse(sys.argv[1]).findall('./channel/item'):
    if item.findtext(sparkle + 'channel'):
        continue
    enclosure = item.find('enclosure')
    if enclosure is None or enclosure.get(sparkle + 'os', 'macos') != 'macos':
        continue
    build = item.findtext(sparkle + 'version') or enclosure.get(sparkle + 'version', '')
    url = enclosure.get('url', '')
    dest = urlsplit(url)
    if not build.isascii() or not build.isdigit():
        sys.exit('Expected a numeric Syphon build number in the appcast')
    if dest.scheme != 'https' or not dest.hostname or PurePosixPath(dest.path).suffix != '.dmg':
        sys.exit('Expected an HTTPS disk image URL in the appcast')
    if int(build) in builds and builds[int(build)] != url:
        sys.exit(f'Conflicting installers for Syphon build {build}')
    builds[int(build)] = url
if not builds:
    sys.exit('The appcast contains no stable Mac installer')
print(builds[max(builds)])
