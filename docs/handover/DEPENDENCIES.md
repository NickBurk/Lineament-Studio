# Зависимости и права

[pyproject](../../pyproject.toml) и [uv.lock](../../uv.lock) определяют dev, [pin квалификации](../../packaging/windows-qualified-runtime.json) определяет Windows release inputs. CPython 3.11.18, OpenSSL 3.5.10, Rasterio 1.4.4 и Pyogrio 0.13.0. Проверены SHA-256 обеих приватных wheels по закреплённому SHA. Одноимённые wheels в корне приватного main имеют другие хеши. Не использовать их или автоматический выбор latest.

| Доступ | Зачем |
|---|---|
| Публичное чтение Git и пакетов | Исходники и первый uv sync. Для записи нужна отдельная роль на feature и PR |
| GitHub Actions read | Журналы, JUnit, проверки и скачивание доступных artifacts. Артефакты временные |
| NickBurk/Lineament-Studio-Dependencies Contents read | Точный checkout aee1c345263a53c9401edde43f03825cef1014ec. Каталог gis-wheels/windows-x64/openssl-3.5.10/candidate-50184394840. Для квалификации нужны обе wheels и три zip с inventory и notices |
| Private Actions read / запуск по назначению | Закрытый builder и его результаты. Публичный workflow не должен получать секрет для приватного checkout |
| Owner | Выдача минимального доступа через Settings приватного проекта, права на внешние данные, публикацию и лицензии. Не запрашивать токен в чате |

Хранить приватную копию вне публичного рабочего дерева. Не копировать её в архив передачи. GIS Runtime проверять обоими GDAL, PROJ и proj.db, драйверами растров и векторов, OpenCV, Qt, OpenSSL из конечной папки. Наличие wheels не доказывает совместимость DLL. Inno Setup 6.3+ в пределах major 6. Внешний QGIS нужен для приёмки адаптера. См. [лицензирование](../../10_DELIVERY/LICENSING.md). Синтетические fixtures в tests и scripts/qa_training_project.py. Разрешённый независимый региональный корпус с проверенными эталонами в передаче не подтверждён.
