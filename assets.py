"""Keep the current panel and one previous version for cached profile HTML."""
from hashlib import sha256
from pathlib import Path
import re


def current(stem, ext):
    name, = re.findall(rf'/({stem}-[0-9a-f]{{16}}\.{ext})\)', Path('README.md').read_text())
    return Path(name)


def publish(stem, ext, data):
    previous = current(stem, ext)
    digest = sha256(data).hexdigest()[:16]
    image = Path(f'{stem}-{digest}.{ext}')
    if image == previous:
        return
    image.write_bytes(data)
    readme = Path('README.md')
    text = readme.read_text().replace('/' + previous.name + ')', '/' + image.name + ')')
    readme.write_text(text)
    for stale in Path('.').glob(f'{stem}-*.{ext}'):
        if stale not in (previous, image) and re.fullmatch(rf'{stem}-[0-9a-f]{{16}}\.{ext}', stale.name):
            stale.unlink()
