"""Presentation tests use the existing Core wire fixtures and lifecycle."""

from pathlib import Path
from uuid import uuid4

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QMenu

from lineament_core.domain import ProjectRef
from lineament_core.lifecycle import JobLifecycle
from lineament_core.wire import decode_command
from lineament_desktop.map_canvas import MapCanvas
from lineament_desktop.workspace import LayerDisplay, ProjectWindow


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    yield application


@pytest.fixture
def window(app):
    view = ProjectWindow("en")
    yield view
    view._busy = False
    view.close()
    view.deleteLater()
    app.processEvents()


def test_disabled_until_controller_and_project_available(window):
    assert all(not action.isEnabled() for action in window.actions.values())
    window.set_controller_ready(True)
    requested = QSignalSpy(window.new_requested)
    window.actions["new"].trigger()
    assert requested.count() == 1
    opened = QSignalSpy(window.open_requested)
    window.actions["open"].trigger()
    assert opened.count() == 1
    assert not window.actions["import"].isEnabled()
    window.show_project(ProjectRef(uuid4()), "Рельеф", ())
    assert window.actions["import"].isEnabled()
    imported = QSignalSpy(window.import_requested)
    window.actions["import"].trigger()
    assert imported.count() == 1
    assert "Рельеф" in window.windowTitle()


def test_metadata_and_reopen_clear_stale_selection(window):
    layer = LayerDisplay("DEM", "EPSG:32633", "m", "ft", "-9999", "int16")
    window.show_project(ProjectRef(uuid4()), "A", (layer,))
    window.layers.setCurrentItem(window.layers.topLevelItem(0))
    assert [window.properties.item(i, 1).text() for i in range(5)] == [
        "EPSG:32633",
        "m",
        "ft",
        "-9999",
        "int16",
    ]
    assert (
        not window.properties.item(0, 1).flags() & Qt.ItemFlag.ItemIsEditable
        or window.properties.editTriggers()
        == window.properties.EditTrigger.NoEditTriggers
    )
    window.show_project(ProjectRef(uuid4()), "B", ())
    assert window.layers.topLevelItemCount() == 0
    assert window.properties.rowCount() == 0


def test_actual_lifecycle_controls_cancellation_progress_and_close(window):
    fixtures = Path(__file__).parents[1] / "fixtures"
    lifecycle = JobLifecycle(decode_command((fixtures / "job.jsonl").read_bytes()))
    frames = (fixtures / "completed.jsonl").read_bytes().splitlines(keepends=True)
    window.set_controller_ready(True)
    window.show()
    lifecycle.accept_frame(frames[0])
    window.show_job(lifecycle)
    assert not window.close()
    assert not window.actions["new"].isEnabled()
    requested = QSignalSpy(window.cancel_requested)
    window.actions["cancel"].trigger()
    window.actions["cancel"].trigger()
    assert requested.count() == 1
    for frame in frames[1:3]:
        lifecycle.accept_frame(frame)
    window.show_job(lifecycle)
    assert window.progress.value() == 50
    assert not window.actions["cancel"].isEnabled()
    for frame in frames[3:]:
        lifecycle.accept_frame(frame)
    window.show_job(lifecycle)
    assert not window.close()  # terminal message arrives before process exit
    lifecycle.finish(0)
    window.show_job(lifecycle, process_exited=True)
    assert window.close()
    assert window.actions["new"].isEnabled()
    assert not window.actions["cancel"].isEnabled()


def test_russian_labels_and_problem_feedback(app):
    view = ProjectWindow("ru")
    assert view.actions["open"].text() == "Открыть проект"
    view.algorithm.setCurrentIndex(view.algorithm.findData("canny_global"))
    assert view.hough_length.text() == "По умолчанию (20 м)"
    assert "0,3048" in view.vertical_factor.toolTip()
    view.show_problem("Источник недоступен", warning=True)
    assert view.statusBar().currentMessage() == "Предупреждение — Источник недоступен"
    view.close()


def test_transport_failure_waits_for_process_cleanup(window):
    window.set_controller_ready(True)
    window.show()
    window.show_transport_failure("Worker stopped responding", process_exited=False)
    assert not window.close()
    assert not window.actions["cancel"].isEnabled()
    window.show_transport_failure("Worker exited", process_exited=True)
    assert window.close()
    assert window.actions["open"].isEnabled()


