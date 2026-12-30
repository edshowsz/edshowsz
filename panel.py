"""Public GitHub calendar and VibeRank usage. Each source has its own fallback."""
import json
import math
from collections import Counter
import re
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.request import Request, urlopen
from pathlib import Path
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont, GifImagePlugin

from assets import current, publish

URL = 'https://www.viberank.app/profile/edshowsz'


def metrics(page):
    visible = re.sub(r'<script\b.*?</script>', '', page, flags=re.S | re.I)
    text = ' '.join(unescape(re.sub('<[^>]+>', ' ', visible)).split())

    def number(pattern):
        match = re.search(pattern, text)
        if not match or not 0 < (n := int(match[1].replace(',', ''))) < 10000000:
            raise ValueError('Missing or invalid public metric')
        return n

    rank = number(r'@\s*edshowsz .{0,80}?#\s*([\d,]+) all-time')
    days = number(r'days active ([\d,]+) [\d,]+ submissions?\b')
    record = number(r'longest streak ([\d,]+)d consecutive days')
    totals = set(re.findall(r'"totalTokens":(\d{1,18})\b', page.replace(r'\"', '"')))
    if len(totals) != 1 or record > days or rank != number(r'all-time rank #\s*([\d,]+) by best submission'):
        raise ValueError('Inconsistent public profile')
    tokens = int(totals.pop())
    rounded = re.search(r' tokens ([\d.]+)([BMKT]) ', text)
    if not rounded or tokens <= 0:
        raise ValueError('Missing token count')
    scale = 1000 ** ('KMBT'.index(rounded[2])+1)
    if abs(tokens / scale - float(rounded[1])) > 0.051:
        raise ValueError('Token totals disagree')
    return tokens, days, record, rank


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


def fetch(url):
    req = Request(url, headers={'Accept-Language': 'en-US', 'User-Agent': 'edshowsz-profile'})
    with urlopen(req, timeout=25) as response:
        return response.read(4000000).decode()


def lifetime(page, expected_days):
    """VibeRank 'Usage over time' / All, normalized by the entire period."""
    source = page.replace(r'\"', '"')
    marker = '"daily":['
    if source.count(marker) != 1 or 'by cost' not in source or 'API-equivalent' not in source:
        raise ValueError('Unrecognized chart')
    rows, _ = json.JSONDecoder().raw_decode(source[source.index(marker)+len(marker)-1:])
    rows.sort(key=lambda r: r['date'])
    dates = [datetime.fromisoformat(r['date']).date() for r in rows]
    if len(set(dates)) != len(rows) or len(rows) != expected_days:
        raise ValueError('Incomplete history')
    totals = Counter()
    for row in rows:
        amounts = row['byModel']
        if not all(type(n) in (int, float) and math.isfinite(n) and n >= 0
                   for n in [row['total'], *amounts.values()]):
            raise ValueError('Invalid model breakdown')
        if not math.isclose(row['total'], sum(amounts.values()), rel_tol=.001, abs_tol=.01):
            raise ValueError('Inconsistent chart')
        totals.update(amounts)
    names = sorted((k for k in totals if totals[k] > 0), key=lambda k: (-totals[k], k))[:5]
    if not names or not all(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:/ -]{0,39}', k) for k in names):
        raise ValueError('Unexpected model name')
    total = sum(r['total'] for r in rows)
    # Store only normalized percentages. No absolute financial amounts.
    shares = [100*totals[k]/total for k in names]
    shares.append(max(0, 100-sum(shares)))
    bars = []
    for row in rows:
        amounts = [row['byModel'].get(k, 0) for k in names]
        amounts.append(max(0, row['total']-sum(amounts)))
        bars.append([round(100*n/total, 6) for n in amounts])
    if abs(sum(map(sum, bars))-100) > .02:
        raise ValueError('Inconsistent shares')
    return dict(names=names, shares=[round(n, 2) for n in shares], bars=bars,
                first=dates[0].isoformat(), last=dates[-1].isoformat())


