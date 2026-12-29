from pathlib import Path

MAIN_DOC_URL = 'https://docs.python.org/3.14/'
PYTHON_DOWNLOADS_URL = 'https://www.python.org/downloads/'
BASE_DIR = Path(__file__).resolve().parent
DATETIME_FORMAT = '%Y-%m-%d_%H-%M-%S_%f'

PEP_URL = 'https://peps.python.org/'
PEP_INDEX_URL = 'https://peps.python.org/numerical/'
EXPECTED_STATUS = {
    'A': ('Active', 'Accepted'),
    'D': ('Deferred',),
    'F': ('Final',),
    'P': ('Provisional',),
    'R': ('Rejected',),
    'S': ('Superseded',),
    'W': ('Withdrawn',),
    '': ('Draft', 'Active'),
}