def test_processing_controls_follow_physical_method_and_units(window):
    from PySide6.QtWidgets import QScrollArea

    assert any(
        scroll.widget() is window.algorithm_options and scroll.widgetResizable()
        for scroll in window.findChildren(QScrollArea)
    )
    assert not window.vertical_unit.isEnabled()
    assert window.z_factor.minimum() == 0.001
    assert window.vertical_factor.minimum() == 0.000001
    window.vertical_factor.setValue(0.3048)
    for name in ("local_relief", "tpi", "slope", "curvature_laplacian"):
        window.algorithm.setCurrentIndex(window.algorithm.findData(name))
        assert window.vertical_unit.isEnabled()
        assert window.vertical_factor.value() == 0.3048
        assert window.vertical_factor.whatsThis()
        assert not window.z_factor.isEnabled()
        assert not window.altitude.isEnabled()
        assert not window.azimuth.isEnabled()
    window.algorithm.setCurrentIndex(window.algorithm.findData("local_relief"))
    assert window.tpi_radius.isEnabled() and window.tile.value() == 256
    window.algorithm.setCurrentIndex(window.algorithm.findData("hillshade"))
    assert window.z_factor.isEnabled() and window.altitude.isEnabled()
    assert window.azimuth.isEnabled() and not window.vertical_unit.isEnabled()


def test_whole_dem_length_distinguishes_default_from_disabled(window):
    window.algorithm.setCurrentIndex(window.algorithm.findData("canny_global"))
    assert window.hough_length.value() == 0
    assert window.hough_length.text() == "Default (20 m)"
    assert "20 m" in window.hough_length.accessibleDescription()
    assert window.global_min_votes.whatsThis()
    assert window.global_percentile.isEnabled()
    assert not window.global_percentile.isChecked()
    assert window.global_percentile.accessibleName() == window.text["global_percentile"]
    assert window.global_percentile.whatsThis() == window.text["global_percentile_help"]
    window.global_percentile.setChecked(True)
    window.algorithm.setCurrentIndex(window.algorithm.findData("canny_hough"))
    assert not window.global_percentile.isEnabled()
    assert window.hough_length.text() == "Off"
    window.hough_length.setValue(32.125)
    window.algorithm.setCurrentIndex(window.algorithm.findData("canny_global"))
    assert window.hough_length.value() == 32.125


@pytest.mark.parametrize("language", ["en", "ru"])
def test_tab_brings_processing_fields_into_view(app, language):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QScrollArea

    view = ProjectWindow(language)
    try:
        view.set_controller_ready(True)
        view.resize(1100, 570)
        view.show()
        view.activateWindow()
        view.algorithm.setCurrentIndex(view.algorithm.findData("local_relief"))
        view.algorithm.setFocus()
        app.processEvents()
        panel = next(
            item
            for item in view.findChildren(QScrollArea)
            if item.widget() is view.algorithm_options
        )
        fields = {view.vertical_factor, view.vertical_unit, view.tpi_radius}
        for _ in range(32):
            current = app.focusWidget()
            assert current is not None
            if current in fields:
                point = current.mapTo(panel.viewport(), current.rect().center())
                assert panel.viewport().rect().contains(point), current.accessibleName()
                fields.remove(current)
                if not fields:
                    break
            QTest.keyClick(current, Qt.Key.Key_Tab)
            app.processEvents()
        assert not fields
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("language", ["ru", "en"])
def test_processing_help_matches_algorithm_and_keyboard_access(app, language):
    view = ProjectWindow(language)
    try:
        for name in (
            "azimuth altitude z_factor vertical_factor vertical_unit tile hough_length "
            "global_percentile global_min_votes scale_factor refine_lines ensemble_distance "
            "support_sigma support_cutoff nodes_angle nodes_convergence nodes_merge "
            "density_radius support_full tpi_radius"
        ).split():
            control = getattr(view, name)
            assert control.accessibleName() and control.whatsThis(), name
            assert control.whatsThis() == control.toolTip()
            assert control.accessibleDescription() == control.toolTip()
        assert "3048006096012" in view.vertical_factor.toolTip()
        for method, size in (("tpi", 256), ("slope", 1024), ("hillshade", 512)):
            view.algorithm.setCurrentIndex(view.algorithm.findData(method))
            assert view.tile.value() == size
            assert str(size) in view.tile.toolTip()
        view.algorithm.setCurrentIndex(view.algorithm.findData("canny_global"))
        assert view.hough_length.whatsThis() != view.text["window_length_help"]
        view.algorithm.setCurrentIndex(view.algorithm.findData("canny_hough"))
        assert view.hough_length.whatsThis() == view.text["window_length_help"]
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("language", ["ru", "en"])
def test_keyboard_menus_share_actions_and_respect_busy_state(app, language):
    view = ProjectWindow(language)
    try:
        view.resize(800, 600)
        view.show()
        view.activateWindow()
        app.processEvents()
        bar = view.menuBar()
        # Qt also creates a private overflow menu on narrow windows.
        menus = [m for m in bar.findChildren(QMenu) if m.menuAction() in bar.actions()]
        titles = [a.text().replace("&", "") for a in bar.actions()]
        assert titles == (
            [
                "Проект",
                "Данные",
                "Детекция",
                "LSM",
                "Анализ",
                "Экспертиза",
                "Датасет",
                "Smart",
                "Отчёты",
                "Окна",
            ]
            if language == "ru"
            else [
                "Project",
                "Data",
                "Detection",
                "LSM",
                "Analysis",
                "Review",
                "Dataset",
                "Smart",
                "Reports",
                "Windows",
            ]
        )
        assert len(menus) == 10
        entries = [
            action
            for menu in menus
            if menu.objectName() != "windowsMenu"
            for action in menu.actions()
            if not action.menu()
        ]
        assert len(entries) == len(view.actions)
        assert set(entries) == set(view.actions.values())
        imported = QSignalSpy(view.import_requested)
        cancelled = QSignalSpy(view.cancel_requested)
        ctrl = Qt.KeyboardModifier.ControlModifier
        view.set_controller_ready(True)
        QTest.keyClick(view, Qt.Key.Key_I, ctrl)
        assert imported.count() == 0
        view.show_project(ProjectRef(uuid4()), "Test", ())
        QTest.keyClick(view, Qt.Key.Key_I, ctrl)
        assert imported.count() == 1
        view.show_busy("Reading", can_cancel=True)
        QTest.keyClick(view, Qt.Key.Key_I, ctrl)
        assert imported.count() == 1
        QTest.keyClick(view, Qt.Key.Key_Period, ctrl)
        QTest.keyClick(view, Qt.Key.Key_Period, ctrl)
        assert cancelled.count() == 1
    finally:
        view.finish_busy()
        view.close()
        view.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("language", ["en", "ru"])
