"""Synthetic /proc and /sys trees shaped like the J716c, for probe tests. Writes only under a temp dir."""
import copy
import os
import struct

BASE = 'sys/firmware/devicetree/base'
SOC = 'soc@200000000'
PM = 'power-management@280600000'
PMC = 'power-management@286806000'


def be32(*vals):
    return struct.pack('>%dI' % len(vals), *vals)


def spec58():
    """A small 58-like machine: the real names and shapes, few devices."""
    return {
        'release': '7.3.0-1-58-ARCH', 'uptime': 900.0, 'compatible': [b'apple,j716c', b'apple,t6050'],
        'hwmon': [('macsmc_soc_die', {'temp1_input': '44000'}),
                  ('macsmc_hwmon', {'power1_label': 'Total System Power', 'power1_input': '9000000',
                                    'power2_label': 'Heatpipe Power', 'power2_input': '1800000',
                                    'power3_label': 'AC Input Power', 'power3_input': '9500000',
                                    'power4_label': '3.8 V Rail Power', 'power4_input': '0'})],
        'ac': '1', 'battery': {'present': '1', 'status': 'Full', 'capacity': '100', 'power_now': '0', 'temp': '270'},
        'zones': [('macsmc-battery', '27000'), ('macsmc_soc_die', '44000')],
        # label -> (reg, phandle, flags, parent labels)
        'domains': {'auss': ('248', 10, {'apple,always-on': b''}, []),
                    'atc0-cio-auss': ('348', 11, {}, ['auss']),
                    'msr0': ('300', 12, {}, []),
                    'jpg': ('310', 13, {}, []),
                    'apcie-gp': ('118', 14, {'apple,firmware-owned': b''}, [])},
        'floors': {},
        'providers': ['auss', 'atc0-cio-auss', 'msr0', 'jpg', 'apcie-gp'],
        # name -> dict(driver, status, active, suspended, of, domains, props)
        'devices': {
            '2285000000.scaler': dict(driver='apple-scaler', status='active', active=890000, suspended=0,
                                      of='scaler@2285000000', domains=['msr0']),
            '2281000000.jpeg': dict(driver='apple-jpeg', status='suspended', active=10, suspended=889000,
                                    of='jpeg@2281000000', domains=['jpg']),
            '2a1ac0000.acio': dict(driver='thunderbolt-apple', status='suspended', active=5, suspended=889000,
                                   of='acio@2a1ac0000', domains=['atc0-cio-auss']),
            '2a2f00000.iommu': dict(driver='apple-dart', status='suspended', active=1500, suspended=888000,
                                    of='iommu@2a2f00000', domains=[]),
            '2a2280000.usb': dict(driver='dwc3-apple', status='suspended', active=0, suspended=889000,
                                  of='usb@2a2280000', domains=[], wakeup='enabled'),
            '28c600000.smc': dict(driver='macsmc', status='unsupported', of='smc@28c600000', domains=[]),
        },
        'genpd_virtual': {},
        'wakeup': [('2a2280000.usb', 0), ('macsmc-ac', 1)],
        'interrupts': ['AIC2 66438 Level 28c608000.mailbox-recv', 'AIC2 67874 Level nvme-apple'],
        'irq_counts': [27000, 330000],
        'sleep_params': {'deep': 'N', 'untested_commit': 'N', 'pmu_notes': 'Y'},
        'wdt_params': {},
        'typec': 4, 'sound': 2,
        'pci': {},
    }


