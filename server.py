"""One private multiplayer table, with a persistent authoritative game."""
import hashlib
import hmac
import json
import os
import re
from collections import deque
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import RLock
from time import monotonic
from urllib.parse import urlsplit
from game import MIN_PLAYERS, MAX_PLAYERS, action, can_bank, game, player, points

BASE = Path(__file__).parent
FILES = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
         '/style.css': ('style.css', 'text/css'), '/icon.svg': ('icon.svg', 'image/svg+xml')}
STATE = Path(os.environ.get('ROOM_STATE', 'room.json'))
PIN = os.environ.get('ROOM_PIN', '')
PUBLIC_ORIGIN = os.environ.get('ROOM_ORIGIN', '')
LOCK = RLock()
FAILURES = deque(maxlen=32)
ROOM = json.loads(STATE.read_text()) if STATE.exists() else game()
SEEN = {p['key']:monotonic() for p in ROOM['players']}

def save():
    temporary = STATE.with_suffix('.json.tmp')
    fd = os.open(temporary, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(ROOM, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    temporary.replace(STATE)

def view(i):
    g = ROOM
    return {k:g[k] for k in ('phase','turn','round','dealer','pending','seven','winner','log','rev')} | dict(
        me=i, minPlayers=MIN_PLAYERS, maxPlayers=MAX_PLAYERS, players=[{k:p[k] for k in ('name','score','numbers','modifiers','chance','status','earned','duplicate')}
                       | dict(points=points(p), bank=can_bank(p),
                              online=monotonic()-SEEN.get(p['key'], -1e9)<18)
                       for p in g['players']])

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return  # do not log names, PINs, session tokens or game state

    def cors(self):
        origin = self.headers.get('Origin')
        if origin and origin in PUBLIC_ORIGIN.split():
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Vary', 'Origin')

    def do_OPTIONS(self):
        if not self.path.startswith('/api/') or self.headers.get('Origin') not in PUBLIC_ORIGIN.split():
            return self.error(403, 'Fel speladress.')
        self.send_response(204)
        self.cors()
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'authorization, content-type')
        self.send_header('Access-Control-Max-Age', '600')
        self.end_headers()

    def send(self, code, value, mime='application/json'):
        data = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode()
        self.send_response(code)
        self.cors()
        self.send_header('Content-Type', mime+'; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Robots-Tag', 'noindex, nofollow')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self'; img-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        if self.command != 'HEAD':
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def error(self, code, message):
        self.send(code, {'error':message})

    def key(self):
        token = self.headers.get('Authorization', '').removeprefix('Bearer ')
        if not re.fullmatch('[a-f0-9]{64}', token):
            return ''
        return hashlib.sha256(token.encode()).hexdigest()

    def seat(self, key):
        return next((i for i,p in enumerate(ROOM['players']) if p['key'] == key), None)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in FILES:
            file, mime = FILES[path]
            return self.send(200, (BASE/'web'/file).read_bytes(), mime)
        if path != '/api/state':
            return self.error(404, 'Sidan finns inte.')
        key = self.key()
        with LOCK:
            i = self.seat(key)
            if i is None:
                return self.error(401, 'Din plats finns inte kvar. Anslut igen.')
            SEEN[key] = monotonic()
            return self.send(200, view(i))

    do_HEAD = do_GET

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in ('/api/join', '/api/move'):
            return self.error(404, 'Sidan finns inte.')
        if self.headers.get('Origin') and self.headers['Origin'] not in PUBLIC_ORIGIN.split():
            return self.error(403, 'Fel speladress.')
        if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
            return self.error(415, 'Fel typ av förfrågan.')
        try:
            n = int(self.headers.get('Content-Length', '0'))
            if not 0 < n <= 1024:
                raise ValueError()
            d = json.loads(self.rfile.read(n))
            if not isinstance(d, dict):
                raise ValueError()
        except (ValueError, UnicodeError):
            return self.error(400, 'Ogiltig förfrågan.')
        key = self.key()
        if not key:
            return self.error(400, 'Anslutningen kunde inte sparas.')
        with LOCK:
            i = self.seat(key)
            if path == '/api/join':
                if i is None:
                    now = monotonic()
                    while FAILURES and now-FAILURES[0] > 300:
                        FAILURES.popleft()
                    if len(FAILURES) >= 16:
                        return self.error(429, 'För många kodförsök. Försök igen om några minuter.')
                    code = d.get('code')
                    if not isinstance(code, str) or not hmac.compare_digest(code.strip().lower().encode(), PIN.encode()):
                        FAILURES.append(now)
                        return self.error(403, 'Fel spelkod.')
                    if ROOM['phase'] == 'lobby':
                        # Unclaimed lobby seats expire. A running game always keeps its seats.
                        keep = [p for p in ROOM['players'] if now-SEEN.get(p['key'], now)<300]
                        if len(keep) != len(ROOM['players']):
                            ROOM['players'] = keep
                            ROOM['rev'] += 1
                            save()
                    if ROOM['phase'] != 'lobby' or len(ROOM['players']) >= MAX_PLAYERS:
                        return self.error(409, 'Bordet är fullt eller spelet har redan börjat.')
                    raw = d.get('name')
                    if not isinstance(raw, str) or not 1 <= len(raw.strip()) <= 18:
                        return self.error(400, 'Skriv ett namn på 1–18 tecken.')
                    name = ' '.join(raw.split())
                    if not name or any(ord(c)<32 or 127<=ord(c)<=159 or 0xD800<=ord(c)<=0xDFFF for c in name):
                        return self.error(400, 'Ange ett vanligt spelarnamn.')
                    if any(p['name'].casefold() == name.casefold() for p in ROOM['players']):
                        return self.error(409, 'Det namnet används redan.')
                    i = len(ROOM['players'])
                    ROOM['players'].append(player(name) | dict(key=key))
                    ROOM['rev'] += 1
                    save()
            elif i is None:
                return self.error(401, 'Din plats finns inte kvar. Anslut igen.')
            elif d.get('rev') != ROOM['rev']:
                return self.send(409, view(i) | {'error':'Bordet har uppdaterats. Försök igen om det är din tur.'})
            elif d.get('move') == 'reset' and ROOM['phase'] in ('play','result'):
                now = monotonic()
                rest = [player(p['name']) | dict(key=p['key'])
                        for p in ROOM['players']
                        if p['key'] == key or now-SEEN.get(p['key'], -1e9)<18]
                rev = ROOM['rev'] + 1
                ROOM.clear()
                ROOM.update(game(), rev=rev, players=rest)
                i = self.seat(key)
                save()
            elif d.get('move') == 'leave' and ROOM['phase'] in ('lobby','won'):
                if ROOM['phase'] == 'won':
                    rev = ROOM['rev'] + 1
                    rest = [player(p['name']) | dict(key=p['key'])
                            for who,p in enumerate(ROOM['players']) if who != i]
                    ROOM.clear()
                    ROOM.update(game(), rev=rev, players=rest)
                else:
                    ROOM['players'].pop(i)
                    ROOM['rev'] += 1
                SEEN.pop(key, None)
                save()
                return self.send(200, {'left':True})
            else:
                before = deepcopy(ROOM)
                if not action(ROOM, i, d.get('move'), d.get('target')):
                    return self.send(409, view(i) | {'error':'Det går inte att göra det draget nu.'})
                ROOM['rev'] += 1
                try:
                    save()
                except OSError:
                    ROOM.clear()
                    ROOM.update(before)
                    return self.error(503, 'Draget sparades inte. Försök igen.')
            SEEN[key] = monotonic()
            return self.send(200, view(i))

if __name__ == '__main__':
    if not PIN:
        raise SystemExit('Ange ROOM_PIN för att starta servern.')
    ThreadingHTTPServer(('127.0.0.1', int(os.environ.get('PORT','8788'))), Handler).serve_forever()
