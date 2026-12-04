# Review Studio

## Назначение
Экспертная проверка автоматически обнаруженных кандидатов с сопоставлением DEM, LSM,
геологических карт, OSM и других слоёв.

## Статусы
Pending; Accepted; Rejected; Uncertain. Дополнительный флаг `Needs Field Check`.

## Инструменты
Очередь кандидатов; фильтр по support/stability/length/rank; переход к следующему;
выбор/редактирование геометрии; Overlay/Swipe/Side-by-side; комментарии; горячие клавиши;
пакетное изменение статуса с подтверждением; история решений.

## Неизменность
Review не изменяет исходный результат Detection. Экспертная запись хранится отдельно и
ссылается на candidate_id и geometry_version.

## Интерпретационные ограничения
Accepted означает «принят как кандидат для дальнейшей работы», а не «геологически доказан».
Эксперт может указать альтернативное объяснение линейной формы и необходимые независимые
подтверждения.

## Detached review and training archive in Desktop

Select a published candidate layer, enter its GeoPackage FID, and record a
status, notes and field-check flag. Create an independent JSON snapshot or
open a previous snapshot and save the next immutable revision at a new path.
A snapshot remains bound to its original layer when the project reopens.
From the open project, select that snapshot, chip size and stride to export
the training ZIP. Publication is offline. The Worker reports progress and
acknowledges cancellation before its commit event. The generated JSON and
ZIP are external artifacts. Map-based editing, a visible candidate queue,
consensus and an in-project review catalog remain pending.
