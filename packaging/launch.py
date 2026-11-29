"""Single PyInstaller entry point for Desktop and bundled Worker modes."""

from lineament_desktop.__main__ import main


if __name__ == "__main__":
    raise SystemExit(main())
