"""Run with python -B -m streamxr.roy from the StreamXR checkout."""
import argparse

from .core import Core, CoreError


def main():
    parser = argparse.ArgumentParser(description="Рой · СТРИМ")
    parser.add_argument("--check", action="store_true", help="проверить СТРИМ без Telegram")
    args = parser.parse_args()
    if args.check:
        try:
            core = Core()
            status = core.status()
            projects = core.projects()
            print(f"СТРИМ {status['version']} · проектов {len(projects)}")
            print(core.jobs())
            if status["ready"] and status["actions"]:
                print("Локальная модель и проект готовы.")
                return 0
            print("Откройте проект и выберите локальную модель.")
        except CoreError:
            print("Не удалось получить подтверждение от СТРИМа.")
        return 1
    from .window import gui
    gui()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
