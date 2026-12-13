# Release Requirements

## Release gates
- все P0 acceptance tests пройдены;
- regression/security suite пройдена;
- benchmark отчёт приложен;
- воспроизводимая сборка с commit SHA и toolchain versions зафиксирована;
- чистая Windows установка проверена без системного Python и QGIS;
- приложение открывает `.lspx`, загружает DEM, выполняет минимальный pipeline и экспорт;
- Qt plugins, GDAL drivers, GDAL data, PROJ database/data и DLL проверены;
- пути с пробелами, Unicode и нестандартной директорией установки проверены;
- offline-first сценарии проверены;
- лицензии и notices подготовлены;
- user manual, release notes и known issues готовы;
- checksums и rollback plan опубликованы.

## Артефакты
Desktop Portable ZIP; Windows Installer; QGIS Plugin ZIP; Core Runtime package; user manual;
developer documentation; changelog; third-party notices; dependency/SBOM manifest; checksums.

## Обновление
Обновление не изменяет исходные DEM, экспертные наборы или результаты прошлых экспериментов.
Перед schema migration проверяется совместимость и возможность отката.

## Очная приёмка Windows 10 x64

Используйте чистую Windows 10 x64 без Python и QGIS. Запишите выпуск и номер
сборки Windows, полные SHA коммита и архивов, версию установщика и имя
тестового DEM. Проверьте SHA-256 Portable ZIP и Installer по опубликованным
контрольным суммам. Повторите базовый сценарий отдельно для Portable ZIP и
Installer на чистом снимке системы.

1. Отключите сеть и запустите `LineamentStudio.exe` обычным пользователем
   из пути с пробелами и кириллицей вне репозитория.
2. Создайте проект и импортируйте DEM с известными CRS и единицами.
   Проверьте режимы Copy и Reference, метаданные и карту. Выполните Hillshade,
   Slope и извлечение кандидатов. Проверьте маску и исходный CRS результатов,
   сохранение provenance и преобразование GeoJSON в WGS84.
3. Проверьте очередь из двух DEM и отмену до публикации. Подтвердите, что
   завершённые результаты сохранились, отменённый результат не появился,
   после закрытия приложения не осталось дочерних Worker.
4. Сохраните экспертное решение, закройте и повторно откройте проект.
   Проверьте связь снимка с результатом, запустите экспорт chips/masks и
   откройте созданные артефакты. Сохраните отчёт и откройте его офлайн.
5. На копии поддерживаемого старого проекта проверьте открытие без
   автоматического изменения формата, предложенную явную миграцию и
   повторное открытие. Сравните контрольные суммы DEM и уже опубликованных
   результатов. Для CCR-012 откройте проект 2.1/4 с сохранённым
   результатом 1.4.0 и сначала выполните detached GeoPackage-экспорт.
   Убедитесь, что файлы проекта не изменились. Подтвердите обновление
   до 2.2/5, сохраните результат 1.5.0 и повторно откройте проект.
   Проверьте оба результата на карте и экспорт нового результата в WGS84.
   На отдельной копии откройте обновлённый проект прежней сборкой:
   приложение должно отказать, а контрольные суммы файлов должны совпасть.
   Проверьте удаление программы с сохранением проекта.

Для отката закройте приложение, сохраните изменённый проект отдельной копией
и переустановите ранее проверенную сборку. Если версия проекта изменилась,
откройте в старой сборке проверенную резервную копию, сделанную до миграции.
Сохраните новый проект и оба снимка данных до проверки отката.

### Clean Windows 10 x64 acceptance

Record the Windows build, exact release commit, artifact checksums and test DEM.
Verify both the Portable ZIP and Installer in separate clean snapshots without
system Python or QGIS. Take the machine offline, use a Unicode path, and follow
the five project-to-export steps above. Attach the outputs, checksums and
observed outcomes. For CCR-012, exercise detached export on 2.1/4, explicit
upgrade to 2.2/5, cataloged full-raster output, reopen and WGS84 export.
Verify an older build rejects a copy of the migrated project with all
file hashes unchanged. A Windows CI runner and its artifacts are separate evidence.

For rollback, close the application, keep a separate copy of the current
project, and install the previously verified build. After a project format
migration, reopen the verified pre-migration backup in the earlier build.
