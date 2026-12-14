# Lineament Studio — руководство пользователя / User guide

## Русский

### Установка и первый проект

1. Сверьте SHA-256 скачанного ZIP или установщика с опубликованной суммой.
   Для ZIP распакуйте всю папку и запустите `LineamentStudio.exe`. Храните
   проекты и исходные ЦМР отдельно от каталога программы.
2. Выберите **Новый проект** и укажите папку. Через **Импорт DEM** добавьте
   GeoTIFF. При копировании проект хранит копию ЦМР. При импорте по ссылке
   оставьте исходный файл доступным по прежнему пути. Сверьте CRS, единицы
   высоты и NoData в свойствах слоя.
3. Выберите ЦМР, затем **Отмывка рельефа** или **Уклон** и нажмите
   **Запустить алгоритм**. Дождитесь окончания сохранения. Чтобы проверить
   результат, закройте приложение, запустите его снова и выберите
   `project.lspx` через **Открыть проект**.

### Линии, разметка и экспорт

1. Для проекционной ЦМР выберите **Canny/Hough для всей ЦМР**. Для публикации
   результата в старом проекте сначала закройте проект и сделайте полную
   резервную копию его папки. Затем откройте исходный проект, выберите
   **Обновить формат проекта** и проверьте путь резервной копии в сообщении.
   Обновление выполняется по одному шагу до формата 2.2. Команда
   **Экспорт линеаментов всей ЦМР** сохраняет отдельный GeoPackage, если
   нужно сохранить старый формат проекта.
2. Выберите слой кандидатов и щёлкните по линии с Shift. Нажмите
   **Сохранить экспертное решение**, укажите статус и сохраните снимок.
   Храните снимки вместе с резервной копией проекта. Для подготовки данных
   выберите **Экспорт обучающего набора**, укажите снимок, размер и шаг
   чипов. При повторном открытии используйте тот же проект и соответствующий
   снимок.
3. Выберите **Экспорт GeoJSON** для обмена в WGS 84, **Экспорт научного
   отчёта** для HTML или PDF. Для метрических измерений используйте
   проекционный GeoPackage. Кандидатные линии требуют экспертной проверки.
   Запрос OSM онлайн требует доступа к сети.

## English

### Install and create a project

1. Compare the downloaded ZIP or installer SHA-256 with the published
   checksum. Extract the entire ZIP before running
   `LineamentStudio.exe --lang en`. Keep projects and source DEMs outside
   the program folder.
2. Choose **New project**, then **Import DEM** to add a GeoTIFF. Copy stores
   a separate DEM in the project folder. Reference depends on the original
   file remaining accessible. Check CRS, elevation units and NoData in the
   layer properties.
3. Select the DEM and run **Hillshade** or **Slope** with **Run algorithm**.
   Wait for saving to finish. Close and restart the app, then use
   **Open project** and select `project.lspx` to verify the result.

### Detect, review and export

1. Select **Whole-DEM Canny/Hough** for a projected DEM. To save the result
   in an older project, close the project and back up the entire project
   folder. Reopen it and use **Upgrade project format** one step at a time
   until version 2.2. Verify the backup path the app reports. Use
   **Export whole-DEM lineaments** to create a detached GeoPackage while
   keeping the older project format.
2. Select the candidate layer, Shift-click a line, then use
   **Save expert decision**. Keep the saved snapshot with your project
   backup. Use **Export training dataset**, select the snapshot and enter
   the chip size and stride. Reopen the corresponding project and snapshot
   when you resume reviewing.
3. Use **Export GeoJSON** for WGS 84 exchange or **Export scientific report**
   for HTML or PDF. Use the projected GeoPackage for metric analysis.
   Candidate lines require expert verification. Online OSM queries need
   network access.

## Восстановление / Recovery

Закройте приложение и восстановите полную копию проекта в отдельную папку.
Откройте её в версии программы, в которой копия была создана. Храните копии
внешних ЦМР и снимков отдельно от каталога установки.

Close the app and restore the entire project backup into a separate folder.
Open it with the version that created the backup. Keep copies of external
DEMs and review snapshots outside the installation folder.
