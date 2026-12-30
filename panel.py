"""Public GitHub calendar and VibeRank usage. Each source has its own fallback."""
import json
import re
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.request import Request, urlopen
from xml.etree import ElementTree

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


def render(data, en):
    date, total, values, streak = data['github']
    tokens, days, record, rank = data['viberank']
    year, month, day = date.split('-')
    months = ('JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC' if en else
              'JAN FEV MAR ABR MAI JUN JUL AGO SET OUT NOV DEZ').split()
    stamp = f'{day} {months[int(month)-1]} {year}'
    parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="570" viewBox="0 0 1280 570" role="img">
<title>@edshowsz · GitHub + VibeRank · {stamp}</title>
<metadata>{json.dumps(data, separators=(',', ':'))}</metadata>
<rect width="1280" height="570" fill="#0b0d1b"/>
<g font-family="Arial, sans-serif">
<path stroke="#343951" d="M52 89H1228 M52 344H1228 M341 117V212 M643 117V212 M945 117V212 M341 430V530 M643 430V530 M945 430V530"/>
<path fill="#58f5bd" d="M52 59l13-25h10L62 59zm17 0 13-25h10L79 59zm17 0 13-25h10L96 59z"/>''']
    mint, lavender, white, muted = '#58f5bd', '#baabff', '#f4f2ff', '#c2c7da'

    def text(x, y, value, size=23, color=muted, bold=False, end=False):
        anchor = 'end' if end else 'start'
        weight = 700 if bold else 400
        parts.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{value}</text>')

    def row(y, labels, numbers, accent):
        for i, (label, value) in enumerate(zip(labels, numbers)):
            x = [52, 376, 678, 980][i]
            text(x, y, label)
            text(x-2, y+72, value, min(62, 424//len(str(value))), white if i else accent, True)

    text(128, 58, '@edshowsz', 33, white, True)
    text(1228, 55, stamp, 22, muted, end=True)
    labels = ([f'Contributions · {year}', 'Active days · 30d', 'Current streak', 'Contributions · 30d'] if en else
              [f'Contribuições · {year}', 'Dias ativos · 30d', 'Sequência atual', 'Contribuições · 30d'])
    unit = ('day' if en else 'dia') + ('' if streak == 1 else 's')
    row(137, labels, [total, sum(map(bool, values)), f'{streak} {unit}', sum(values)], mint)
    for i, n in enumerate(values):
        height = max(6, round(55*n/max(1, max(values))))
        color = '#383e5a' if not n else mint if n == max(values) else '#30b8ac'
        parts.append(f'<rect x="{52+i*39.5:g}" y="{282-height}" width="30" height="{height}" rx="3" fill="{color}"/>')
    text(375, 55, 'GitHub', 24, mint, True)
    text(470, 55, 'Public and anonymized private contributions' if en else 'Contribuições públicas e privadas anonimizadas', 22)
    text(52, 318, 'Daily contributions · last 30 days' if en else 'Contribuições diárias · últimos 30 dias', 21)
    text(1228, 318, 'Today' if en else 'Hoje', 21, end=True)
    text(52, 395, 'VibeRank', 26, lavender, True)
    text(185, 395, 'AI usage' if en else 'Uso de IA', 24)
    text(1228, 395, 'All time' if en else 'Todo o período', 22, end=True)
    count = f'{tokens / 1e9:.2f}'
    count = count + 'B' if en else count.replace('.', ',') + ' bi'
    labels = (['Tokens', 'Days using AI', 'Longest streak', 'Global rank'] if en else
              ['Tokens', 'Dias com IA', 'Maior sequência', 'Ranking geral'])
    row(453, labels, [count, days, f'{record} ' + ('days' if en else 'dias'), f'#{rank}'], lavender)
    return '\n'.join(parts + ['</g></svg>', '']).encode()


def fetch(url):
    req = Request(url, headers={'Accept-Language': 'en-US', 'User-Agent': 'edshowsz-profile'})
    with urlopen(req, timeout=25) as response:
        return response.read(4000000).decode()


def refresh(previous, today, get=fetch):
    data = previous.copy()
    failed = []
    for source, read in [
        ('github', lambda: [today.isoformat(), *calendar(get('https://github.com/users/edshowsz/contributions'), today)]),
        ('viberank', lambda: list(metrics(get(URL)))),
    ]:
        try:
            data[source] = read()
        except Exception:
            failed.append(source)
            print(f'::warning::Keeping last valid {source} data')
    return data, failed


if __name__ == '__main__':
    root = ElementTree.parse(current('stats-en', 'svg'))
    previous = json.loads(root.findtext('{http://www.w3.org/2000/svg}metadata'))
    data, failed = refresh(previous, datetime.now(timezone.utc).date())
    if len(failed) == 2:
        raise SystemExit('Neither source was available')
    for lang in ('en', 'pt'):
        publish('stats-' + lang, 'svg', render(data, lang == 'en'))