def spec79(base=None):
    """The predicted 79: static58v79 deltas applied to the 58 spec."""
    s = copy.deepcopy(base or spec58())
    s['release'] = '7.3.0-1-79-ARCH'
    s['domains']['auss'] = ('248', 10, {}, [])                     # always-on dropped
    s['floors'] = {'soc-vmax': (2, 20)}                              # PMC floor: rail level, phandle
    s['providers'] = s['providers'] + ['pmc-soc-vmax']              # pmc.c names it pmc-<label>
    s['devices']['2285000000.scaler'].update(status='suspended', active=2000, suspended=890000)
    s['devices']['2281000000.jpeg']['domains'] = ['jpg', 'soc-vmax']
    s['devices']['2a2f00000.iommu']['props'] = {'apple,keep-live-across-sleep': b''}
    s['zones'] = s['zones'] + [('soc-die-thermal', '44000')]
    s['wdt_params'] = {'hibernation_restore_timeout': '150'}
    # 79 renames SMC hwmon nodes; indices move: keep labels, shuffle order
    s['hwmon'][1] = ('macsmc_hwmon', {'power1_label': 'AC Input Power', 'power1_input': '9500000',
                                      'power2_label': 'Total System Power', 'power2_input': '8900000',
                                      'power3_label': 'Heatpipe Power', 'power3_input': '1700000',
                                      'power4_label': '3.8 V Rail Power', 'power4_input': '0'})
    return s


def w(root, rel, data):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())


def link(root, rel, target):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    os.symlink(target, p)


