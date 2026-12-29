import logging

from exceptions import ParserFindTagException


def get_response(session, url, timeout=10):
    logging.info('Запрос ресурса: %s', url)
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    if not response.content.strip():
        raise ValueError(f'Получен пустой ответ: {url}')
    response.encoding = 'utf-8'
    return response


def find_tag(soup, tag, attrs=None):
    searched_tag = soup.find(tag, attrs=(attrs or {}))
    if searched_tag is None:
        raise ParserFindTagException(f'Не найден обязательный тег: {tag} {attrs}')
    return searched_tag
