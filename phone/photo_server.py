#!/usr/bin/env python3
"""포켓몬 카드 사진 서버 (Termux용)

- 카드 사진을 휴대폰 저장공간에 저장하고, 친구들 브라우저에 보여준다.
- cloudflared 임시 터널로 인터넷에 공개하고, 바뀐 주소를 Firebase에 자동 등록한다.
- 파이썬 표준 라이브러리만 사용 (추가 설치: python, cloudflared)

실행:  python photo_server.py
"""
import json, os, re, shutil, signal, subprocess, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB_URL = 'https://rudwo-c0f78-default-rtdb.asia-southeast1.firebasedatabase.app/bankSim'
PORT = 8787
MAX_BYTES = 4 * 1024 * 1024          # 사진 1장 최대 4MB
PID_RE = re.compile(r'^[-_A-Za-z0-9]{1,40}$')

# 저장 위치: 휴대폰 사진 폴더(갤러리에서 보임) → 안 되면 Termux 홈
_shared = os.path.expanduser('~/storage/shared/Pictures')
PHOTO_DIR = os.path.join(_shared, 'PokeCards') if os.path.isdir(_shared) else os.path.expanduser('~/pokecards')
os.makedirs(PHOTO_DIR, exist_ok=True)


def log(*a):
    try:
        print(time.strftime('[%H:%M:%S]'), *a, flush=True)
    except UnicodeEncodeError:   # 이모지를 못 찍는 터미널
        print(time.strftime('[%H:%M:%S]'), *(str(x).encode('ascii', 'replace').decode() for x in a), flush=True)


def db(method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f'{DB_URL}/{path}.json', data=data, method=method,
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read() or b'null')


def product(pid):
    try:
        return db('GET', f'products/{pid}')
    except Exception as e:
        log('Firebase 조회 실패:', e)
        return None


class Handler(BaseHTTPRequestHandler):
    server_version = 'PokeCardPhotos/1.0'

    def log_message(self, fmt, *args):   # 기본 접속 로그는 너무 많아서 끔
        pass

    def cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def reply(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.cors()
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def pid_from_path(self, prefix):
        m = re.match(rf'^{prefix}([-_A-Za-z0-9]{{1,40}})(\.jpg)?(\?.*)?$', self.path)
        return m.group(1) if m else None

    def do_OPTIONS(self):
        self.send_response(204)
        self.cors()
        self.end_headers()

    def do_GET(self):
        if self.path.startswith('/health'):
            return self.reply(200, {'ok': True, 'photos': len(os.listdir(PHOTO_DIR))})
        pid = self.pid_from_path('/photo/')
        file = pid and os.path.join(PHOTO_DIR, pid + '.jpg')
        if not file or not os.path.isfile(file):
            return self.reply(404, {'error': '사진 없음'})
        size = os.path.getsize(file)
        self.send_response(200)
        self.cors()
        self.send_header('Content-Type', 'image/jpeg')
        self.send_header('Content-Length', str(size))
        self.send_header('Cache-Control', 'public, max-age=86400')
        self.end_headers()
        with open(file, 'rb') as f:
            shutil.copyfileobj(f, self.wfile)

    def do_POST(self):
        # POST /upload/<상품ID>  (본문: JPEG)
        pid = self.pid_from_path('/upload/')
        if not pid:
            return self.reply(400, {'error': '잘못된 주소'})
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > MAX_BYTES:
            return self.reply(413, {'error': '사진은 4MB 이하만 가능'})
        data = self.rfile.read(n)
        if not data.startswith(b'\xff\xd8'):
            return self.reply(400, {'error': 'JPEG 사진만 가능'})
        # 아무나 올리지 못하게: DB에 등록된 카드여야 함
        if not product(pid):
            return self.reply(403, {'error': '등록되지 않은 카드'})
        with open(os.path.join(PHOTO_DIR, pid + '.jpg'), 'wb') as f:
            f.write(data)
        log(f'📷 저장: {pid}.jpg ({n // 1024}KB)')
        self.reply(200, {'ok': True})

    def do_DELETE(self):
        # 카드가 DB에서 지워진 뒤에만 사진 삭제 허용
        pid = self.pid_from_path('/photo/')
        if not pid:
            return self.reply(400, {'error': '잘못된 주소'})
        if product(pid):
            return self.reply(403, {'error': '아직 판매 중인 카드'})
        file = os.path.join(PHOTO_DIR, pid + '.jpg')
        if os.path.isfile(file):
            os.remove(file)
            log(f'🗑 삭제: {pid}.jpg')
        self.reply(200, {'ok': True})


def run_tunnel():
    """cloudflared 임시 터널을 띄우고, 주소가 나오면 Firebase에 등록. 끊기면 다시 띄움."""
    while True:
        log('🌐 터널 시작…')
        p = subprocess.Popen(['cloudflared', 'tunnel', '--no-autoupdate', '--url', f'http://127.0.0.1:{PORT}'],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in p.stdout:
            m = re.search(r'https://[-a-z0-9]+\.trycloudflare\.com', line)
            if m:
                url = m.group(0)
                state['url'] = url
                log('✅ 공개 주소:', url)
                heartbeat()
        p.wait()
        state['url'] = None
        log('⚠ 터널이 끊겼습니다. 5초 뒤 다시 연결합니다.')
        time.sleep(5)


def heartbeat():
    if state['url']:
        try:
            db('PUT', 'settings/photoServer', {'url': state['url'], 'updated': int(time.time() * 1000)})
        except Exception as e:
            log('Firebase 등록 실패:', e)


def heartbeat_loop():
    while True:
        time.sleep(60)
        heartbeat()


state = {'url': None}

if __name__ == '__main__':
    if not shutil.which('cloudflared'):
        sys.exit('cloudflared가 없습니다. 먼저:  pkg install cloudflared')
    if shutil.which('termux-wake-lock'):
        subprocess.call(['termux-wake-lock'])   # 화면이 꺼져도 계속 실행
    log('📁 사진 저장 위치:', PHOTO_DIR)
    httpd = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    log(f'🖥  사진 서버 실행 중 (포트 {PORT})')
    threading.Thread(target=heartbeat_loop, daemon=True).start()

    def stop(*_):
        log('종료합니다.')
        try:
            db('DELETE', 'settings/photoServer')
        except Exception:
            pass
        os._exit(0)
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    run_tunnel()
