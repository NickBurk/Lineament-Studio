# Windows x64 · только внутреннее испытание

[Закрытый черновик с четырьмя вложениями](https://github.com/NickBurk/Lineament-Studio-Dependencies/releases/edit/503372954) · [Windows-квалификация](https://github.com/NickBurk/Lineament-Studio-Dependencies/actions/runs/52669547328) · [точный Core](https://github.com/NickBurk/Lineament-Studio/actions/runs/52669516221) · [JUnit](https://github.com/NickBurk/Lineament-Studio/actions/runs/52768456306). На дату передачи API подтвердил флаг draft и дайджесты. Приложение `57a340848ebbebdde7f407b383a1a4e01ca421fe`, сборщик `836b104c54210223d42373cde5b71d2b3576ee37`. Маркировка development. Дополнения #120–122 не включены.

| Вложение | SHA-256 |
|---|---|
| LineamentStudio-Windows-x64-development-57a340848ebb.zip | `2a1ad3a83cb7a07a767ba8bac829eda320f185090439a10a5114440a9df0463c` |
| LineamentStudio-Windows-x64-Setup-development.exe | `27c93d1c99aefae9c89890dd5f97596c586d8408293308a99ebc2833e62c27b8` |
| QA-57a340848ebb.zip | `5e686ed5b25e5158bbffced3ed9c1ed7da44ec578b444d9cca6689c1863a9a1f` |
| SHA256SUMS.txt | `b9b5cdd452ed4f54ae6d0f5786b174f97b4f600610127b7907b70397b41534db` |

Войти через GitHub с доступом к черновикам. Не нажимать Publish. Проверить файлы командой `Get-FileHash -Algorithm SHA256 .\имя`. Распаковать весь Portable в новую папку и запустить LineamentStudio.exe или отдельно установить Setup. В QA есть CHECK_RU.txt и две тестовые ЦМР. Использовать доверенные копии. [Русское руководство](../../10_DELIVERY/USER_GUIDE_RU.md).

В квалификации проверены скачанные пакеты, кириллица, 46 сохранённых файлов после удаления, рабочие сценарии двух EXE и отдельная связка исходного Qt с упакованным Worker. [Проверка Slope](https://github.com/NickBurk/Lineament-Studio-Dependencies/actions/runs/52770028451) на аналитической плоскости 20k дала 185,812 с, измеренный пик Worker 289148928 Б и максимальную ошибку угла 3,789×10⁻⁷°. Это не измерение всей системы и не региональная валидация.

## Блокеры RC и Stable

- [LS-AUD-006/007/008](../security/RELIABILITY_SECURITY_REMEDIATION_PLAN.md), модель угроз и recovery, уязвимости и лицензии нативных библиотек, OQ-12. Исключение драйверов GDAL не закрывает аудит. Подтвердить фактические версии и применимость advisories к GDAL, libpng, TIFF, curl, XML, SQLite и остальным библиотекам. Нужны проверенные notices и SBOM конечного пакета.
- Принятый [pin](../../packaging/windows-qualified-runtime.json) использует закрытый checkout `aee1c345263a53c9401edde43f03825cef1014ec`, candidate-50184394840. В Rasterio остаётся libpng 1.6.46. Не распространять пакет и не открывать непроверенные данные.
- Кандидат 1.6.59 хранится в закрытой ветке qa/gis-png-52666726703, SHA `5b6bdcb2b94a160561b919ed29da0655de7d685f`, под gis-wheels/windows-x64/openssl-3.5.10/candidate-52666726703. [Совместимость](https://github.com/NickBurk/Lineament-Studio-Dependencies/actions/runs/52666726703) на старом приложении, 54 + 2 проверки. [Ревью](https://github.com/NickBurk/Lineament-Studio-Dependencies/commit/5b6bdcb2b94a160561b919ed29da0655de7d685f#commitcomment-217920039) только на сохранение. У [черновика привязки](PROJECT_STATE.md) ранее 19 локальных проверок и 85 записей notices. Нужны PR, ревью, CI и квалификация с синхронными изменениями pins в закрытом сборщике. Не публиковать wheels.
- Не завершены [FR/NFR](REQUIREMENTS_TRACEABILITY.md), научные эталоны и аппаратные испытания. Прежнее ограничение квоты Artifacts не является разрешением на удаление. Сохранять важные доказательства отдельно.

## Проверка на физической машине владельца

Чистая Windows 10 x64, 16 ГБ, встроенная графика, без Python и QGIS, сеть отключена. Отдельно пройти Portable и Setup на копиях данных. Создать проект на кириллице, импортировать DEM по ссылке и копией, проверить CRS, единицы, маски, Hillshade и Slope. Запустить детекцию с разными параметрами, фильтрацию, Ensemble, LSM, статистику. Проверить карту, остановку до commit, принятие и отклонение линий, сохранение, выход, повторное открытие, GeoPackage, GeoJSON и отчёт. Проверить локальный OSM, Dataset, ML, Batch, миграцию с резервной копией. Сверить хеши пользовательских файлов после удаления. Отдельно испытать Windows 11 и чистое окружение QGIS. Протокол с точным SHA нужен до приёмки.
