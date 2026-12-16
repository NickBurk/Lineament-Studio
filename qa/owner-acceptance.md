# Lineament Studio · Windows x64 · 2.2 → 2.3

Synthetic inputs generated with Beta.1 sources `12b5cf99f2a68cf01cb80596f4d582dc588ec213`. Catalog candidate `4b134919449a03a41f814508679efbaf7149b404`.
The sample contains no real geological interpretations. The forest archive is for checking provenance only.

## Проверка на Windows 10 или 11

1. Сохраните исходный ZIP. Распакуйте копию в новую доступную для записи папку с пробелами и кириллицей. Используйте отдельную папку для каждого варианта установки. Отключите сеть. Запишите версию Windows, объём памяти и commit из BUILD.json.
2. Запустите LineamentStudio.exe и откройте project/project.lspx. Проверьте DEM и существующий результат. Закройте приложение. Проект должен остаться в формате 2.2/5 до явного обновления.
3. Откройте копию повторно. Подтвердите обновление формата до 2.3/6. Проверьте наличие резервной копии в project/cache/migration-*. Сохраняйте весь исходный проект отдельно.
4. В каталоге артефактов зарегистрируйте snapshot.json. Проверьте семь ревизий. Зарегистрируйте forest.zip с исходным dataset.zip и проверьте привязку модели к ревизии 7. Выберите ревизию 6 для отдельного экспорта датасета. Записывайте результаты по новым путям.
5. Перезапустите приложение, проверьте слои, ревизии, модель и экспорт. Для отката закройте приложение и откройте свежую распакованную копию исходного ZIP в Beta.1. Не заменяйте отдельные файлы в обновлённом проекте.
6. Повторите на второй копии с Installer. Сохраните наблюдения и сообщения об ошибках. Не присылайте личные пути и пользовательские данные.

## English quick check

Keep the original ZIP. Extract a separate fresh copy for Portable and Installer. Work offline in a writable Unicode path with spaces. Record Windows version, RAM and BUILD.json commit. Open project/project.lspx, verify the DEM and previous result, close and confirm format 2.2/5. Reopen, explicitly upgrade to 2.3/6 and check the migration backup. Register snapshot.json in the project catalog, expect seven revisions. Register forest.zip with dataset.zip and verify revision 7. Export revision 6 separately. Restart and check the layers, history and model metadata. To roll back, close the app and open a fresh extraction of the original project in Beta.1. Keep the upgraded copy separate.
