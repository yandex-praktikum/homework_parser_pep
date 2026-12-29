import logging
import re
from io import BytesIO
from urllib.parse import urljoin, urlsplit
from zipfile import is_zipfile

import requests_cache
from bs4 import BeautifulSoup
from requests import RequestException
from tqdm import tqdm

from configs import configure_argument_parser, configure_logging
from constants import (
    BASE_DIR, MAIN_DOC_URL, PEP_INDEX_URL, PYTHON_DOWNLOADS_URL,
)
from outputs import control_output
from exceptions import ParserFindTagException
from utils import find_tag, get_response


def whats_new(session):
    whats_new_url = urljoin(MAIN_DOC_URL, 'whatsnew/')
    response = get_response(session, whats_new_url, timeout=10)
    soup = BeautifulSoup(response.text, features='lxml')
    main_div = find_tag(soup, 'section', attrs={'id': 'what-s-new-in-python'})
    div_with_ul = find_tag(main_div, 'div', attrs={'class': 'toctree-wrapper'})
    sections_by_python = div_with_ul.find_all('li', class_='toctree-l1')
    if not sections_by_python:
        raise ValueError('Список статей пуст')
    index_url = response.url
    results = [('Ссылка на статью', 'Заголовок', 'Редактор, автор')]
    for section in tqdm(sections_by_python, desc='Статьи о нововведениях'):
        version_a_tag = find_tag(section, 'a')
        if not version_a_tag.get('href'):
            raise ValueError('В элементе списка нет ссылки')
        href = version_a_tag['href']
        # Changelog — журнал изменений.
        if href == 'changelog.html':
            continue
        version_link = urljoin(index_url, href)
        article_response = get_response(session, version_link, timeout=10)
        article_soup = BeautifulSoup(article_response.text, features='lxml')
        h1 = find_tag(article_soup, 'h1')
        title = h1.get_text(' ', strip=True).removesuffix('¶').strip()
        if not title:
            raise ValueError(f'Заголовок статьи пуст: {version_link}')
        metadata = article_soup.find('dl', class_='field-list')
        authors = []
        if metadata is not None:
            for field in metadata.find_all('dt'):
                label = field.get_text(' ', strip=True).rstrip(':').strip()
                if label in ('Author', 'Authors', 'Editor', 'Editors'):
                    value = field.find_next_sibling('dd')
                    if value is None or not value.get_text(strip=True):
                        raise ValueError(f'Поле автора пусто: {version_link}')
                    authors.append(value.get_text(' ', strip=True))
        author_text = '; '.join(authors) if authors else 'Автор не указан'
        results.append((version_link, title, author_text))
    if len(results) == 1:
        raise ValueError('Не собрано ни одной статьи')
    return results


def latest_versions(session):
    response = get_response(session, PYTHON_DOWNLOADS_URL, timeout=10)
    soup = BeautifulSoup(response.text, features='lxml')
    releases = find_tag(soup, 'ol', attrs={'class': 'list-row-container'})
    rows = releases.find_all('li', recursive=False)
    if not rows:
        raise ValueError('Список версий Python пуст')
    results = [('Ссылка на страницу версии', 'Версия', 'Статус')]
    for row in rows:
        version_tag = find_tag(row, 'span', attrs={'class': 'release-version'})
        status_tag = find_tag(row, 'span', attrs={'class': 'release-status'})
        download_tag = find_tag(row, 'span', attrs={'class': 'release-dl'})
        version_match = re.fullmatch(r'\d+\.\d+', version_tag.get_text(strip=True))
        if version_match is None:
            raise ValueError('Не распознан номер версии Python')
        version = version_match.group()
        status = status_tag.get_text(' ', strip=True)
        a_tag = find_tag(download_tag, 'a')
        if not status or a_tag is None or not a_tag.get('href'):
            raise ValueError('В строке версии нет статуса или ссылки')
        link = urljoin(response.url, a_tag['href'])
        results.append((link, version, status))
    return results


def download(session):
    downloads_url = urljoin(MAIN_DOC_URL, 'download.html')
    response = get_response(session, downloads_url, timeout=10)
    soup = BeautifulSoup(response.text, features='lxml')
    main_tag = find_tag(soup, 'div', attrs={'role': 'main'})
    table_tag = find_tag(main_tag, 'table', attrs={'class': 'docutils'})
    html_tag = find_tag(table_tag, 'a', attrs={'href': re.compile(r'.+docs-html\.zip$')})
    archive_url = urljoin(response.url, html_tag['href'])
    filename = urlsplit(archive_url).path.split('/')[-1]
    archive_response = get_response(session, archive_url, timeout=30)
    if not archive_response.content or not is_zipfile(BytesIO(archive_response.content)):
        raise ValueError('Вместо ZIP получен пустой или другой ответ')
    downloads_dir = BASE_DIR / 'downloads'
    downloads_dir.mkdir(exist_ok=True)
    archive_path = downloads_dir / filename
    with open(archive_path, 'wb') as file:
        file.write(archive_response.content)
    logging.info('Архив сохранён: %s', archive_path)
    return archive_path


def pep(session):
    # Допишите сбор данных
    raise ValueError('Реализуйте сбор PEP в src/main.py')


def summarize_peps(rows):
    # Допишите подсчёт, сохранив данные и порядок полей.
    raise ValueError('Реализуйте сводку PEP в src/main.py')


MODE_TO_FUNCTION = {
    'whats-new': whats_new,
    'latest-versions': latest_versions,
    'download': download,
    'pep': pep,
}


def main():
    arg_parser = configure_argument_parser(MODE_TO_FUNCTION.keys())
    args = arg_parser.parse_args()
    configure_logging()
    logging.info('Парсер запущен')
    logging.info('Аргументы командной строки: %s', args)
    try:
        with requests_cache.CachedSession(str(BASE_DIR / 'http_cache')) as session:
            if args.clear_cache:
                session.cache.clear()
            result = MODE_TO_FUNCTION[args.mode](session)
        if args.mode == 'download':
            result = [('Файл документации',), (str(result),)]
        if args.mode == 'pep':
            summary = summarize_peps(result)
            control_output(result, args, filename_prefix='pep_details')
            result = summary
        control_output(result, args)
    except (RequestException, ParserFindTagException, ValueError, OSError):
        logging.exception('Не удалось выполнить выбранный режим')
        return 1
    logging.info('Парсер успешно завершил работу')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
