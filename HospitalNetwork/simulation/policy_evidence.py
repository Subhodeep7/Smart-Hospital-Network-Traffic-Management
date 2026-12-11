"""Read-only validation of installed HTB rates and fixed netem settings."""
import re

def verify(classes, qdiscs):
    rates = {}
    for line in classes.splitlines():
        match = re.search(r'^class htb (1:\w+) .*?rate ([\d.]+)([KM]?)bit ceil ([\d.]+)([KM]?)bit', line)
        if match:
            scale = {'': 1, 'K': 1000, 'M': 1000000}
            rates[match[1]] = (float(match[2])*scale[match[3]], float(match[4])*scale[match[5]])
    leaves = [q for q in qdiscs if not q.get('root')]
    fixed = bool(leaves) and all(q.get('kind') == 'netem' and
        q.get('options', {}).get('limit') == 100 and
        q.get('options', {}).get('delay', {}).get('delay') == .005 for q in leaves)
    profiles = {
        'BASELINE': {'1:1': (1e7, 1e7), '1:30': (1e7, 1e7)},
        'STATIC_OR_ADAPTIVE_RELAX': {'1:1': (1e7, 1e7), '1:10': (2e6, 4e6),
            '1:20': (4e6, 8e6), '1:30': (1e6, 1e7)},
        'ADAPTIVE_PROTECT': {'1:1': (1e7, 1e7), '1:10': (2e6, 6e6),
            '1:20': (4e6, 8e6), '1:30': (.5e6, 4e6)}}
    for name, expected in profiles.items():
        if fixed and rates == expected and {q.get('parent') for q in leaves} == set(expected)-{'1:1'}:
            return {'verified': True, 'profile': name, 'scope': 'HTB rates/ceilings, leaf delay and queue limits',
                    'icuReservationMbps': 0 if name == 'BASELINE' else 2}
    return {'verified': False, 'profile': None, 'scope': 'Readback did not match an allowlisted profile'}
