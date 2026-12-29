"""Проверить PEP и общий вывод по контракту задания, без живого сайта."""

import contextlib
import csv
import io
import logging
import sys

import pytest
import requests

import main as parser
from test_parser import Handler


DETAILS = [
    ('1', 'Правила подготовки PEP', 'Active'),
    ('8', 'Стиль кода: пробелы, «кавычки»', 'Active'),
    ('999', 'Учебный необычный документ', 'April Fool!'),
]


def run_pep(monkeypatch, output=None, clear=False):
    flags = [] if output is None else ['--output', output]
    if clear:
        flags.append('--clear-cache')
    monkeypatch.setattr(sys, 'argv', ['main.py', 'pep', *flags])
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        status = parser.main()
    return status, stdout.getvalue(), stderr.getvalue()


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as file:
        return list(csv.reader(file))


def test_pep_collects_unique_rows_and_card_status(pep_env):
    session, address, _ = pep_env
    rows = parser.pep(session)
    assert tuple(rows[0]) == ('Номер', 'Название', 'Статус')
    assert sorted(tuple(map(str, row)) for row in rows[1:]) == sorted(DETAILS)
    assert Handler.calls.count('/peps/pep-0008/') == 1
    assert not any('pep-0000' in url for url in Handler.calls)
    assert set(Handler.calls) == {'/peps/numerical/', '/peps/pep-0001/', '/peps/pep-0008/', '/peps/pep-0999/'}


def test_mismatch_and_unknown_code_are_logged_not_failed(pep_env, caplog):
    session, address, _ = pep_env
    with caplog.at_level(logging.INFO):
        rows = parser.pep(session)
    assert any(row[-1] == 'April Fool!' for row in rows[1:])
    text = caplog.text
    assert address + '/peps/pep-0008/' in text and 'Active' in text and 'Final' in text
    assert address + '/peps/pep-0999/' in text and 'Z' in text and 'April Fool!' in text


@pytest.mark.parametrize('output', [None, 'pretty', 'file'])
def test_pep_outputs_details_and_summary(pep_env, monkeypatch, output):
    _, _, base = pep_env
    status, stdout, stderr = run_pep(monkeypatch, output)
    assert status == 0 and '[INFO]' in stderr and '[ERROR]' not in stderr
    if output == 'file':
        details = list((base / 'results').glob('pep_details_*.csv'))
        summary = list((base / 'results').glob('pep_[0-9]*.csv'))
        assert len(details) == len(summary) == 1
        detail_rows = read_csv(details[0])
        assert detail_rows[0] == ['Номер', 'Название', 'Статус']
        assert sorted(map(tuple, detail_rows[1:])) == sorted(DETAILS)
        summary_rows = read_csv(summary[0])
        assert summary_rows[0] == ['Статус', 'Количество']
        assert summary_rows[-1] == ['Total', '3']
        assert {s: int(n) for s, n in summary_rows[1:-1]} == {'Active': 2, 'April Fool!': 1}
        assert str(details[0]) in stdout and str(summary[0]) in stdout
    else:
        assert all(value in stdout for row in DETAILS for value in row)
        assert 'Total' in stdout and 'Количество' in stdout and 'Статус' in stdout
        assert not (base / 'results').exists()


@pytest.mark.parametrize('body', [
    b'', b' \n\t', b'<html><h1>Other page</h1></html>',
    b'<section id="numerical-index"><table class="pep-zero-table"><tbody></tbody></table></section>',
])
def test_empty_or_changed_index_has_no_output(pep_env, monkeypatch, body):
    _, _, base = pep_env
    Handler.responses['/peps/numerical/'] = (200, body)
    status, stdout, stderr = run_pep(monkeypatch, 'file', clear=True)
    assert status == 1 and not stdout and '[ERROR]' in stderr
    assert not (base / 'results').exists()


@pytest.mark.parametrize('body', [
    b'<section id="pep-content"><dl class="field-list"><dt>Title:</dt><dd>Other</dd></dl></section>',
    b'<section id="pep-content"><dl class="field-list"><dt>Status<span>:</span></dt><dd> </dd></dl></section>',
    b'<section id="pep-content"><dl class="field-list"><dt>Status:</dt></dl></section>',
    b'<section id="pep-content"><dl class="field-list"><dt>Status:</dt><dt>Author:</dt><dd>Other author</dd></dl></section>',
])
def test_empty_or_missing_card_status_is_failure(pep_env, monkeypatch, body):
    _, _, base = pep_env
    Handler.responses['/peps/pep-0008/'] = (200, body)
    status, stdout, stderr = run_pep(monkeypatch, 'file')
    assert status == 1 and not stdout and '[ERROR]' in stderr
    assert not (base / 'results').exists()


