# Парсер PEP

Четыре режима собирают данные с сайтов Python и PEP. Задание — в [TASK.md](TASK.md).
Нужен Python 3.14.

```text
py -3.14 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
```

На Linux/macOS: `python3.14 -m venv venv`, затем `source venv/bin/activate`.
Команды выполняйте из папки проекта:

```text
python src/main.py whats-new
python src/main.py latest-versions --output pretty
python src/main.py download
python src/main.py pep --output file
python src/main.py pep --clear-cache
python offline_demo.py pep --output file
python -m pytest -q -m starter
python -m pytest -q
```

`--output pretty` выводит таблицу, 
`--output file` сохраняет CSV; 
без флага — обычный вывод.

Режим PEP показывает детали и сводку. В файловом режиме это `pep_details_*.csv` и `pep_*.csv`.
Результаты — в `src/results`, архив — в `src/downloads`, логи — в `src/logs/parser.log`.
`offline_demo.py` использует маленькие локальные данные вместо сайтов.
Тесты `starter` проверяют готовые части; весь набор должен пройти после выполнения задания.