def build(root, s):
    os.makedirs(os.path.join(root, 'proc'), exist_ok=True)
    os.makedirs(os.path.join(root, BASE), exist_ok=True)
    os.symlink(os.path.join('..', BASE), os.path.join(root, 'proc/device-tree'))
    w(root, BASE + '/compatible', b'\0'.join(s['compatible']) + b'\0')
    w(root, 'proc/sys/kernel/osrelease', s['release'] + '\n')
    w(root, 'proc/uptime', f"{s['uptime']} 1000.0\n")
    w(root, 'proc/loadavg', '0.20 0.30 0.30 1/500 1234\n')
    lines = ['           CPU0       CPU1']
    for i, (name, n) in enumerate(zip(s['interrupts'], s['irq_counts'])):
        lines.append(f'{40 + i}: {n // 2} {n - n // 2} {name}')
    lines.append('IPI0: 100 100 Rescheduling interrupts')
    w(root, 'proc/interrupts', '\n'.join(lines) + '\n')
    w(root, 'proc/stat', 'cpu  100 0 100 10000 0 0 0 0 0 0\nintr 500000 0\n')
    for i, (name, files) in enumerate(s['hwmon']):
        w(root, f'sys/class/hwmon/hwmon{i}/name', name + '\n')
        for f, v in files.items():
            w(root, f'sys/class/hwmon/hwmon{i}/{f}', v + '\n')
    w(root, 'sys/class/power_supply/macsmc-ac/online', s['ac'] + '\n')
    for f, v in s['battery'].items():
        w(root, f'sys/class/power_supply/macsmc-battery/{f}', v + '\n')
    for i, (typ, temp) in enumerate(s['zones']):
        w(root, f'sys/class/thermal/thermal_zone{i}/type', typ + '\n')
        w(root, f'sys/class/thermal/thermal_zone{i}/temp', temp + '\n')
    ph = {}
    for label, (reg, phandle, flags, parents) in s['domains'].items():
        ph[label] = phandle
    for label, (level, phandle) in s['floors'].items():
        ph[label] = phandle
    for label, (reg, phandle, flags, parents) in s['domains'].items():
        nb = f'{BASE}/{SOC}/{PM}/power-controller@{reg}'
        w(root, nb + '/label', label.encode() + b'\0')
        w(root, nb + '/#power-domain-cells', be32(0))
        w(root, nb + '/phandle', be32(phandle))
        for f, v in flags.items():
            w(root, f'{nb}/{f}', v)
        if parents:
            w(root, nb + '/power-domains', be32(*[ph[p] for p in parents]))
    for label, (level, phandle) in s['floors'].items():
        nb = f'{BASE}/{SOC}/{PMC}/floor-{label}'
        w(root, nb + '/label', label.encode() + b'\0')
        w(root, nb + '/#power-domain-cells', be32(0))
        w(root, nb + '/phandle', be32(phandle))
        w(root, nb + '/apple,rail', be32(1))
        w(root, nb + '/apple,level', be32(level))
    for p in s['providers']:
        label = p[4:] if p.startswith('pmc-') else p
        if label in s['floors']:
            node = f'{SOC}/{PMC}/floor-{label}'
        else:
            node = f"{SOC}/{PM}/power-controller@{s['domains'][label][0]}"
        os.makedirs(os.path.join(root, 'sys/bus/genpd_provider/devices', p), exist_ok=True)
        link(root, f'sys/bus/genpd_provider/devices/{p}/of_node', f'../../../../firmware/devicetree/base/{node}')
    for name, d in s['devices'].items():
        base = f'sys/bus/platform/devices/{name}'
        node = f"{BASE}/{SOC}/{d['of']}"
        os.makedirs(os.path.join(root, node), exist_ok=True)
        if d.get('domains'):
            w(root, node + '/power-domains', be32(*[ph[x] for x in d['domains']]))
        for f, v in d.get('props', {}).items():
            w(root, f'{node}/{f}', v)
        os.makedirs(os.path.join(root, base, 'power'), exist_ok=True)
        if d.get('driver'):
            os.makedirs(os.path.join(root, 'sys/bus/platform/drivers', d['driver']), exist_ok=True)
            link(root, base + '/driver', f"../../drivers/{d['driver']}")
        link(root, base + '/of_node', f"../../../../firmware/devicetree/base/{SOC}/{d['of']}")
        w(root, base + '/power/runtime_status', d['status'] + '\n')
        w(root, base + '/power/control', 'auto\n')
        if d['status'] != 'unsupported':
            w(root, base + '/power/runtime_active_time', f"{d['active']}\n")
            w(root, base + '/power/runtime_suspended_time', f"{d['suspended']}\n")
        if d.get('wakeup'):
            w(root, base + '/power/wakeup', d['wakeup'] + '\n')
    for name, d in s['genpd_virtual'].items():
        base = f'sys/bus/genpd/devices/{name}'
        w(root, base + '/power/runtime_status', d['status'] + '\n')
        w(root, base + '/power/runtime_active_time', f"{d['active']}\n")
        w(root, base + '/power/runtime_suspended_time', f"{d['suspended']}\n")
    for name, d in s['pci'].items():
        base = f'sys/bus/pci/devices/{name}'
        if d.get('driver'):
            os.makedirs(os.path.join(root, 'sys/bus/pci/drivers', d['driver']), exist_ok=True)
            link(root, base + '/driver', f"../../drivers/{d['driver']}")
        w(root, base + '/power/runtime_status', d['status'] + '\n')
        w(root, base + '/power/runtime_active_time', '10\n')
        w(root, base + '/power/runtime_suspended_time', '800000\n')
        w(root, base + '/power_state', 'D3hot\n')
        for a, v in d.get('link', {}).items():
            w(root, f'{base}/link/{a}', v + '\n')
    for i, (name, ev) in enumerate(s['wakeup']):
        wb = f'sys/class/wakeup/wakeup{i}'
        w(root, wb + '/name', name + '\n')
        for f in ('event_count', 'active_count', 'wakeup_count', 'expire_count', 'total_time_ms'):
            w(root, f'{wb}/{f}', f'{ev if f == "event_count" else 0}\n')
    for p, v in s['sleep_params'].items():
        w(root, f'sys/module/apple_sleep/parameters/{p}', v + '\n')
    for p, v in s['wdt_params'].items():
        w(root, f'sys/module/apple_wdt/parameters/{p}', v + '\n')
    w(root, 'sys/module/watchdog/parameters/open_timeout', '0\n')
    w(root, 'sys/module/watchdog/parameters/handle_boot_enabled', 'Y\n')
    w(root, 'sys/module/pcie_aspm/parameters/policy', '[default] performance powersave powersupersave\n')
    for i in range(s['typec']):
        os.makedirs(os.path.join(root, f'sys/class/typec/port{i}'), exist_ok=True)
    for i in range(s['sound']):
        os.makedirs(os.path.join(root, f'sys/class/sound/card{i}'), exist_ok=True)
    w(root, 'sys/class/backlight/apple-panel-bl/actual_brightness', '240\n')
    os.makedirs(os.path.join(root, 'sys/bus/usb/devices'), exist_ok=True)
    return root