def test_workspace_navigation_reuses_actions_and_keeps_context(app, language):
    view = ProjectWindow(language)
    try:
        view.set_controller_ready(True)
        layer = LayerDisplay("DEM")
        view.show_project(ProjectRef(uuid4()), "A", (layer,))
        view.show()
        view.layers.setCurrentItem(view.layers.topLevelItem(0))
        selected = view.layers.currentItem()
        imported = QSignalSpy(view.import_requested)
        all_commands = set()
        for index in range(view.workspace.count()):
            view.workspace.setCurrentIndex(index)
            commands = view.toolbar.actions()
            assert view.actions["cancel"] in commands
            assert view.review_dock.isVisible() == (
                view.actions["review_snapshot"] in commands
            )
            assert view.layers.currentItem() is selected
            all_commands.update(item for item in commands if not item.isSeparator())
        assert all_commands == set(view.actions.values())
        view.workspace.setCurrentIndex(0)
        view.workspace.setFocus()
        QTest.keyClick(view.workspace, Qt.Key.Key_Down)
        assert view.workspace.currentIndex() == 1
        assert view.actions["import"].isEnabled()
        view.toolbar.widgetForAction(view.actions["import"]).click()
        assert imported.count() == 1
        view.show_busy("Processing", can_cancel=True)
        assert not view.actions["import"].isEnabled()
        view.workspace.setCurrentIndex(2)
        assert not view.actions["run"].isEnabled()
        assert view.actions["cancel"].isEnabled()
        assert view.processing_dock.isVisible()
    finally:
        view.finish_busy()
        view.close()
        view.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("language", ["ru", "en"])
