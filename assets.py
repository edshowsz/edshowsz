"""Keep a single content-addressed file for each profile image."""
from hashlib import sha256
from pathlib import Path
import re


def current(stem, ext):
    image, = [p for p in Path('.').glob(f'{stem}*.{ext}')
              if re.fullmatch(rf'{stem}(?:-[0-9a-f]{{16}})?\.{ext}', p.name)]
    return image


def publish(stem, ext, data):
    previous = current(stem, ext)
    digest = sha256(data).hexdigest()[:16]
    image = Path(f'{stem}-{digest}.{ext}')
    readme = Path('README.md')
    text = readme.read_text()
    if text.count('/' + previous.name + ')') != 1:
        raise ValueError('Missing or duplicate README image')
    if image == previous:
        return
    image.write_bytes(data)
    readme.write_text(text.replace('/' + previous.name + ')', '/' + image.name + ')'))
    previous.unlink()
