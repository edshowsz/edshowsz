"""Update only the static fields using GitHub's anonymous profile calendar."""
import io
import re
from datetime import datetime, timedelta, timezone
from assets import current, publish
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw, ImageFont, GifImagePlugin


def calendar(html, today):
    pairs = re.findall(r'data-date="([\d-]+)"[^>]*></td>\s*<tool-tip[^>]*>\s*(No|[\d,]+) contributions? on', html)
    counts = {datetime.fromisoformat(d).date(): 0 if n == 'No' else int(n.replace(',', ''))
              for d, n in pairs}
    summary = re.search(r'id="js-contribution-activity-description"[^>]*>\s*([\d,]+)\s+contributions?', html)
    if (not summary or len(counts) != len(pairs) or len(counts) < 365
            or max(counts) != today or (today - min(counts)).days + 1 != len(counts)
            or sum(counts.values()) != int(summary[1].replace(',', '')) or not any(counts.values())):
        raise ValueError("Incomplete or inconsistent public calendar")
    total = sum(n for d, n in counts.items() if d.year == today.year)
    values = [counts[today - timedelta(days=i)] for i in reversed(range(30))]
    streak = 0
    while counts.get(today - timedelta(days=streak)):
        streak += 1
    return total, values, streak


def render(path, today, total, values, streak):
    en = path.stem.endswith('en')
    raw = path.read_bytes()
    frame = Image.open(io.BytesIO(raw))
    if frame.size != (1280, 492) or frame.tile[0].offset != 800 or frame.disposal_method != 1:
        raise ValueError('Unexpected GIF layout')
    frame.load()
    mono = ImageFont.truetype('DejaVuSansMono.ttf', 16)
    bold = 'LiberationSans-Bold.ttf'
    white, green = '#f4f2ff', '#58f5bd'

    def field(box, text='', font=mono, color=white, anchor='ls', baseline=370):
        x, y, right, bottom = box
        patch = Image.new('RGB', (right-x, bottom-y), '#0b0d1b' if y > 320 else '#101028')
        draw = ImageDraw.Draw(patch)
        draw.text((patch.width-2 if anchor == 'rs' else 2, baseline-y), text,
                  font=font, fill=color, anchor=anchor)
        paste(patch, box)

    def paste(patch, box):
        frame.paste(patch.quantize(palette=frame, dither=Image.Dither.NONE), box)

    months = ('JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC' if en else
              'JAN FEV MAR ABR MAI JUN JUL AGO SET OUT NOV DEZ').split()
    field((1081, 287, 1198, 309), f'{today.day:02} {months[today.month-1]} {today.year}', baseline=306)
    field((212, 354, 264, 375), str(today.year))
    for x, right, number in [(56, 288, total), (318, 500, sum(map(bool, values))), (533, 716, streak)]:
        size = min(72, int((right-x-5) / (.57 * len(str(number)))))
        font = ImageFont.truetype(bold, size)
        field((x, 382, right, 452), str(number), font, green if x == 56 else white, baseline=444)
        if x == 533:
            unit = ('day' if en else 'dia') + ('' if number == 1 else 's')
            field((x+int(font.getlength(str(number)))+9, 411, right, 450),
                  unit, ImageFont.truetype('LiberationSans-Regular.ttf', 23), baseline=443)
    label = 'CONTRIBUTION' if en else 'CONTRIBUIÇÃO'
    if sum(values) != 1:
        label = 'CONTRIBUTIONS' if en else 'CONTRIBUIÇÕES'
    field((990, 350, 1222, 377), f'{sum(values)} {label}', color=green, anchor='rs')
    bars = Image.new('RGB', (474, 72), '#0b0d1b')
    draw = ImageDraw.Draw(bars)
    for i, n in enumerate(values):
        x = 3 + round(i * 15.65)
        height = max(4, round(60*n/max(1, max(values))))
        draw.rounded_rectangle((x, 65-height, x+10, 65), 1,
                               fill=green if n > 10 else '#69c998' if n else '#505a86')
    paste(bars, (752, 379, 1226, 451))

    # Keep the global palette, timing and every subsequent compressed frame intact.
    end = 800
    while raw[end]:
        end += raw[end] + 1
    data = b''.join(GifImagePlugin.getdata(frame))
    if data[:11] != raw[789:800]:
        raise ValueError('Unexpected image descriptor')
    return raw[:789] + data + raw[end+1:]


if __name__ == '__main__':
    today = datetime.now(timezone.utc).date()
    request = Request('https://github.com/users/edshowsz/contributions',
                      headers={'Accept-Language': 'en-US', 'User-Agent': 'edshowsz-profile'})
    with urlopen(request, timeout=30) as response:
        stats = calendar(response.read().decode(), today)
    print(today, stats[0], sum(map(bool, stats[1])), stats[2], sum(stats[1]))
    for lang in ('pt', 'en'):
        stem = f'serpente-espectro-{lang}'
        publish(stem, 'gif', render(current(stem, 'gif'), today, *stats))