def test_hough_length_example_shares_grid_and_keeps_settings(app, language):
    from PySide6.QtWidgets import QDialog, QLabel

    from lineament_desktop.length_example import _sample

    view = ProjectWindow(language)
    try:
        view.set_controller_ready(True)
        view.show()
        assert view.length_example.isHidden()
        view.algorithm.setCurrentIndex(view.algorithm.findData("canny_global"))
        assert not view.length_example.isHidden()
        view.hough_length.setValue(30.125)
        view.length_example.click()
        dialog = view.findChild(QDialog)
        assert dialog.isVisible()
        panels = [item for item in dialog.findChildren(QLabel) if item.accessibleName()]
        assert [p.accessibleName()[-3:] for p in panels] == ["3/3", "2/3", "1/3"]
        images = [p.pixmap().toImage() for p in panels]
        assert all(image.size() == images[0].size() for image in images)
        assert len({image.pixel(30, 25) for image in images}) == 1
        assert images[0].pixel(30, 19) != images[1].pixel(30, 19)
        assert _sample(0)[1] == 3 and _sample(41)[1] == 0
        dialog.reject()
        assert "30.125" in panels[2].accessibleName()
        assert view.hough_length.value() == 30.125
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("language", ["ru", "en"])
def test_support_example_shares_scale_and_preserves_input(app, language):
    from PySide6.QtWidgets import QDialog, QLabel

    view = ProjectWindow(language)
    try:
        view.show()
        view.set_controller_ready(True)
        assert not view.support_example.isEnabled()
        view.ensemble_available = True
        view.set_controller_ready(True)
        view.support_example.click()
        dialog = view.findChild(QDialog)
        assert dialog.isVisible()
        panels = [item for item in dialog.findChildren(QLabel) if item.accessibleName()]
        unset = "Не задано" if language == "ru" else "Unset"
        assert panels[3].accessibleName().endswith(unset)
        assert panels[3].pixmap().isNull()
        assert view.support_sigma.value() == view.support_cutoff.value() == 0
        images = [p.pixmap().toImage() for p in panels[:3]]
        assert all(image.size() == images[0].size() for image in images)
        assert all(image.pixelColor(90, 50).red() == 255 for image in images)
        assert [image.pixelColor(90, 60).red() for image in images] == [35, 225, 225]
        assert [image.pixelColor(90, 63).red() for image in images] == [0, 0, 206]
        dialog.reject()
        view.support_sigma.setValue(10.125)
        view.support_cutoff.setValue(5)
        view.support_example.click()
        dialog = next(d for d in view.findChildren(QDialog) if d.isVisible())
        last = [p for p in dialog.findChildren(QLabel) if p.accessibleName()][-1]
        assert "10.125" in last.accessibleName()
        image = last.pixmap().toImage()
        assert image.pixelColor(90, 55).red() == 226
        assert image.pixelColor(90, 56).red() == 0
        dialog.reject()
        assert (view.support_sigma.value(), view.support_cutoff.value()) == (10.125, 5)
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("language", ["ru", "en"])
def test_window_shell_preserves_workspace_and_project(app, language):
    view = ProjectWindow(language)
    canvas = MapCanvas()
    try:
        view.set_map_canvas(canvas)
        view.set_controller_ready(True)
        view.show()
        app.processEvents()
        assert view.objectName() == "win.main"
        assert view.header.isVisible()
        assert view.workspace_link.text() == view.workspace.currentText()
        assert view.settings_link.text() == (
            "Настройки" if language == "ru" else "Settings"
        )
        original = dict(view.actions)
        project = ProjectRef(uuid4())
        title = "<b>Рельеф & DEM</b> " + "x" * 180
        view.show_project(project, title, (LayerDisplay("DEM"),))
        view.layers.setCurrentItem(view.layers.topLevelItem(0))
        selected = view.layers.currentItem()
        view.navigation_dock.hide()
        view.workspace_link.trigger()
        assert view.navigation_dock.isVisible()
        assert view.workspace.hasFocus()
        view.workspace.setCurrentIndex(2)
        assert view.workspace_link.text() == view.workspace.currentText()
        view.show_busy("Worker", can_cancel=True)
        view.navigation_dock.hide()
        view.settings_link.trigger()
        app.processEvents()
        assert view.preferences.isVisible()
        assert view.workspace_link.text() != view.settings_link.text()
        assert view.workspace.hasFocus()
        assert view.actions["cancel"].isEnabled()
        assert not view.actions["run"].isEnabled()
        assert view.project_caption.textFormat() == Qt.TextFormat.PlainText
        assert view.project_caption.text() == title
        assert view.project_caption.width() >= 40
        assert view.header.widgetForAction(view.settings_link).isVisible()
        assert view.project_caption.accessibleName() == title
        assert view.project == project and view.layers.currentItem() is selected
        assert view.actions == original and len(original) == 32
        assert view.central is view.centralWidget()
        routes = view.workspace_menu.actions()
        assert [a.objectName() for a in routes] == [
            "ws.dashboard",
            "ws.data",
            "ws.detect",
            "ws.lsm",
            "ws.overview",
            "ws.review",
            "ws.dataset",
            "ws.smart",
            "ws.report",
            "ws.settings",
        ]
        for i, route in enumerate(routes):
            route.trigger()
            route.trigger()
            assert view.workspace.currentIndex() == i
            assert [a for a in routes if a.isChecked()] == [route]
            assert view.central.currentWidget() is canvas
            assert view.layers.currentItem() is selected
            assert view.actions["cancel"].isEnabled()
            assert not view.actions["run"].isEnabled()
    finally:
        canvas.shutdown()
        view.finish_busy()
        view.close()
        view.deleteLater()
        app.processEvents()


