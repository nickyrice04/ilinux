"""Report one closed-lid session from local telemetry. No system changes."""
import json
from pathlib import Path
import sys


def report(rows):
    start = next((i for i,r in enumerate(rows) if r['closed'] is True), None)
    if start is None:
        return 'No closure recorded yet.'
    rows = rows[start:]
    a, b = rows[0], rows[-1]
    duration = b['boot_s'] - a['boot_s']
    if duration < 1:
        return 'Closure detected. Waiting for more samples.'
    asleep = max(0, duration - b['mono_s'] + a['mono_s'])
    stable = [r for r in rows if r['closed'] and r['boot_s']-a['boot_s'] >= 2]
    dark = sum(r['brightness'] == 0 and r['dpms'] == 'Off' for r in stable)
    temps = [r['temp']/10 for r in rows if r['temp'] is not None]
    lines = [
        'Complete' if b['event']=='reopened' else 'Partial measurement through the most recent sample',
        f"{a['wall']} to {b['wall']}",
        f"Elapsed {duration/3600:.3f} h, suspend clock time {asleep:.1f} s",
        f"Charge display {a['capacity']}% to {b['capacity']}%",
        f"Panel off with zero brightness at {dark} of {len(stable)} settled, closed samples",
    ]
    if temps:
        lines.append(f'Battery temperature {temps[0]:.1f} to {temps[-1]:.1f} C, peak {max(temps):.1f} C')
    if a['event']=='closed-at-start':
        lines.append('Logging started after lid close.')
    if any(r['ac'] != 0 or r['status'] != 'Discharging' for r in rows):
        return '\n'.join(lines+['Power source changed or was unavailable. No battery-only estimate.'])
    # macsmc charge_counter counts signed microamp-hours. Use the mean
    # terminal voltage of each interval to estimate energy at the battery.
    if not all(r.get(k) is not None for k in ('charge_counter','voltage_now','charge_full') for r in rows):
        return '\n'.join(lines+['Charge counter data incomplete.'])
    wh = 0
    for left,right in zip(rows,rows[1:]):
        delta = left['charge_counter'] - right['charge_counter']
        seconds = right['boot_s']-left['boot_s']
        if delta < -1000 or delta > 10000 + seconds * 12000:
            return '\n'.join(lines+['Charge counter discontinuity. Withholding drain estimate.'])
        wh += delta * (left['voltage_now'] + right['voltage_now']) / 2e12
    mah = (a['charge_counter']-b['charge_counter'])/1000
    pct = 100000*mah/a['charge_full']
    lines.append(f'Counter loss {mah:.1f} mAh ({pct:.2f}% of full charge), estimated {wh:.3f} Wh')
    if duration >= 60:
        lines.append(f'Average {wh*3600/duration:.2f} W, {pct*3600/duration:.2f}% of full charge per hour')
    if duration < 1800:
        lines.append('Short interval. Screen transitions and gauge timing may skew this result.')
    return '\n'.join(lines)


if __name__ == '__main__':
    folder = Path(__file__).resolve().parent/'readings'
    f = Path(sys.argv[1]) if len(sys.argv)>1 else max(folder.glob('closed-*.jsonl'))
    print(report([json.loads(s) for s in f.read_text().splitlines() if s.strip()]))
