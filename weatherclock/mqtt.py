"""Home Assistant, over MQTT, with Home Assistant's own discovery: turn it on
with a broker's address (the Mosquitto add-on, usually) and the clock shows
up in Home Assistant as a device by itself, with no YAML to write.

What Home Assistant gets:
  sensors     temperature, humidity, wind, pressure, the loudest alert, the
              Wi-Fi signal, and the next alarm
  Message     a text box: what is typed shows on the clock for an hour
              (an empty one clears it)
  Backlight   the calm color, picked from the clock's own list
  Say the Time  a button
  Alarm       a switch for Alarm 1

The client is MQTT 3.1.1 written out here (CONNECT, PUBLISH and SUBSCRIBE at
QoS 0, PINGREQ), because the board has no MQTT library and installing one is
one more thing an update could break. It runs on its own thread, reconnects
by itself with a growing pause, and a broker that is down or refuses never
reaches the screen. The availability topic is the broker's last will, so
Home Assistant shows the clock unavailable when it goes away.
"""

import json
import socket
import struct
import threading
import time

PREFIX = 'homeassistant'
KEEPALIVE = 60
STATE_EVERY = 60


# --- the packets ---------------------------------------------------------------

def _varint(n):
    out = bytearray()
    while True:
        b, n = n % 128, n // 128
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _str(s):
    b = s.encode('utf-8') if isinstance(s, str) else s
    return struct.pack('!H', len(b)) + b


def packet(kind, body):
    return bytes([kind]) + _varint(len(body)) + body


def connect(client_id, user=None, password=None, will=None, keepalive=KEEPALIVE):
    flags = 0x02                                   # clean session
    payload = _str(client_id)
    if will:
        topic, message = will
        flags |= 0x04 | 0x20                       # a will, retained, QoS 0
        payload += _str(topic) + _str(message)
    if user:
        flags |= 0x80
        payload += _str(user)
        if password:
            flags |= 0x40
            payload += _str(password)
    body = _str('MQTT') + bytes([4, flags]) + struct.pack('!H', keepalive) + payload
    return packet(0x10, body)


def publish(topic, message, retain=False):
    data = message.encode('utf-8') if isinstance(message, str) else message
    return packet(0x30 | (1 if retain else 0), _str(topic) + data)


def subscribe(topics, packet_id=1):
    body = struct.pack('!H', packet_id) + b''.join(_str(t) + b'\x00' for t in topics)
    return packet(0x82, body)


PINGREQ = b'\xc0\x00'
DISCONNECT = b'\xe0\x00'


def read_packet(recv, rest=None):
    """(kind, body) from a function that answers exactly n bytes. `rest`
    reads the bytes after the first: from a socket with a timeout, the first
    may time out (nothing came), the rest must wait for theirs."""
    rest = rest or recv
    first = recv(1)[0]
    recv = rest
    mult, length = 1, 0
    for _ in range(4):
        b = recv(1)[0]
        length += (b & 0x7f) * mult
        if not b & 0x80:
            break
        mult *= 128
    else:
        raise ValueError('bad length')
    return first, recv(length) if length else b''


def parse_publish(first, body):
    """(topic, payload) of a PUBLISH, skipping the packet id at QoS 1 or 2."""
    n = struct.unpack('!H', body[:2])[0]
    topic = body[2:2 + n].decode('utf-8', 'replace')
    rest = body[2 + n:]
    qos = (first >> 1) & 3
    pid = None
    if qos:
        pid, rest = struct.unpack('!H', rest[:2])[0], rest[2:]
    return topic, rest, qos, pid


# --- the device ----------------------------------------------------------------

def node_id(host):
    return ''.join(c if c.isalnum() else '_' for c in host.lower())[:40] or 'weather_clock'


def discovery(node, name, version, colors):
    """[(topic, config)] for Home Assistant: every entity, as retained
    discovery messages."""
    base = 'weatherclock/%s' % node
    device = {'identifiers': [node], 'name': name, 'manufacturer': 'monitorio-weather-clock',
              'model': 'Weather Clock', 'sw_version': version}
    common = {'availability_topic': base + '/status', 'device': device}
    out = []

    def add(kind, key, cfg):
        cfg = dict(common, unique_id='%s_%s' % (node, key), object_id='%s_%s' % (node, key), **cfg)
        out.append(('%s/%s/%s/%s/config' % (PREFIX, kind, node, key), cfg))

    st = base + '/state'
    add('sensor', 'temperature', {'name': 'Temperature', 'state_topic': st, 'device_class': 'temperature',
                                  'unit_of_measurement': '°F', 'value_template': '{{ value_json.temperature }}'})
    add('sensor', 'humidity', {'name': 'Humidity', 'state_topic': st, 'device_class': 'humidity',
                               'unit_of_measurement': '%', 'value_template': '{{ value_json.humidity }}'})
    add('sensor', 'wind', {'name': 'Wind', 'state_topic': st, 'device_class': 'wind_speed',
                           'unit_of_measurement': 'mph', 'value_template': '{{ value_json.wind }}'})
    add('sensor', 'pressure', {'name': 'Pressure', 'state_topic': st, 'device_class': 'atmospheric_pressure',
                               'unit_of_measurement': 'inHg', 'value_template': '{{ value_json.pressure }}'})
    add('sensor', 'alert', {'name': 'Weather Alert', 'state_topic': st, 'icon': 'mdi:alert',
                            'value_template': '{{ value_json.alert }}'})
    add('sensor', 'wifi', {'name': 'Wi-Fi Signal', 'state_topic': st, 'device_class': 'signal_strength',
                           'unit_of_measurement': 'dBm', 'entity_category': 'diagnostic',
                           'value_template': '{{ value_json.wifi }}'})
    add('sensor', 'next_alarm', {'name': 'Next Alarm', 'state_topic': st, 'icon': 'mdi:alarm',
                                 'value_template': '{{ value_json.next_alarm }}'})
    add('text', 'message', {'name': 'Message', 'command_topic': base + '/message/set', 'max': 64,
                            'state_topic': base + '/message', 'icon': 'mdi:message-text'})
    add('select', 'backlight', {'name': 'Backlight', 'command_topic': base + '/backlight/set',
                                'state_topic': st, 'value_template': '{{ value_json.backlight }}',
                                'options': colors, 'icon': 'mdi:palette'})
    add('button', 'say_time', {'name': 'Say the Time', 'command_topic': base + '/say/set', 'icon': 'mdi:account-voice'})
    add('switch', 'alarm', {'name': 'Alarm', 'command_topic': base + '/alarm/set', 'state_topic': st,
                            'value_template': '{{ value_json.alarm }}', 'payload_on': 'ON', 'payload_off': 'OFF',
                            'icon': 'mdi:alarm'})
    return out