def refresh(previous, today, get=fetch):
    data = previous.copy()
    failed = []
    try:
        html = get('https://github.com/users/edshowsz/contributions')
        data['github'] = [today.isoformat(), *calendar(html, today)]
    except Exception:
        failed.append('github')
        print('::warning::Keeping last valid GitHub data')
    try:
        page = get(URL)
        stats = list(metrics(page))
        models = lifetime(page, stats[1])
        data.update(viberank=stats, models=models)
    except Exception:
        failed.append('viberank')
        print('::warning::Keeping last valid VibeRank data')
    return data, failed


WIDTH, HEIGHT = 1280, 1096
SNAKE = (0, 104, WIDTH, 270)
BG, FG, MUTED = '#0b0d1b', '#f4f2ff', '#c2c7da'
GREEN, LILAC, LINE = '#58f5bd', '#baabff', '#383e5a'


def artwork(data, en):
    date, total, values, streak = data['github']
    tokens, days, record, rank = data['viberank']
    end = datetime.fromisoformat(date).date()
    months = ('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec' if en else
              'jan fev mar abr mai jun jul ago set out nov dez').split()

    def stamp(d):
        month = months[d.month-1]
        return f'{month} {d.day}' if en else f'{d.day} {month}'

    def duration(n):
        return f'{n} ' + ('day' if en else 'dia') + ('' if n == 1 else 's')

    scale = 2
    canvas = Image.new('RGB', (WIDTH*scale, HEIGHT*scale), BG)
    draw = ImageDraw.Draw(canvas)

    def text(x, y, value, size=25, color=MUTED, bold=False, align='l', limit=1200):
        name = 'LiberationSans-Bold.ttf' if bold else 'LiberationSans-Regular.ttf'
        while True:
            font = ImageFont.truetype(name, size*scale)
            if font.getlength(str(value)) <= limit*scale:
                break
            size -= 1
        draw.text((x*scale, y*scale), str(value), font=font, fill=color, anchor=align+'s')

    def line(x, y, right, bottom, color=LINE):
        draw.line((x*scale, y*scale, right*scale, bottom*scale), fill=color, width=3)

    for x in (52, 69, 86):
        draw.polygon([(2*(x+a), 2*b) for a, b in [(0,72),(14,43),(25,43),(11,72)]], GREEN)
    text(130, 76, 'edshow', 58, FG, True)
    text(363, 73, '@edshowsz', 30)
    text(1228, 58, 'GitHub', 34, GREEN, True, 'r')
    text(1228, 90, 'Public + anonymized private contributions' if en else
         'Contribuições públicas e privadas anonimizadas', 22, MUTED, False, 'r')

    def row(y, labels, numbers, accent):
        for x in (341, 643, 945):
            line(x, y-19, x, y+76)
        for i, (label, value) in enumerate(zip(labels, numbers)):
            x = [52, 376, 678, 980][i]
            text(x, y, label, 25, limit=250)
            text(x-2, y+72, value, 64, FG if i else accent, True, limit=250)

    labels = ([f'Contributions · {end.year}', 'Contributions · 30d', 'Days with contributions', 'Current streak'] if en else
              [f'Contribuições · {end.year}', 'Contribuições · 30d', 'Dias com contribuições', 'Sequência atual'])
    active = sum(map(bool, values))
    row(318, labels, [total, sum(values), f'{active} / 30', duration(streak)], GREEN)
    line(52, 422, 1228, 422)
    text(52, 469, 'VibeRank', 31, LILAC, True)
    text(215, 469, 'AI usage' if en else 'Uso de IA', 26, FG)
    text(1228, 469, 'All time' if en else 'Todo o período', 24, MUTED, False, 'r')
    labels = (['Tokens', 'Days using AI', 'Longest streak', 'Global rank'] if en else
              ['Tokens', 'Dias com IA', 'Maior sequência', 'Ranking geral'])
    count = f'{tokens / 1e9:.2f}'
    count = count + 'B' if en else count.replace('.', ',') + ' bi'
    row(524, labels, [count, days, duration(record), f'#{rank}'], LILAC)
    line(52, 618, 1228, 618)
    text(52, 665, 'Models · Lifetime' if en else 'Modelos · Todo o período', 31, FG, True)
    text(1228, 664, 'Source · VibeRank' if en else 'Fonte · VibeRank', 25, LILAC, True, 'r')
    text(52, 706, 'Share of total API-equivalent cost' if en else
         'Participação no custo total equivalente de API', 25)
    models = data['models']
    bars = models['bars']
    text(1228, 706, str(len(bars)) + (' recorded days' if en else ' dias registrados'), 23, MUTED, False, 'r')
    colors = [GREEN, '#47a6ff', '#c078ff', '#ff6879', '#ffca53', '#9299b6']
    ceiling = max(1, math.ceil(max(map(sum, bars))))
    left, right, base = 121, 1228, 914
    for level in [0, ceiling/2, ceiling]:
        y = base - round(174*level/ceiling)
        line(left, y, right, y)
        label = f'{level:g}%' if en else f'{level:g}%'.replace('.', ',')
        text(103, y+7, label, 21, MUTED, False, 'r')
    step = (right-left)/len(bars)
    for index, parts in enumerate(bars):
        x = left + index*step
        cumulative = 0
        for i, value in enumerate(parts):
            bottom = round(scale*(base-174*cumulative/ceiling))
            cumulative += value
            top = round(scale*(base-174*cumulative/ceiling))
            if top < bottom:
                draw.rectangle((round(scale*x), top, round(scale*(x+step*.86))-1, bottom-1),
                               fill=colors[i] if i < len(parts)-1 else colors[-1])
    for key, pos, align in [('first', left, 'l'), ('last', right, 'r')]:
        d = datetime.fromisoformat(models[key])
        text(pos, 948, f'{stamp(d)} {d.year}', 22, MUTED, False, align)
    names = models['names'] + ['Other' if en else 'Outros']
    for i, (name, share) in enumerate(zip(names, models['shares'])):
        x, y = 52 + (i % 3)*403, 1003 + (i//3)*53
        color = colors[i] if i < len(names)-1 else colors[-1]
        draw.rounded_rectangle((x*scale, (y-19)*scale, (x+19)*scale, y*scale), 5, fill=color)
        text(x+32, y, name, 25, FG, limit=218)
        pct = f'{share:.2f}%' if share else '<0.01%'
        text(x+366, y, pct if en else pct.replace('.', ','), 25, color, True, 'r')
    return canvas.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def render(raw, data, en):
    # Only the first frame contains statistics. The remaining frames are
    # transparent deltas confined to the snake, with their own color tables.
    frame = Image.open(BytesIO(raw))
    if frame.size != (WIDTH, HEIGHT) or frame.tile[0].offset != 800 or frame.disposal_method != 1:
        raise ValueError('Unexpected GIF layout')
    frame.load()
    still = artwork(data, en).quantize(palette=frame, dither=Image.Dither.NONE)
    still.paste(frame.crop(SNAKE), SNAKE)
    end = 800
    while raw[end]:
        end += raw[end] + 1
    encoded = b''.join(GifImagePlugin.getdata(still))
    if encoded[:11] != raw[789:800]:
        raise ValueError('Unexpected image descriptor')
    return raw[:789] + encoded + raw[end+1:]


if __name__ == '__main__':
    state = Path('stats.json')
    previous = json.loads(state.read_text())
    data, failed = refresh(previous, datetime.now(timezone.utc).date())
    if len(failed) == 2:
        raise SystemExit('Neither source was available')
    for lang in ('en', 'pt'):
        stem = 'profile-' + lang
        publish(stem, 'gif', render(current(stem, 'gif').read_bytes(), data, lang == 'en'))
    state.write_text(json.dumps(data, separators=(',', ':')) + '\n')
