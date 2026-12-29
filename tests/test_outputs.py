"""Проверить вывод и файлы, включая полный запуск с локальным источником."""

import contextlib
import csv
import io
import re
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

import pytest

import main as parser
import outputs


pytestmark = [pytest.mark.starter, pytest.mark.usefixtures('parser_env')]


@pytest.fixture
def output_rows():
    return [
        ('Заголовок', 'Редактор'),
        ('Полезное, новое', 'Редактор «Практикума»'),
        ('Текст с "кавычками"', 'Иван\nПетров'),
        ('', 'Пустое первое поле'),
    ]


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as file:
        return list(csv.reader(file))


def test_csv_roundtrip_preserves_special_values_and_order(tmp_path, output_rows):
    original = deepcopy(output_rows)
    with contextlib.redirect_stdout(io.StringIO()):
        path = outputs.control_output(output_rows, SimpleNamespace(mode='whats-new', output='file'))
    assert path.parent == tmp_path / 'results'
    assert re.search(r'^whats-new_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}_\d{6}\.csv$', path.name)
    assert read_csv(path) == [list(row) for row in original]
    assert output_rows == original
    assert b'""' in path.read_bytes()
    assert b'\r\r\n' not in path.read_bytes()
    assert path.read_bytes().count(b'\n') == len(output_rows) + 1


def test_two_files_in_existing_directory(output_rows):
    with contextlib.redirect_stdout(io.StringIO()):
        first = outputs.file_output(output_rows, SimpleNamespace(mode='whats-new'))
        second = outputs.file_output(output_rows, SimpleNamespace(mode='latest-versions'))
    assert first != second
    assert first.is_file() and second.is_file()
    assert read_csv(first) == read_csv(second)


@pytest.mark.parametrize('output', [None, 'pretty'])
def test_default_and_pretty_do_not_mutate_data_or_duplicate_header(tmp_path, output):
    rows = [('Название', 'Статус'), ('Учебный документ', 'Принят')]
    original = deepcopy(rows)
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        outputs.control_output(rows, SimpleNamespace(output=output))
    assert printed.getvalue().count('Название') == 1
    assert printed.getvalue().count('Учебный документ') == 1
    assert 'Принят' in printed.getvalue()
    assert rows == original
    assert not (tmp_path / 'results').exists()


@pytest.mark.parametrize('output', [None, 'pretty', 'file'])
def test_empty_results_do_not_create_file(tmp_path, output):
    with pytest.raises(ValueError):
        outputs.control_output([], SimpleNamespace(mode='whats-new', output=output))
    assert not (tmp_path / 'results').exists()


def test_file_location_is_independent_of_working_directory(tmp_path, monkeypatch, output_rows):
    working = tmp_path / 'other'
    working.mkdir()
    monkeypatch.chdir(working)
    with contextlib.redirect_stdout(io.StringIO()):
        path = outputs.file_output(output_rows, SimpleNamespace(mode='whats-new'))
    assert path.parent == tmp_path / 'results'
    assert not (working / 'results').exists()


@pytest.mark.parametrize('mode', ['whats-new', 'latest-versions', 'download'])
@pytest.mark.parametrize('output', [None, 'pretty', 'file'])
def test_all_modes_with_all_output_choices(tmp_path, monkeypatch, mode, output):
    args = ['main.py', mode] + (['--output', output] if output else [])
    monkeypatch.setattr(sys, 'argv', args)
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
        parser.main()
    assert printed.getvalue().strip()
    if output == 'file':
        files = list((tmp_path / 'results').glob(f'{mode}_*.csv'))
        assert len(files) == 1
        rows = read_csv(files[0])
        assert len(rows) > 1
        expected_fields = 1 if mode == 'download' else 3
        assert all(len(row) == expected_fields for row in rows)
        if mode == 'download':
            archive_path = Path(rows[1][0])
            assert archive_path.parent == tmp_path / 'downloads'
            with ZipFile(archive_path) as archive:
                assert archive.testzip() is None
        elif mode == 'whats-new':
            assert rows[1][2] == 'Учебный редактор'
            assert rows[2][2] == 'Автор не указан'


@pytest.mark.parametrize('flags', [['--output', 'other'], ['--output'], ['--pretty']])
def test_invalid_output_arguments_fail_before_network(monkeypatch, flags):
    with patch.object(parser.requests_cache, 'CachedSession') as session:
        monkeypatch.setattr(sys, 'argv', ['main.py', 'latest-versions', *flags])
        with contextlib.redirect_stderr(io.StringIO()), pytest.raises(SystemExit) as error:
            parser.main()
        assert error.value.code == 2
        session.assert_not_called()