class Link:
    """The connection: started once, and follows the settings (on, off, a
    new broker) by itself."""

    def __init__(self, settings, state, act, name='Weather Clock', version='', colors=(),
                 sock=socket.create_connection, clock=time.monotonic, sleep=time.sleep):
        self.settings, self.state, self.act = settings, state, act
        self.name, self.version, self.colors = name, version, list(colors)
        self._sock, self._clock, self._sleep = sock, clock, sleep
        self.status = 'off'                       # for the page: off, connecting, connected, or why not
        self._stop = threading.Event()
        self.node = node_id(socket.gethostname())

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def wanted(self):
        cur = self.settings.current()
        if not cur.get('mqtt_on') or not cur.get('mqtt_host'):
            return None
        try:
            port = int(cur.get('mqtt_port') or 1883)
        except ValueError:
            port = 1883
        return cur['mqtt_host'], port, cur.get('mqtt_user'), cur.get('mqtt_password')

    def _run(self):
        pause = 5
        while not self._stop.is_set():
            want = self.wanted()
            if not want:
                self.status = 'off'
                self._sleep(5)
                continue
            try:
                self.status = 'connecting'
                self.session(want)
                pause = 5
            except Exception as e:                # a broker that is down or refuses: try again later
                self.status = str(e) or e.__class__.__name__
                self._sleep(pause)
                pause = min(pause * 2, 300)

    def session(self, want):
        host, port, user, password = want
        s = self._sock((host, port), timeout=10)
        try:
            base = 'weatherclock/%s' % self.node
            s.sendall(connect('weatherclock-' + self.node, user, password, (base + '/status', 'offline')))
            buf = _Reader(s)
            kind, body = read_packet(buf.wait)
            if kind >> 4 != 2 or len(body) < 2:
                raise OSError('not an MQTT broker')
            if body[1]:
                raise OSError({4: 'wrong user name or password', 5: 'not allowed'}.get(body[1],
                                                                                    'refused (%d)' % body[1]))
            for topic, cfg in discovery(self.node, self.name, self.version, self.colors):
                s.sendall(publish(topic, json.dumps(cfg), retain=True))
            s.sendall(publish(base + '/status', 'online', retain=True))
            s.sendall(subscribe([base + '/message/set', base + '/backlight/set', base + '/say/set',
                                 base + '/alarm/set']))
            self.status = 'connected'
            sent_state, sent_at, pinged = None, -1e9, self._clock()
            s.settimeout(1)
            while not self._stop.is_set() and self.wanted() == want:
                now = self._clock()
                state = self.state()
                if state != sent_state or now - sent_at >= STATE_EVERY:
                    msg = state.pop('message', None) if isinstance(state, dict) else None
                    s.sendall(publish(base + '/state', json.dumps(state), retain=True))
                    s.sendall(publish(base + '/message', msg or '', retain=True))
                    state['message'] = msg
                    sent_state, sent_at = state, now
                if now - pinged >= KEEPALIVE / 2:
                    s.sendall(PINGREQ)
                    pinged = now
                try:
                    kind, body = read_packet(buf.take, buf.wait)
                except socket.timeout:
                    continue
                if kind >> 4 == 3:
                    topic, payload, qos, pid = parse_publish(kind, body)
                    if qos == 1:
                        s.sendall(packet(0x40, struct.pack('!H', pid)))
                    self.command(topic[len(base) + 1:], payload.decode('utf-8', 'replace'))
            try:
                s.sendall(publish(base + '/status', 'offline', retain=True) + DISCONNECT)
            except OSError:
                pass
        finally:
            s.close()

    def command(self, what, payload):
        """A command from Home Assistant, handed to the clock."""
        try:
            self.act(what.removesuffix('/set'), payload)
        except Exception as e:                    # a bad command never ends the session
            print('Home Assistant command %s: %s' % (what, e), flush=True)


class _Reader:
    """Exactly n bytes from the socket, keeping what came early. `take`
    lets a timeout go up while nothing of a packet has come; `wait` is for
    the rest of a packet already started, and waits it out."""

    def __init__(self, s):
        self.s, self.buf = s, b''

    def take(self, n):
        return self._get(n, False)

    def wait(self, n):
        return self._get(n, True)

    def _get(self, n, wait):
        while len(self.buf) < n:
            try:
                chunk = self.s.recv(4096)
            except socket.timeout:
                if not wait:
                    raise
                continue
            if not chunk:
                raise OSError('the broker closed the connection')
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out
