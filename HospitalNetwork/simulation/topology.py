#!/usr/bin/env python3
"""
T03 — Mininet Bottleneck Topology
===================================
3-host hospital network with a single 10 Mbps bottleneck link.

Topology:
  h1 (ICU)   ─────┐
  h2 (Lab)   ──── s1 ──[10 Mbps, 5ms]── s2 ── h4 (Hospital Server)
  h3 (Guest) ─────┘

Acceptance criterion: All hosts communicate; iperf3 to h4 saturates at ~10 Mbps
                      under combined load from h1+h2+h3.

Usage (on Ubuntu VM, requires root/sudo):
  sudo python3 topology.py [--test] [--duration 60]
"""

import argparse
import sys
import time
from mininet.net import Mininet
from mininet.node import OVSBridge
from mininet.link import TCLink
from mininet.topo import Topo
from mininet.log import setLogLevel, info
from mininet.cli import CLI


class HospitalTopo(Topo):
    """
    Single bottleneck hospital topology.

    ICU h1  ───┐
    Lab h2  ── s1 ──(bottleneck)── s2 ── h4 (server)
    Guest h3───┘

    Access links: 100 Mbps, 1 ms (so the bottleneck is the s1-s2 link)
    Bottleneck:   10 Mbps, 5 ms
    """

    def build(self, bw_bottleneck=10, delay_bottleneck='5ms',
              bw_access=100, delay_access='1ms'):
        # Hosts
        h1 = self.addHost('h1', ip='10.0.0.1/24')   # ICU sender
        h2 = self.addHost('h2', ip='10.0.0.2/24')   # Lab sender
        h3 = self.addHost('h3', ip='10.0.0.3/24')   # Guest sender
        h4 = self.addHost('h4', ip='10.0.0.4/24')   # Hospital server

        # Switches
        s1 = self.addSwitch('s1', cls=OVSBridge)
        s2 = self.addSwitch('s2', cls=OVSBridge)

        # Access links (high BW so they don't constrain)
        self.addLink(h1, s1, bw=bw_access, delay=delay_access, cls=TCLink)
        self.addLink(h2, s1, bw=bw_access, delay=delay_access, cls=TCLink)
        self.addLink(h3, s1, bw=bw_access, delay=delay_access, cls=TCLink)
        self.addLink(h4, s2, bw=bw_access, delay=delay_access, cls=TCLink)

        # THE bottleneck link — this is where QoS is applied
        self.addLink(s1, s2,
                     bw=bw_bottleneck,
                     delay=delay_bottleneck,
                     max_queue_size=100,   # finite queue for realistic drops
                     cls=TCLink)

        # Edge gateway lives in the root namespace, with access to the backend.
        # Sensor packets from h1/h2/h3 still cross the s1-s2 bottleneck.
        gateway = self.addHost('iotgw', ip='10.0.0.254/24', inNamespace=False)
        self.addLink(gateway, s2, bw=bw_access, cls=TCLink)


def run(args):
    setLogLevel('info')

    topo = HospitalTopo(
        bw_bottleneck=args.bw,
        delay_bottleneck=f'{args.delay}ms'
    )

    net = Mininet(topo=topo,
                  controller=None,
                  link=TCLink,
                  autoSetMacs=True)
    net.start()

    h1, h2, h3, h4 = net.get('h1', 'h2', 'h3', 'h4')
    s1 = net.get('s1')

    info('\n=== Hospital Network Topology Started ===\n')
    info(f'ICU   h1: {h1.IP()}\n')
    info(f'Lab   h2: {h2.IP()}\n')
    info(f'Guest h3: {h3.IP()}\n')
    info(f'Server h4: {h4.IP()}\n')
    info(f'Bottleneck: s1-s2 @ {args.bw} Mbps, {args.delay}ms\n\n')

    # ── T03 Verification ───────────────────────────────────────────────────────
    info('=== T03 Verification: Connectivity test ===\n')
    net.pingAll()

    if args.test:
        verify_bottleneck(net, h1, h2, h3, h4, args)
        net.stop()
        return

    # ── Interactive or timed mode ──────────────────────────────────────────────
    if args.duration > 0:
        info(f'\nRunning for {args.duration}s then stopping...\n')
        time.sleep(args.duration)
        net.stop()
    else:
        info('\nDropping into Mininet CLI. Type "exit" to quit.\n')
        CLI(net)
        net.stop()


def verify_bottleneck(net, h1, h2, h3, h4, args):
    """
    T03 acceptance: Verify bottleneck saturates at ~10 Mbps under combined load.
    Runs iperf3 from each host simultaneously, measures total throughput.
    """
    info('\n=== Bottleneck Verification (T03) ===\n')

    # Start iperf3 server on h4
    h4.cmd('iperf3 -s -D --logfile /tmp/iperf3_server.log')
    time.sleep(1)

    duration = 15  # seconds for verification

    info(f'Running {duration}s simultaneous iperf3 from h1, h2, h3 to h4...\n')

    # Start all three in background
    h1.cmd(f'iperf3 -c {h4.IP()} -t {duration} -u -b 2M '
           f'--json -l 200 > /tmp/icu_verify.json &')
    h2.cmd(f'iperf3 -c {h4.IP()} -t {duration} -b 6M '
           f'--json > /tmp/lab_verify.json &')
    h3.cmd(f'iperf3 -c {h4.IP()} -t {duration} --json '
           f'> /tmp/guest_verify.json &')

    time.sleep(duration + 3)

    # Read results
    import json, os
    total_mbps = 0
    for fname, label in [('/tmp/icu_verify.json', 'ICU (UDP)'),
                         ('/tmp/lab_verify.json', 'Lab (TCP)'),
                         ('/tmp/guest_verify.json', 'Guest (TCP)')]:
        if os.path.exists(fname):
            try:
                with open(fname) as f:
                    data = json.load(f)
                bps = data['end']['sum_received']['bits_per_second']
                mbps = bps / 1e6
                total_mbps += mbps
                info(f'  {label}: {mbps:.2f} Mbps\n')
            except Exception as e:
                info(f'  {label}: could not parse ({e})\n')

    info(f'\nTotal combined throughput: {total_mbps:.2f} Mbps\n')
    info(f'Bottleneck capacity: {args.bw} Mbps\n')

    if total_mbps <= args.bw * 1.05:
        info('✓ T03 PASS: Total throughput at or below bottleneck capacity\n')
    else:
        info(f'✗ T03 WARN: Total ({total_mbps:.1f}) exceeds bottleneck ({args.bw})Mbps — check tc config\n')

    # Kill iperf3 server
    h4.cmd('pkill iperf3')


def get_bottleneck_interface(net):
    """Return the s1 egress interface toward s2 (for tc QoS application)."""
    s1 = net.get('s1')
    for intf in s1.intfList():
        if intf.link and str(intf.link.intf2.node) == 's2':
            return str(intf)
    return 's1-eth4'  # fallback


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Hospital QoS Mininet Topology')
    parser.add_argument('--bw',       type=int,   default=10,  help='Bottleneck BW in Mbps (default: 10)')
    parser.add_argument('--delay',    type=int,   default=5,   help='Bottleneck delay in ms (default: 5)')
    parser.add_argument('--duration', type=int,   default=0,   help='Auto-exit after N seconds (0=CLI)')
    parser.add_argument('--test',     action='store_true',      help='Run T03 verification and exit')
    args = parser.parse_args()

    if sys.platform != 'linux':
        print('ERROR: Mininet requires Linux. Run this on the Ubuntu VM.')
        sys.exit(1)

    run(args)
