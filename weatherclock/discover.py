"""Finds Davis WeatherLink Live units on the network, for Find on Network.

A WLL announces itself over multicast DNS as `_weatherlinklive._tcp`. The
question goes out from port 5353 itself, shared with avahi (SO_REUSEADDR),
and the answer is heard on the multicast group: a WLL does NOT answer a
question sent from any other port ("legacy unicast" was tried first and the
owner's unit stayed silent, while it answered at once on 5353). So this needs
no avahi tools and runs as the clock's own user. The answers carry the
unit's name and its IPv4 address; a name without an address is left out
rather than guessed.

Read off the owner's unit on 22 Dec 2026: weatherlinklive-714945.local on
port 80.
"""

import random
import socket
import struct
import time

GROUP = ('224.0.0.251', 5353)
SERVICE = '_weatherlinklive._tcp.local'
PTR, A, SRV = 12, 1, 33


def query(name=SERVICE, qid=None):
    qid = random.randint(0, 0xffff) if qid is None else qid
    q = b''.join(bytes([len(p)]) + p.encode() for p in name.split('.')) + b'\0'
    return struct.pack('>HHHHHH', qid, 0, 1, 0, 0, 0) + q + struct.pack('>HH', PTR, 1)


def _name(buf, at, depth=0):
    """(name, next offset), following compression pointers."""
    parts, jumped, end = [], False, at
    while True:
        if at >= len(buf) or depth > 20:
            raise ValueError('bad name')
        n = buf[at]
        if n == 0:
            at += 1
            break
        if n & 0xc0 == 0xc0:
            ptr = struct.unpack('>H', buf[at:at + 2])[0] & 0x3fff
            if not jumped:
                end = at + 2
            jumped, at, depth = True, ptr, depth + 1
            continue
        parts.append(buf[at + 1:at + 1 + n].decode('utf-8', 'replace'))
        at += 1 + n
    return '.'.join(parts), (end if jumped else at)


def parse(buf):
    """Every record in one answer: [(name, type, value)]. PTR and SRV values
    are names (SRV as (target, port)), A values dotted addresses."""
    _, _, qd, an, ns, ar = struct.unpack('>HHHHHH', buf[:12])
    at = 12
    for _ in range(qd):
        _, at = _name(buf, at)
        at += 4
    out = []
    for _ in range(an + ns + ar):
        name, at = _name(buf, at)
        rtype, _, _, rdlen = struct.unpack('>HHIH', buf[at:at + 10])
        at += 10
        data = at
        at += rdlen
        if rtype == PTR:
            out.append((name, PTR, _name(buf, data)[0]))
        elif rtype == SRV:
            port = struct.unpack('>H', buf[data + 4:data + 6])[0]
            out.append((name, SRV, (_name(buf, data + 6)[0], port)))
        elif rtype == A and rdlen == 4:
            out.append((name, A, socket.inet_ntoa(buf[data:data + 4])))
    return out


def units(records):
    """[(instance name, address)] from the records of all answers."""
    srv = {n: v for n, t, v in records if t == SRV}
    addr = {n.lower(): v for n, t, v in records if t == A}
    found = {}
    for n, t, v in records:
        if t == PTR and n.lower() == SERVICE:
            target = srv.get(v, (None, None))[0]
            ip = addr.get((target or '').lower())
            if ip:
                found[v] = ip
    return sorted((name.split('.')[0], ip) for name, ip in found.items())


def _socket():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, 'SO_REUSEPORT'):
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except OSError:
            pass
    s.bind(('', GROUP[1]))
    s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                 struct.pack('4s4s', socket.inet_aton(GROUP[0]), socket.inet_aton('0.0.0.0')))
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
    return s


def find(wait=3.0, sock_factory=None):
    """The question goes out twice, a second apart: the first time it was
    tried from the clock's own service, right after a restart, the WLL's
    answer never came, and a second ask is what a person would do anyway."""
    s = (sock_factory or _socket)()
    records = []
    try:
        s.settimeout(0.3)
        s.sendto(query(), GROUP)
        start = time.monotonic()
        end, again = start + wait, start + 1.0
        while time.monotonic() < end:
            if again and time.monotonic() >= again:
                s.sendto(query(), GROUP)
                again = None
            try:
                buf, _ = s.recvfrom(9000)
            except socket.timeout:
                continue
            try:
                records += parse(buf)
            except (ValueError, struct.error, IndexError):
                continue
    finally:
        s.close()
    return units(records)
