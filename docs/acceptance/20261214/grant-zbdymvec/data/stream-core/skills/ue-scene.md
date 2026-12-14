# Навык: ue-scene
Источник: ImpulsDigitalXR / _rewrite_backup_2026-10-15\XR\ImpulsDigitalXR\ImpulseAgents\skills\ue-scene\SKILL.md

---
name: ue-scene
description: Building 3D scene content for ИМПУЛЬС in UE 5.8 via editor Python (uepy.py) — maquette style, coordinate conventions, terrain height, FBX import from Blender, POI actors, NavPawn limits, screenshots. Use for any scene placement task.
---

# Сборка 3D-сцены ИМПУЛЬС (проект D:\XR\AI_NPZ)

## Инструменты
- Запуск скрипта в редакторе: `cd D:/XR/AI_NPZ/Scripts/UE && python uepy.py <script.py>` (MCP :8000). Python-модули кэшируются — `importlib.reload`.
- Blender CLI: `"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b --python <script>`; FBX: `global_scale=1, apply_scale_options="FBX_SCALE_UNITS", axis_forward="-Y", axis_up="Z"`; метры Blender → см UE; **UE_y = −Blender_y**.
- Снимок PIE: `bash Scripts/UE/show.sh poi:N` (последняя строка — путь PNG); пакетно — `python <scratchpad>/shots.py <префикс> poi:26 poi:27`.
- Остановить PIE перед записью: `python -c "import ue; ue.init(); ue.call('EditorToolset.EditorAppToolset','StopPIE',{})"`. Импорт/правки при PIE молча не применяются.

## Соглашения сцены
- «Север» сцены = −Y. Азимут b, дистанция d → (sin b·d, −cos b·d). МНПЗ ≈ (0,0); узел приёма нефти CRUDE_IN = (79562, 41845).
- Рельеф завода ±15 км: высота `Blender/scripts/terrain_height.py: TH.height(x/100, −y/100)*100 − 150` (см). Ground_Horizon — бесконечный пол на z −210.
- Стиль макета: белый `MI_White`, вода `MI_Water`, кромки/кольца `MI_Blue`, трубы `MI_Pipe` (`/Game/Impulse/Materials/Instances`). Модели ×3, под каждой шайба + синее кольцо.
- Акторы в своей папке Outliner (`CDS/*`, …); скрипт сначала удаляет свою папку — повторный запуск безопасен.
- Теги: `Impulse.Object`, `Impulse.Id.<id>`, слои `Impulse.Layer.Flows|Env`.
- POI: `BP_ImpulsePOI` (`/Game/Impulse/Blueprints/Navigation`), поля PoiId, PoiIndex (сквозной, без дыр), Title, Group, **GroupIndex только 0..4** (5 → ошибки каждый кадр), Color (линейный), Description, Spec1–3, Url, ViewArm, ViewPitch.
- Камера `BP_NavPawn`: PivotMinX/MaxX/MinY/MaxY, ArmMin/ArmMax — задавать экземпляру на уровне (`a.modify()` + set_editor_property) и сохранять уровень.
- `set_actor_transform` сбрасывает непереданные поля — передавать location, rotation и scale целиком.

## ЦДС (макет России)
- Карта пользователя `D:/XR/Assets/RusMap_DT/rus_map.fbx`: 86 регионов (ISO-коды RUxxx), Меркатор x = рад(lon−100), y = ln tg(45°+lat/2) − 1,573.
- Общий модуль `Scripts/cds_geo.py: MercMap` (ue(lat, lon), ступени высот, SEA_Z). Геометрия: `Blender/scripts/cds_map.py` → `Export/CDS/SM_RU_Map.fbx` → `/Game/Impulse/Meshes/CDS/Map/SM_RU_*`.
- Раскладка/показатели: `Scripts/make_cds_kpi.py` → `Data/cds_layout.json`, `Data/cds_kpi.json`; сцена: `Scripts/UE/cds_place.py`.

## Уроки → статьи базы знаний
Уроки перенесены в `kb/` (текст не менялся). Читай только статью по теме задачи; новый урок вносится в статью (правило обновления — `kb/INDEX.md`), а не сюда.
- `kb/ue/scene-poi-camera.md` — Сцена: POI, облёт и кадр. Читать: при добавлении POI/групп и подлёте камеры к объектам (залив, интро, снимки).
- `kb/ue/scene-map-geography.md` — Сцена: карта ЦДС, суша/море, масштабы. Читать: при работе с картой России, проверкой суши/воды, масштабом объектов.
- `kb/ue/scene-lighting-sky-water.md` — Сцена: свет, небо, вода, туман. Читать: при проблемах с водой, туманом, куполом неба, z-fighting, цветом материалов.
- `kb/ue/scene-levels-lod.md` — Сцена: уровни, подуровни, прокси-LOD. Читать: при разбиении на подуровни, переименовании карт, прокси «завод при приближении».
- `kb/ue/scene-tooling-perf.md` — Сцена: приёмы Python в редакторе и поиск тормозов. Читать: при ошибках editor Python, снимках камерой, поиске причин низкого FPS.
