"""Window-local colours from ui-design/v0.11.1-shell.1, outside project data."""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QDockWidget, QMenu

# bg, panel, ink, muted, line, accent, soft, warn, focus
THEMES = {
    "dark": (
        "#0e1921",
        "#172733",
        "#edf5f8",
        "#a9bfce",
        "#314653",
        "#65e1c4",
        "#174441",
        "#ffd08c",
        "#77ddff",
    ),
    "light": (
        "#eef4f7",
        "white",
        "#142c39",
        "#486173",
        "#cbd9df",
        "#006961",
        "#dcf4ef",
        "#904011",
        "#005695",
    ),
}


def apply_theme(window, name):
    """Keep the platform palette unless the user explicitly selects a theme."""
    palette = QPalette()
    warning = QPalette()
    if name in THEMES:
        bg, panel, ink, muted, line, accent, soft, warn, focus = map(
            QColor, THEMES[name]
        )
        role = QPalette.ColorRole
        for color, roles in (
            (bg, (role.Window, role.HighlightedText)),
            (panel, (role.Button, role.Base, role.ToolTipBase)),
            (ink, (role.WindowText, role.ButtonText, role.Text, role.ToolTipText)),
            (muted, (role.PlaceholderText,)),
            (line, (role.Mid,)),
            (accent, (role.Link, role.Accent)),
            (soft, (role.AlternateBase,)),
            (focus, (role.Highlight,)),
        ):
            for item in roles:
                palette.setColor(item, color)
        for item in (role.Text, role.WindowText, role.ButtonText):
            palette.setColor(QPalette.ColorGroup.Disabled, item, muted)
        warning = QPalette(palette)
        warning.setColor(role.ButtonText, warn)
    window.setPalette(palette)
    # Floating docks and popup menus have their own top-level palettes.
    for kind in (QDockWidget, QMenu):
        for child in window.findChildren(kind):
            child.setPalette(palette)
    window.job_error.setPalette(warning)
