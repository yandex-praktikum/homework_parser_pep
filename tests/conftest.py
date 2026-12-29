"""Изолировать источники и файлы: тесты не обращаются к внешним сайтам."""

import logging
import threading
from http.server import HTTPServer
from pathlib import Path

import pytest
import requests_cache

import configs
import main as parser
import outputs
from test_parser import Handler


@pytest.fixture(scope='module')
def http_source():
    server = HTTPServer(('127.0.0.1', 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


@pytest.fixture
def parser_env(http_source, tmp_path, monkeypatch):
    monkeypatch.setattr(Handler, 'responses', {})
    monkeypatch.setattr(Handler, 'calls', [])
    monkeypatch.setattr(parser, 'MAIN_DOC_URL', http_source + '/docs/')
    monkeypatch.setattr(parser, 'PYTHON_DOWNLOADS_URL', http_source + '/downloads/')
    for module in (parser, configs, outputs):
        monkeypatch.setattr(module, 'BASE_DIR', tmp_path)
    try:
        yield http_source
    finally:
        for handler in logging.getLogger().handlers[:]:
            logging.getLogger().removeHandler(handler)
            handler.close()


@pytest.fixture
def parser_session(parser_env, tmp_path):
    with requests_cache.CachedSession(str(tmp_path / 'test_cache')) as session:
        yield session


@pytest.fixture
def pep_env(tmp_path, monkeypatch):
    fixtures = Path(__file__).resolve().parents[1] / 'fixtures'
    Handler.calls = []
    Handler.responses = {
        '/peps/numerical/': (200, (fixtures / 'pep_index.html').read_bytes()),
        '/peps/pep-0001/': (200, (fixtures / 'pep1.html').read_bytes()),
        '/peps/pep-0008/': (200, (fixtures / 'pep8.html').read_bytes()),
        '/peps/pep-0999/': (200, (fixtures / 'pep999.html').read_bytes()),
    }
    server = HTTPServer(('127.0.0.1', 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    address = f'http://127.0.0.1:{server.server_port}'
    monkeypatch.setattr(parser, 'PEP_INDEX_URL', address + '/peps/numerical/')
    for module in (parser, configs, outputs):
        monkeypatch.setattr(module, 'BASE_DIR', tmp_path)
    with requests_cache.CachedSession(backend='memory') as session:
        try:
            yield session, address, tmp_path
        finally:
            for handler in logging.getLogger().handlers[:]:
                logging.getLogger().removeHandler(handler)
                handler.close()
            server.shutdown()
            server.server_close()
            worker.join()
