"""Запуск локального окна Роя в Windows."""
import sys

sys.dont_write_bytecode = True

if __name__ == "__main__":
    if sys.argv[1:]==["--background"]:
        from streamxr.roy.service import on_login
        raise SystemExit(0 if on_login() else 1)
    if len(sys.argv)>1:
        raise SystemExit(2)
    from streamxr.roy.window import gui
    gui()
