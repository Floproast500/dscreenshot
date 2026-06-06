import sys
import logging
import threading
import time
import webbrowser
from pathlib import Path
from flask import Flask, render_template, jsonify, request, send_from_directory, abort
from PIL import Image

from capture import CaptureManager

# ── Path resolution (works both from source and PyInstaller bundle) ────────────
if getattr(sys, 'frozen', False):
    # Running as compiled exe: templates/static live in the extraction temp dir;
    # screenshots/thumbnails live next to the exe so they persist between runs.
    _bundle = Path(sys._MEIPASS)
    _here   = Path(sys.executable).parent
else:
    _bundle = Path(__file__).parent
    _here   = Path(__file__).parent

SCREENSHOTS_DIR = _here / 'screenshots'
THUMBS_DIR      = _here / 'thumbnails'

# Suppress werkzeug request-per-line noise; keep warnings/errors.
logging.getLogger('werkzeug').setLevel(logging.WARNING)

app = Flask(__name__,
            template_folder=str(_bundle / 'templates'),
            static_folder=str(_bundle / 'static'))

capture = CaptureManager(SCREENSHOTS_DIR, THUMBS_DIR)


# ── Status & control ──────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/status')
def api_status():
    return jsonify(capture.get_status())


@app.route('/api/start', methods=['POST'])
def api_start():
    d = request.get_json(silent=True) or {}
    capture.start(
        sensitivity=float(d.get('sensitivity', 30)),
        cooldown=float(d.get('cooldown', 5)),
    )
    return jsonify({'ok': True})


@app.route('/api/stop', methods=['POST'])
def api_stop():
    capture.stop()
    return jsonify({'ok': True})


@app.route('/api/capture', methods=['POST'])
def api_capture():
    ok = capture.capture_now()
    return jsonify({'ok': ok})


# ── Library metadata ──────────────────────────────────────────────────────────

@app.route('/api/games')
def api_games():
    if not SCREENSHOTS_DIR.exists():
        return jsonify([])
    games = []
    for d in SCREENSHOTS_DIR.iterdir():
        if d.is_dir():
            count = sum(1 for _ in d.rglob('*.png'))
            if count:
                games.append({'name': d.name, 'count': count})
    return jsonify(sorted(games, key=lambda x: x['name'].lower()))


@app.route('/api/dates')
def api_dates():
    game = request.args.get('game', '').strip()
    if not game:
        return jsonify([])
    game_dir = SCREENSHOTS_DIR / game
    if not game_dir.exists():
        return jsonify([])
    dates = []
    for d in sorted(game_dir.iterdir(), reverse=True):
        if d.is_dir():
            count = sum(1 for _ in d.glob('*.png'))
            if count:
                dates.append({'date': d.name, 'count': count})
    return jsonify(dates)


@app.route('/api/screenshots')
def api_screenshots():
    game = request.args.get('game', '').strip()
    date = request.args.get('date', '').strip()
    page = max(1, int(request.args.get('page', 1)))
    per_page = min(48, max(12, int(request.args.get('per_page', 24))))

    search = SCREENSHOTS_DIR
    if game:
        search = search / game
        if date:
            search = search / date

    if not search.exists():
        return jsonify({'items': [], 'total': 0, 'page': 1, 'pages': 0})

    def _mtime(f):
        try:
            return f.stat().st_mtime
        except OSError:
            return 0.0

    all_files = sorted(
        (f for f in search.rglob('*.png') if f.is_file()),
        key=_mtime,
        reverse=True,
    )
    total = len(all_files)
    pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, pages)

    items = []
    for f in all_files[(page - 1) * per_page: page * per_page]:
        rel = f.relative_to(SCREENSHOTS_DIR)
        parts = rel.parts
        items.append({
            'url': f'/screenshots/{rel.as_posix()}',
            'thumb': f'/thumb/{rel.as_posix()}',
            'game': parts[0] if len(parts) > 0 else '',
            'date': parts[1] if len(parts) > 1 else '',
            'name': f.name,
        })

    return jsonify({'items': items, 'total': total, 'page': page, 'pages': pages})


# ── File serving ──────────────────────────────────────────────────────────────

@app.route('/screenshots/<path:filepath>')
def serve_screenshot(filepath):
    return send_from_directory(str(SCREENSHOTS_DIR.resolve()), filepath)


@app.route('/thumb/<path:filepath>')
def serve_thumb(filepath):
    thumb_rel = Path(filepath).with_suffix('.jpg')
    thumb_path = THUMBS_DIR / thumb_rel

    if not thumb_path.exists():
        source = SCREENSHOTS_DIR / filepath
        if not source.exists():
            abort(404)
        img = Image.open(source)
        img.thumbnail((400, 225))
        if img.mode in ('RGBA', 'P', 'LA'):
            img = img.convert('RGB')
        thumb_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(thumb_path), 'JPEG', quality=82, optimize=True)

    return send_from_directory(str(THUMBS_DIR.resolve()), str(thumb_rel))


# ── Entry point ───────────────────────────────────────────────────────────────

def _open_browser():
    time.sleep(1.8)
    webbrowser.open_new_tab('http://localhost:5000')


if __name__ == '__main__':
    SCREENSHOTS_DIR.mkdir(exist_ok=True)
    THUMBS_DIR.mkdir(exist_ok=True)
    print('=' * 48)
    print('  DScreenshot')
    print('  http://localhost:5000')
    print('  Close this window to stop.')
    print('=' * 48)
    # Auto-open browser only when running as frozen exe
    if getattr(sys, 'frozen', False):
        threading.Thread(target=_open_browser, daemon=True).start()
    app.run(host='0.0.0.0', port=5000, use_reloader=False, threaded=True)
