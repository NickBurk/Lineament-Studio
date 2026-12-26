# Где искать

| Вопрос | Первичный путь |
|---|---|
| Требования, критерии, приоритеты | MASTER_TZ.md, 01_REQUIREMENTS/, 12_PROJECT_CONTROL/ |
| Архитектура и конфликты | 02_ARCHITECTURE/, docs/architecture/adr/, docs/parallel/ |
| Методы, хранение и наука | 03_ALGORITHMS/, 04_DATA/, 09_SCIENCE_AND_QA/, docs/science/ |
| UI, эксперты, ML, интеграции | 05_INTERFACE/, 06_EXPERT_REVIEW/, 07_AI_ML/, 08_INTEGRATIONS/ |
| Core | src/lineament_core/{domain,application,wire,lifecycle,worker,review}.py |
| Проект и GIS | src/lineament_core/infrastructure/data/{project,manifest,artifact_catalog,provenance}.py и infrastructure/gis/ |
| Алгоритмы | src/lineament_core/science/ и [каталог](ALGORITHM_CATALOG.json) |
| Интерфейс | src/lineament_desktop/{__main__,workspace,controller,map_canvas}.py |
| QGIS | integrations/qgis/, src/lineament_core/qgis_bridge.py |
| Проверки и доставка | tests/, .github/workflows/, 10_DELIVERY/, packaging/, scripts/ |
| Правила работы | AGENTS.md, docs/SKILL_ROUTING.md, 11_DEVELOPMENT/, .agents/skills/, [агенты](AGENT_HANDOVER.md) |

Точка входа [START_HERE](START_HERE.md). Не формировать единую копию всех источников в каждом контексте.
