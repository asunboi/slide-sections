#!/usr/bin/env python3
"""Run the local Slide Sections app, or apply a saved project from the CLI."""
import argparse
import atexit
import errno
import io
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import signal
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from deck import Deck, DEFAULT_STYLE, export_deck, preview_svg, validate_config, validate_layouts
from studio import example, image_for, inspect_slide, export_project, proof_copy, apply_workspace

ROOT = Path(__file__).resolve().parent
SESSIONS = {}
LOCK = threading.RLock()
RENDER_LOCK = threading.Lock()
TEMP = Path(tempfile.mkdtemp(prefix='slide-sections-'))
atexit.register(lambda: shutil.rmtree(TEMP, ignore_errors=True))
MAX_UPLOAD = 150 * 1024 * 1024


def binary(name):
    candidates = [shutil.which(name),
                  str(Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override' / name),
                  str(Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/fallback' / name)]
    if name == 'soffice':
        candidates.append('/Applications/LibreOffice.app/Contents/MacOS/soffice')
    return next((p for p in candidates if p and Path(p).is_file() and os.access(p, os.X_OK)), None)


def render_slides(session):
    office, ppm = binary('soffice'), binary('pdftoppm')
    if not office or not ppm:
        session['renderStatus'] = 'unavailable'
        session['renderMessage'] = 'Slide outlines are shown. Install LibreOffice and Poppler for rendered thumbnails.'
        return
    try:
        session['renderStatus'] = 'rendering'
        deck, directory = session['deck'], session['directory']
        source = directory / 'deck.pptx'
        # Existing app footers are removed only from the temporary thumbnail copy.
        source.write_bytes(export_deck(deck, dict(sections=[], style={**DEFAULT_STYLE, 'logo':False, 'slideNumbers':False}), allow_empty=True) if deck.saved else deck.data)
        with RENDER_LOCK:
            subprocess.run([office, '--headless', '--convert-to', 'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}',
                            '--outdir', str(directory), str(source)],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180, check=True)
        pdf = directory / 'deck.pdf'
        if not pdf.exists():
            raise RuntimeError('No PDF was produced.')
        subprocess.run([ppm, '-jpeg', '-r', '65', '-scale-to', '1000', str(pdf), str(directory / 'slide')],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180, check=True)
        files = sorted(directory.glob('slide-*.jpg'), key=lambda p: int(p.stem.split('-')[-1]))
        if len(files) != len(deck.slides):
            raise RuntimeError('Thumbnail count did not match the deck, so outlines are used to keep slide numbers correct.')
        for number, path in enumerate(files, 1):
            path.rename(directory / f'thumb-{number}.jpg')
        session['renderStatus'] = 'ready'
        session['renderMessage'] = 'Rendered slide previews. PowerPoint may render some fonts or effects differently.'
    except Exception:
        session['renderStatus'] = 'unavailable'
        session['renderMessage'] = 'Slide rendering was unavailable. You can still select by slide number and title, preview the footer, and export.'


def render_proof(data):
    office, ppm = binary('soffice'), binary('pdftoppm')
    if not office or not ppm:
        raise ValueError('Install LibreOffice and Poppler for rendered previews. Editing and export still work.')
    with tempfile.TemporaryDirectory(dir=TEMP) as tmp:
        source = Path(tmp) / 'proof.pptx'
        source.write_bytes(data)
        with RENDER_LOCK:
            subprocess.run([office, '-env:UserInstallation=' + (Path(tmp) / 'profile').as_uri(),
                            '--headless', '--convert-to', 'pdf', '--outdir', tmp, str(source)],
                           capture_output=True, timeout=150, check=True)
        subprocess.run([ppm, '-png', '-singlefile', '-scale-to', '1550', str(source.with_suffix('.pdf')),
                        str(source.with_suffix(''))], capture_output=True, timeout=60, check=True)
        return source.with_suffix('.png').read_bytes()


def new_session(data, filename):
    deck = Deck(data, filename)
    sid = secrets.token_urlsafe(18)
    directory = TEMP / sid
    directory.mkdir()
    session = dict(deck=deck, directory=directory, created=time.time(), renderStatus='queued', renderMessage='Preparing slide previews…')
    with LOCK:
        # Bound retained uploads without invalidating other active browser tabs silently.
        expired = [k for k, v in SESSIONS.items() if time.time() - v['created'] > 8 * 3600]
        for k in expired:
            del SESSIONS[k]
        if sum(len(s['deck'].data) for s in SESSIONS.values()) + len(data) > 600 * 1024 * 1024:
            raise ValueError('Restart the app to clear earlier uploads before opening another large deck.')
        SESSIONS[sid] = session
    threading.Thread(target=render_slides, args=(session,), daemon=True).start()
    return dict(id=sid, **deck.info(), renderStatus=session['renderStatus'], renderMessage=session['renderMessage'])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        if args and str(args[1] if len(args) > 1 else '').startswith('5'):
            super().log_message(fmt, *args)

    def send(self, data, content_type='application/json', status=200, filename=None):
        if isinstance(data, (dict, list)):
            data = json.dumps(data, ensure_ascii=False).encode()
        if isinstance(data, str):
            data = data.encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        if filename:
            self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + urllib.parse.quote(filename))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def local_request(self, mutation=False):
        host = self.headers.get('Host', '')
        allowed = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
        if host not in allowed:
            self.send({'error': 'Local connections only.'}, status=403)
            return False
        origin = self.headers.get('Origin')
        if origin and origin not in {'http://' + h for h in allowed}:
            self.send({'error': 'Use the local app tab.'}, status=403)
            return False
        if mutation and self.headers.get('X-Slide-Sections') != '1':
            self.send({'error': 'Use the local app to submit this request.'}, status=403)
            return False
        return True

    def do_GET(self):
        if not self.local_request():
            return
        path = urllib.parse.urlparse(self.path).path
        static = {'/': ('index.html', 'text/html; charset=utf-8'),
                  '/studio.css': ('studio.css', 'text/css; charset=utf-8'),
                  '/studio.js': ('studio.js', 'text/javascript; charset=utf-8'),
                  '/canvas.js': ('canvas.js', 'text/javascript; charset=utf-8'),
                  '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
                  '/section-model.js': ('section-model.js', 'text/javascript; charset=utf-8'),
                  '/style.css': ('style.css', 'text/css; charset=utf-8')}
        if path in static:
            filename, kind = static[path]
            return self.send((ROOT / 'static' / filename).read_bytes(), kind)
        if path == '/api/health':
            return self.send({'ok': True})
        if path == '/api/demo-file':
            return self.send(example(), 'application/vnd.openxmlformats-officedocument.presentationml.presentation', filename='sample-deck.pptx')
        image = re.fullmatch(r'/api/image/([A-Za-z0-9_-]+)/(\d+)/(\d+)', path)
        if image:
            session = SESSIONS.get(image[1])
            if session and 1 <= int(image[2]) <= len(session['deck'].slides):
                data, mime = image_for(session['deck'], int(image[2]), int(image[3]))
                if data:
                    return self.send(data, mime)
            return self.send({'error': 'Picture unavailable.'}, status=404)
        match = re.fullmatch(r'/api/deck/([A-Za-z0-9_-]+)/(status|thumb/(\d+))', path)
        if match:
            with LOCK:
                session = SESSIONS.get(match[1])
            if not session:
                return self.send({'error': 'This session expired. Open the presentation again.'}, status=404)
            if match[2] == 'status':
                return self.send({k: session[k] for k in ('renderStatus', 'renderMessage')})
            thumb = session['directory'] / f'thumb-{int(match[3])}.jpg'
            if thumb.is_file():
                return self.send(thumb.read_bytes(), 'image/jpeg')
        self.send({'error': 'Not found.'}, status=404)

    def do_POST(self):
        if not self.local_request(mutation=True):
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 0 or length > MAX_UPLOAD:
                return self.send({'error': 'Choose a presentation smaller than 150 MB.'}, status=413)
            data = self.rfile.read(length)
            path = urllib.parse.urlparse(self.path).path
            if path == '/api/upload':
                name = Path(urllib.parse.unquote(self.headers.get('X-Filename', 'presentation.pptx'))).name
                if not name.lower().endswith('.pptx'):
                    raise ValueError('Choose a PowerPoint .pptx file.')
                return self.send(new_session(data, name))
            if path == '/api/demo':
                return self.send(new_session(example(), 'sample-deck.pptx'))
            payload = json.loads(data)
            with LOCK:
                session = SESSIONS.get(payload.get('id'))
            if not session:
                return self.send({'error': 'This session expired. Open the presentation again.'}, status=404)
            deck = session['deck']
            if path == '/api/slide':
                return self.send(inspect_slide(deck, payload.get('current')))
            if path == '/api/validate-edits':
                apply_workspace(deck, payload['workspace'])
                return self.send({'ok': True})
            if path == '/api/proof':
                raw = proof_copy(deck, payload['config'], payload['current'], payload.get('step'))
                return self.send(render_proof(raw), 'image/png')
            if path == '/api/export':
                result = export_project(deck, payload['config'])
                name = Path(deck.filename).stem + '-edited.pptx'
                return self.send(result, 'application/vnd.openxmlformats-officedocument.presentationml.presentation', filename=name)
            config = validate_config(payload.get('config'), len(deck.slides), deck.width, deck.height)
            if path == '/api/preview':
                validate_layouts(config, deck.width, deck.height, deck.footer_assets)
                current = payload.get('current', 1)
                if type(current) is not int or not 1 <= current <= len(deck.slides):
                    raise ValueError('Choose a slide in this deck.')
                assets = deck.footer_assets[current-1]
                return self.send(dict(config=config, svg=preview_svg(config, deck.width, deck.height, current, assets=assets),
                                      footer=preview_svg(config, deck.width, deck.height, current, crop=True, assets=assets)))
            return self.send({'error': 'Not found.'}, status=404)
        except (ValueError, KeyError, TypeError) as exc:
            return self.send({'error': str(exc)}, status=400)
        except Exception:
            return self.send({'error': 'This presentation could not be processed. Try saving a fresh .pptx copy in PowerPoint.'}, status=400)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--ready-file', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--parent-pid', type=int, help=argparse.SUPPRESS)
    parser.add_argument('--input', type=Path, help='CLI: source PPTX')
    parser.add_argument('--project', type=Path, help='CLI: editing project JSON saved in the interface')
    parser.add_argument('--inspect', type=int, metavar='SLIDE', help='CLI: print a slide’s objects, builds and file fingerprint as JSON')
    parser.add_argument('--output', type=Path, help='CLI: new PPTX output path')
    args = parser.parse_args()
    if args.inspect is not None:
        if not args.input:
            parser.error('--inspect requires --input')
        deck = Deck(args.input.read_bytes(), args.input.name)
        print(json.dumps(dict(fingerprint=deck.info()['fingerprint'], width=deck.width, height=deck.height,
                              slideCount=len(deck.slides), **inspect_slide(deck, args.inspect)), ensure_ascii=False, indent=2))
        return
    if any((args.input, args.project, args.output)):
        if not all((args.input, args.project, args.output)):
            parser.error('CLI mode needs --input, --project, and --output.')
        if args.input.resolve() == args.output.resolve():
            parser.error('Choose a new output path to preserve the source presentation.')
        if args.output.exists():
            parser.error('The output already exists. Choose a new output path.')
        deck = Deck(args.input.read_bytes(), args.input.name)
        project = json.loads(args.project.read_text())
        if 'slideCount' in project and project['slideCount'] != len(deck.slides):
            parser.error('The project slide count does not match the presentation.')
        data = export_project(deck, project)
        with args.output.open('xb') as f:
            f.write(data)
        print(f'Saved {args.output}')
        return
    server = None
    for port in range(args.port, args.port + 15):
        try:
            server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
            break
        except OSError as exc:
            if exc.errno == errno.EADDRINUSE:
                continue
            parser.error(f'Could not start the local server: {exc}')
    if server is None:
        parser.error('No free local port was found. Try --port 9000.')
    url = f'http://127.0.0.1:{server.server_port}'
    if args.ready_file:
        args.ready_file.write_text(json.dumps({'url': url}))
    if args.parent_pid:
        def watch_parent():
            while True:
                time.sleep(2)
                try:
                    os.kill(args.parent_pid, 0)
                except ProcessLookupError:
                    os.kill(os.getpid(), signal.SIGINT)
                    return
        threading.Thread(target=watch_parent, daemon=True).start()
    print(f'\nSlide Sections is running at {url}\nKeep this window open. Press Control-C to stop.\n', flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if args.ready_file:
            args.ready_file.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
