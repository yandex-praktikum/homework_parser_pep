"""Запустить готовый парсер на небольших локальных учебных данных."""

from io import BytesIO
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from zipfile import ZipFile

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
import main as parser


FIXTURES = Path(__file__).resolve().parent / 'fixtures'
ROUTES = {
    '/docs/whatsnew/': 'whatsnew.html',
    '/docs/whatsnew/3.14.html': '3.14.html',
    '/docs/whatsnew/3.3.html': '3.3.html',
    '/docs/download.html': 'download.html',
    '/downloads/': 'versions.html',
    '/peps/numerical/': 'pep_index.html',
    '/peps/pep-0001/': 'pep1.html',
    '/peps/pep-0008/': 'pep8.html',
    '/peps/pep-0999/': 'pep999.html',
}


def archive_bytes():
    data = BytesIO()
    with ZipFile(data, 'w') as archive:
        archive.writestr('index.html', '<h1>Учебная документация</h1>'.encode('utf-8'))
    return data.getvalue()


class FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/docs/archives/training-docs-html.zip':
            body = archive_bytes()
            content_type = 'application/zip'
        elif self.path in ROUTES:
            body = (FIXTURES / ROUTES[self.path]).read_bytes()
            if self.path == '/docs/download.html':
                body = body.replace(b'python-3.14-docs-html.zip', b'training-docs-html.zip')
            content_type = 'text/html; charset=utf-8'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


if __name__ == '__main__':
    server = HTTPServer(('127.0.0.1', 0), FixtureHandler)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    address = f'http://127.0.0.1:{server.server_port}'
    parser.MAIN_DOC_URL = address + '/docs/'
    parser.PYTHON_DOWNLOADS_URL = address + '/downloads/'
    parser.PEP_INDEX_URL = address + '/peps/numerical/'
    try:
        raise SystemExit(parser.main())
    finally:
        server.shutdown()
        server.server_close()
        worker.join()
