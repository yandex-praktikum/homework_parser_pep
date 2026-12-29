"""Проверить ожидаемые сбои, корректное завершение и сохранение логов."""

import contextlib
import io
import logging
import sys
from logging.handlers import RotatingFileHandler
from unittest.mock import Mock, patch

import pytest
import requests
from bs4 import BeautifulSoup

import configs
import main as parser
from exceptions import ParserFindTagException
from test_parser import Handler
from utils import find_tag, get_response


pytestmark = [pytest.mark.starter, pytest.mark.usefixtures('parser_env')]


def run_main(mode='latest-versions', output='file'):
    stdout, stderr = io.StringIO(), io.StringIO()
    argv = ['main.py', mode, '--clear-cache', '--output', output]
    with patch.object(sys, 'argv', argv), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        status = parser.main()
    for handler in logging.getLogger().handlers:
        handler.flush()
    return status, stdout.getvalue(), stderr.getvalue()


def log(base):
    return (base / 'logs/parser.log').read_text(encoding='utf-8')


def test_http_failure_is_logged_once_and_has_no_result(tmp_path):
    Handler.responses['/downloads/'] = (503, b'<h1>Unavailable</h1>')
    status, stdout, stderr = run_main()
    assert status == 1
    assert stdout == ''
    assert log(tmp_path).count('[ERROR]') == 1
    assert 'Traceback' in log(tmp_path)
    assert '503' in log(tmp_path)
    assert '[ERROR]' in stderr
    assert not (tmp_path / 'results').exists()


def test_empty_and_changed_html_do_not_save_false_csv(tmp_path):
    previous_errors = 0
    for body in (b'', b' \n\t', b'<html><h1>Other page</h1></html>'):
        Handler.responses['/downloads/'] = (200, body)
        status, stdout, _ = run_main()
        assert status == 1
        assert stdout == ''
        assert not (tmp_path / 'results').exists()
        current = log(tmp_path).count('[ERROR]')
        assert current - previous_errors == 1
        previous_errors = current


def test_failed_download_does_not_output_none_or_write_archive(tmp_path):
    Handler.responses['/docs/archives/training-docs-html.zip'] = (200, b'<html>Error instead of archive</html>')
    status, stdout, _ = run_main(mode='download')
    assert status == 1
    assert stdout == ''
    assert not (tmp_path / 'downloads').exists()
    assert not (tmp_path / 'results').exists()
    assert log(tmp_path).count('[ERROR]') == 1


def test_file_error_is_logged_without_successful_output(tmp_path):
    (tmp_path / 'results').write_text('Каталог занят файлом', encoding='utf-8')
    status, stdout, _ = run_main()
    assert status == 1
    assert stdout == ''
    assert log(tmp_path).count('[ERROR]') == 1
    assert (tmp_path / 'results').is_file()


def test_helper_keeps_timeout_status_and_bytes():
    response = requests.Response()
    response.status_code = 200
    response._content = b'PK\x03\x04binary'
    session = Mock()
    session.get.return_value = response
    with contextlib.redirect_stderr(io.StringIO()):
        assert get_response(session, 'https://example.test/archive', timeout=30) is response
    assert session.get.call_args.kwargs['timeout'] > 0
    assert response.content == b'PK\x03\x04binary'
    response.status_code = 503
    with contextlib.redirect_stderr(io.StringIO()), pytest.raises(requests.HTTPError):
        get_response(session, 'https://example.test/archive')
    session.get.side_effect = requests.Timeout('Учебный таймаут')
    with contextlib.redirect_stderr(io.StringIO()), pytest.raises(requests.Timeout):
        get_response(session, 'https://example.test/archive')


def test_required_tag_and_optional_metadata_are_different():
    soup = BeautifulSoup('<section><h1>Заголовок</h1></section>', features='lxml')
    assert find_tag(soup, 'h1').get_text() == 'Заголовок'
    assert soup.find('dl', class_='field-list') is None
    with pytest.raises(ParserFindTagException):
        find_tag(soup, 'ol', attrs={'class': 'list-row-container'})


def test_repeated_logging_config_utf8_level_and_stream(tmp_path):
    stream = io.StringIO()
    with contextlib.redirect_stderr(stream):
        configs.configure_logging()
        configs.configure_logging()
        logging.debug('Не должно появиться')
        logging.info('Русское сообщение для проверки')
    assert log(tmp_path).count('Русское сообщение для проверки') == 1
    assert 'Не должно появиться' not in log(tmp_path)
    assert 'Русское сообщение для проверки' in stream.getvalue()
    assert len(logging.getLogger().handlers) == 2


def test_rotation_keeps_five_backups_and_current_file(tmp_path):
    with contextlib.redirect_stderr(io.StringIO()):
        configs.configure_logging()
        handler = next(h for h in logging.getLogger().handlers if isinstance(h, RotatingFileHandler))
        assert handler.backupCount == 5
        assert handler.maxBytes == 10 ** 6
        # Уменьшаем порог только в тесте, чтобы не записывать мегабайты.
        handler.maxBytes = 90
        for number in range(12):
            logging.info('Запись для ротации %s: %s', number, 'данные' * 20)
        handler.flush()
    names = {p.name for p in (tmp_path / 'logs').iterdir()}
    assert names == {'parser.log'} | {f'parser.log.{number}' for number in range(1, 6)}