def test_second_card_http_failure_is_not_partial_success(pep_env, monkeypatch):
    _, _, base = pep_env
    Handler.responses['/peps/pep-0008/'] = (503, b'<h1>Unavailable</h1>')
    status, stdout, stderr = run_pep(monkeypatch, 'file')
    assert status == 1 and not stdout and '[ERROR]' in stderr
    assert not (base / 'results').exists()
    log = (base / 'logs/parser.log').read_text(encoding='utf-8')
    assert '503' in log and log.count('[ERROR]') == 1


@pytest.mark.parametrize('replacement', [
    (b'>999</a>', b'>unknown</a>'),
    ('Учебный необычный документ'.encode('utf-8'), b'  '),
    (b'href="../pep-0999/"', b'href=""'),
])
def test_missing_required_index_fields_fail(pep_env, monkeypatch, replacement):
    _, _, base = pep_env
    original = Handler.responses['/peps/numerical/'][1]
    Handler.responses['/peps/numerical/'] = (200, original.replace(*replacement))
    status, stdout, _ = run_pep(monkeypatch, 'file')
    assert status == 1 and not stdout and not (base / 'results').exists()


def test_no_peps_after_filter_is_failure(pep_env, monkeypatch):
    _, _, base = pep_env
    Handler.responses['/peps/numerical/'] = (200, b'<section id="numerical-index"><table class="pep-zero-table"><tbody><tr><td>IA</td><td>0</td><td>Index</td></tr></tbody></table></section>')
    status, stdout, _ = run_pep(monkeypatch, 'file')
    assert status == 1 and not stdout and not (base / 'results').exists()


def test_repeat_run_and_clear_cache(pep_env, monkeypatch):
    _, _, base = pep_env
    assert run_pep(monkeypatch)[0] == 0
    calls = len(Handler.calls)
    assert run_pep(monkeypatch)[0] == 0
    assert len(Handler.calls) == calls
    assert run_pep(monkeypatch, clear=True)[0] == 0
    assert len(Handler.calls) == 2 * calls


def test_timeout_reaches_common_error_handler(pep_env, monkeypatch):
    _, _, base = pep_env
    from requests_cache import CachedSession
    def timeout(self, url, **kwargs):
        raise requests.Timeout('Учебный тайм-аут')
    monkeypatch.setattr(CachedSession, 'get', timeout)
    status, stdout, stderr = run_pep(monkeypatch, 'file')
    assert status == 1 and not stdout and '[ERROR]' in stderr
    assert not (base / 'results').exists()


def test_csv_save_failure_uses_common_error_handler(pep_env, monkeypatch):
    _, _, base = pep_env
    (base / 'results').write_text('Это файл вместо каталога', encoding='utf-8')
    status, stdout, stderr = run_pep(monkeypatch, 'file')
    assert status == 1 and not stdout and '[ERROR]' in stderr


@pytest.mark.starter
def test_cli_accepts_four_modes_without_prescribing_help():
    from configs import configure_argument_parser
    cli = configure_argument_parser(('whats-new', 'latest-versions', 'download', 'pep'))
    for mode in ('whats-new', 'latest-versions', 'download', 'pep'):
        args = cli.parse_args([mode, '-c', '-o', 'file'])
        assert args.mode == mode and args.clear_cache and args.output == 'file'


@pytest.mark.starter
def test_shared_output_supports_second_pep_filename(tmp_path, monkeypatch):
    from argparse import Namespace
    import outputs
    monkeypatch.setattr(outputs, 'BASE_DIR', tmp_path)
    rows = [('Номер', 'Название', 'Статус'), ('1', 'Учебный PEP', 'Active')]
    path = outputs.control_output(rows, Namespace(mode='pep', output='file'), filename_prefix='pep_details')
    assert path.name.startswith('pep_details_') and path.suffix == '.csv'
    assert read_csv(path) == [list(row) for row in rows]
