"""Render only allowlisted public profile metrics, without credentials."""
import re
from html import unescape
from pathlib import Path
from urllib.request import Request, urlopen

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


def card(en, tokens, days, record, rank):
    unit = 'B' if en else ' bi'
    count = f'{tokens / 1e9:.2f}'.rstrip('0').rstrip('.')
    if not en:
        count = count.replace('.', ',')
    heading = 'AI usage' if en else 'Uso de IA'
    period = 'ALL TIME' if en else 'TODO O PERÍODO'
    labels = (['TOKENS', 'DAYS USING AI', 'LONGEST STREAK', 'GLOBAL RANK'] if en else
              ['TOKENS', 'DIAS COM IA', 'MAIOR SEQUÊNCIA', 'RANKING GERAL'])
    values = [count + unit, days, str(record) + (' days' if en else ' dias'), f'#{rank}']
    parts = [f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="230" viewBox="0 0 1280 230" role="img">
<title>{heading} · VibeRank · {period}</title>
<rect width="1280" height="230" fill="#0b0d1b"/>
<g font-family="Arial, sans-serif" fill="#f4f2ff">
<path d="M60 44h9l7-17 10 31 9-23 5 9h12" fill="none" stroke="#58f5bd" stroke-width="4" stroke-linejoin="round"/>
<text x="132" y="52" font-size="30" font-weight="bold">{heading}</text>
<text x="1220" y="50" text-anchor="end" font-family="monospace" font-size="21" fill="#58f5bd">VIBERANK · {period}</text>
<path d="M60 77H1220 M350 106V195 M628 106V195 M962 106V195" stroke="#343b50"/>''']
    for x, label, value in zip([60, 395, 672, 1006], labels, values):
        color = '#58f5bd' if x == 60 else '#f4f2ff'
        parts.append(f'<text x="{x}" y="124" font-size="21" font-family="monospace" fill="#c2c7da">{label}</text>')
        parts.append(f'<text x="{x}" y="190" font-size="54" font-weight="bold" fill="{color}">{value}</text>')
    return '\n'.join(parts + ['</g></svg>', ''])


def update(page):
    data = metrics(page)
    for lang in ('pt', 'en'):
        Path(f'viberank-{lang}.svg').write_text(card(lang == 'en', *data), encoding='utf-8')


if __name__ == '__main__':
    req = Request(URL, headers={'Accept-Language': 'en-US', 'User-Agent': 'edshowsz-profile'})
    with urlopen(req, timeout=25) as response:
        update(response.read(4000000).decode())
