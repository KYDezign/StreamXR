# Релиз: конвейер по требованию

id: release-pipeline
триггер: релиз, сборка, установить, обновить, release, pipeline

- Требование -> python release_pipeline.py "<требование>" (analyze+web+func).
- Зелено -> python release_pipeline.py --stage desktop "<требование>" и только потом установка.
- Читай release_report.md и release_plan.json.
- Не заявляй об успехе без ОТКРЫТЫХ стадий WEB и FUNC.
- Красная стадия: приведи наблюдаемую ошибку и следующий шаг, не повторяй тот же вызов.