@pytest.fixture(params=["ru", "en"])
def menu_window(app, request):
    view = ProjectWindow(request.param)
    yield view
    view.finish_busy()
    view.close()
    view.deleteLater()
    app.processEvents()


def test_postprocessing_navigation_and_dock_menu(app, menu_window):
    window = menu_window
    window.show()
    window.activateWindow()
    app.processEvents()
    windows = window.menuBar().findChild(QMenu, "windowsMenu")
    for dock in (
        window.navigation_dock,
        window.processing_dock,
        window.properties_dock,
        window.review_dock,
    ):
        toggle = dock.toggleViewAction()
        assert toggle in windows.actions()
        dock.close()
        toggle.trigger()
        assert dock.isVisible()
    post = window.menuBar().findChild(QMenu, "cmd.menu.post")
    length, refine, match = post.actions()
    assert post.title() == (
        "Постобработка" if window.language == "ru" else "Post-processing"
    )
    assert [a.text() for a in post.actions()] == (
        ["Длина Hough", "Фильтрация и объединение Canny", "Допуск сопоставления"]
        if window.language == "ru"
        else ["Hough length", "Canny filtering and merging", "Matching tolerance"]
    )
    assert not refine.isEnabled() and not match.isEnabled()
    window.set_controller_ready(True)
    window.show_project(ProjectRef(uuid4()), "Test", ())
    window.dem.addItem("DEM")
    window.algorithm.setCurrentIndex(window.algorithm.findData("canny_hough"))
    requested = QSignalSpy(window.run_requested)
    for link, target in (
        (length, window.hough_length),
        (refine, window.refine_lines),
        (match, window.ensemble_distance),
    ):
        window.processing_dock.close()
        assert link.isEnabled()
        link.trigger()
        app.processEvents()
        assert window.processing_dock.isVisible() and target.hasFocus()
    assert not window.refine_lines.isChecked()
    window.show_busy("Worker", can_cancel=True)
    assert not any(a.isEnabled() for a in post.actions())
    window.finish_busy()
    assert all(a.isEnabled() for a in post.actions())
    assert not requested.count()


@pytest.mark.parametrize("language", ["en", "ru"])
def test_global_failure_guidance_is_conditional_and_redacted(app, language):
    from lineament_core.application import Job
    from lineament_core.diagnostics import ErrorCode
    from lineament_core.infrastructure.data.exchange_jobs import GLOBAL_DETECTION_RESULT

    view = ProjectWindow(language)
    try:
        job = Job(
            uuid4(),
            ProjectRef(uuid4()),
            GLOBAL_DETECTION_RESULT.algorithm,
            {},
            {"private": "do-not-display"},
            "standard",
        )
        hint = view.text["global_min_votes_help"]
        view.show_job_error(job, ErrorCode.EXECUTION_FAILED, whole_dem=True)
        detail = view.job_error.toolTip()
        assert hint in detail and "do-not-display" not in detail
        assert detail == view.job_error.accessibleDescription()
        assert str(job.id) in detail and "execution_failed" in detail
        view.show_job_error(job, ErrorCode.TRANSPORT_FAILURE, whole_dem=True)
        assert hint not in view.job_error.toolTip()
        view.show_job_error(job, ErrorCode.EXECUTION_FAILED)
        assert hint not in view.job_error.toolTip()
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("language", ["en", "ru"])
def test_empty_window_result_is_distinct_from_missing_preview(app, language):
    view = ProjectWindow(language)
    try:
        labels = (view.text["lsd"], view.text["edlines"])
        layers = tuple(
            LayerDisplay(
                label,
                details=(("candidate_count", str(n)), ("result_id", str(uuid4()))),
            )
            for label, n in zip(labels, (0, 3), strict=True)
        )
        view.show_project(ProjectRef(uuid4()), "Линии", layers)
        empty = view.layers.topLevelItem(0)
        nonempty = view.layers.topLevelItem(1)
        assert view.text["no_candidates"] in empty.text(0)
        assert nonempty.text(0) == labels[1]
        assert view.text["global_min_votes"] not in empty.toolTip(0)
        assert view.text["candidate_count"] in nonempty.toolTip(0)
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()
