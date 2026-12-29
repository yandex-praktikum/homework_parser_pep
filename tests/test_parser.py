"""Проверки сценариев на локальном HTTP-источнике."""

import contextlib
import io
import sys
from unittest.mock import patch
from zipfile import ZipFile

import pytest
import requests

import main as parser
from exceptions import ParserFindTagException
from offline_demo import FIXTURES, FixtureHandler


pytestmark = [pytest.mark.starter, pytest.mark.usefixtures('parser_env')]


class Handler(FixtureHandler):
    responses = {}
    calls = []

    def do_GET(self):
        self.calls.append(self.path)
        if self.path not in self.responses:
            super().do_GET()
            return
        status, body = self.responses[self.path]
        self.send_response(status)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_whats_new_metadata_and_missing_author(parser_env, parser_session):
    with contextlib.redirect_stderr(io.StringIO()):
        rows = parser.whats_new(parser_session)
    assert rows[0] == ('Ссылка на статью', 'Заголовок', 'Редактор, автор')
    rows = rows[1:]
    assert len(rows) == 2
    assert rows[0][2] == 'Учебный редактор'
    assert 'Release' not in rows[0][2]
    assert '¶' not in rows[0][1]
    assert 'PEP 405' not in rows[1][2]
    assert rows[0][0].startswith(parser_env)
    assert not any('changelog' in url for url in Handler.calls)


def test_versions_and_additional_row(parser_env, parser_session):
    data = (FIXTURES / 'versions.html').read_bytes()
    extra = b'<li><span class="release-version">3.99</span><span class="release-status">test</span><span class="release-dl"><a href="/downloads/test/">Download</a></span></li>'
    Handler.responses['/downloads/'] = (200, data.replace(b'</ol>', extra + b'</ol>'))
    rows = parser.latest_versions(parser_session)
    assert (parser_env + '/downloads/test/', '3.99', 'test') in rows
    assert all(url.startswith(parser_env) and version and status for url, version, status in rows[1:])


def test_download_bytes_and_file(parser_session, tmp_path):
    path = parser.download(parser_session)
    assert path.parent == tmp_path / 'downloads'
    with ZipFile(path) as archive:
        assert archive.namelist() == ['index.html']
        assert 'Учебная документация' in archive.read('index.html').decode('utf-8')


def test_whats_new_with_only_service_link_is_not_success(parser_session):
    body = b'<section id="what-s-new-in-python"><div class="toctree-wrapper"><li class="toctree-l1"><a href="changelog.html">Changelog</a></li></div></section>'
    Handler.responses['/docs/whatsnew/'] = (200, body)
    with contextlib.redirect_stderr(io.StringIO()), pytest.raises(ValueError):
        parser.whats_new(parser_session)
    assert not any('changelog' in url for url in Handler.calls)


def test_http_error_before_parsing(parser_session):
    Handler.responses['/downloads/'] = (503, b'<ol class="list-row-container"></ol>')
    with pytest.raises(requests.HTTPError):
        parser.latest_versions(parser_session)


@pytest.mark.parametrize('body', [
    b'', b'  ', b'<html><h1>Other page</h1></html>',
    b'<ol class="list-row-container"></ol>',
])
def test_empty_or_changed_markup(parser_session, body):
    Handler.responses['/downloads/'] = (200, body)
    with pytest.raises((ValueError, ParserFindTagException)):
        parser.latest_versions(parser_session)


@pytest.mark.parametrize('replacement', [
    (b'release-status', b'other'), (b'>3.14<', b'>unknown<'),
])
def test_missing_field_and_invalid_version(parser_session, replacement):
    original = (FIXTURES / 'versions.html').read_bytes()
    Handler.responses['/downloads/'] = (200, original.replace(*replacement))
    with pytest.raises((ValueError, ParserFindTagException)):
        parser.latest_versions(parser_session)


@pytest.mark.parametrize('body', [b'', b'<html>Service unavailable</html>'])
def test_download_rejects_html_and_empty_body(parser_session, tmp_path, body):
    Handler.responses['/docs/archives/training-docs-html.zip'] = (200, body)
    with pytest.raises(ValueError):
        parser.download(parser_session)
    assert not (tmp_path / 'downloads').exists()


def test_cache_source_and_clear(parser_env, parser_session):
    url = parser_env + '/downloads/'
    assert not parser_session.get(url, timeout=10).from_cache
    assert parser_session.get(url, timeout=10).from_cache
    parser_session.cache.clear()
    assert not parser_session.get(url, timeout=10).from_cache


def test_main_three_modes_and_clear_flag():
    for mode in ['whats-new', 'latest-versions', 'download']:
        with patch.object(sys, 'argv', ['main.py', mode]):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                parser.main()
    before = len(Handler.calls)
    for flags, expected_new_calls in [([], 0), (['--clear-cache'], 1)]:
        with patch.object(sys, 'argv', ['main.py', 'latest-versions', *flags]):
            with contextlib.redirect_stdout(io.StringIO()):
                parser.main()
        assert len(Handler.calls) - before == expected_new_calls
        before = len(Handler.calls)


@pytest.mark.parametrize(('args', 'code'), [(['-h'], 0), ([], 2), (['unknown'], 2)])
def test_cli_help_and_invalid_modes_do_not_request(monkeypatch, args, code):
    monkeypatch.setattr(sys, 'argv', ['main.py', *args])
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        with pytest.raises(SystemExit) as error:
            parser.main()
    assert error.value.code == code
    assert Handler.calls == []
