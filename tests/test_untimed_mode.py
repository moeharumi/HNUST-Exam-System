"""不限时答题模式测试."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QCloseEvent, QShowEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from hnust_exam.models.exam import Exam
from hnust_exam.models.question import Question
from hnust_exam.utils.constants import EXAM_TIME_SECONDS


def make_exam() -> Exam:
    q = Question(
        index=0,
        number="1",
        q_type="单选",
        text="1 + 1 = ?",
        options={"A": "1", "B": "2"},
        correct_answer="B",
        score=5,
    )
    exam = Exam()
    exam.questions = [q]
    exam.question_groups = {"单选": [q]}
    exam.active_type_order = ["单选"]
    return exam


@pytest.fixture
def main_window(monkeypatch, tmp_path):
    """隔离配置目录并创建真实主窗口（offscreen 也可运行）."""
    import hnust_exam.utils.constants as const

    monkeypatch.setattr(const, "CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(const, "CONFIG_FILE", str(tmp_path / "config.json"))
    monkeypatch.setattr(const, "PROGRESS_FILE", str(tmp_path / "progress.json"))
    monkeypatch.setattr(const, "SKIP_VERSION_FILE", str(tmp_path / "skip_ver"))

    app = QApplication.instance() or QApplication([])
    from hnust_exam.services.config_manager import ConfigManager
    from hnust_exam.views.main_window import MainWindow

    window = MainWindow(ConfigManager())
    yield window

    page = window.exam_page
    page.timer_running = False
    page.untimed_mode = False
    page.exam_submitted = True  # 跳过退出确认弹窗
    if page._timer.isActive():
        page._timer.stop()
    window.close()
    app.processEvents()


def test_untimed_setup_shows_label_and_stops_timer(main_window, tmp_path):
    page = main_window.exam_page
    page.setup_exam(make_exam(), str(tmp_path / "exam.xlsx"), untimed=True)

    assert page.untimed_mode is True
    assert page.timer_running is False
    assert not page._timer.isActive()
    assert page.time_label.text() == "不限时"


def test_untimed_tick_does_not_decrease_or_auto_submit(main_window, tmp_path):
    page = main_window.exam_page
    page.setup_exam(make_exam(), str(tmp_path / "exam.xlsx"), untimed=True)

    for _ in range(5):
        page._tick()

    assert page.remaining_time == EXAM_TIME_SECONDS
    assert page.time_label.text() == "不限时"
    assert page.exam_submitted is False


def test_untimed_show_event_does_not_restart_timer(main_window, tmp_path):
    page = main_window.exam_page
    page.setup_exam(make_exam(), str(tmp_path / "exam.xlsx"), untimed=True)

    page.showEvent(QShowEvent())

    assert page.timer_running is False
    assert not page._timer.isActive()


def test_timed_setup_still_starts_countdown(main_window, tmp_path):
    page = main_window.exam_page
    page.setup_exam(make_exam(), str(tmp_path / "exam.xlsx"))

    assert page.untimed_mode is False
    assert page.timer_running is True
    assert page._timer.isActive()
    assert page.time_label.text() == "01:00:00"


def test_select_page_passes_untimed_switch(main_window, monkeypatch):
    select_page = main_window.select_page
    captured = {}

    def fake_setup(exam, file_path, untimed=False):
        captured["untimed"] = untimed

    monkeypatch.setattr(main_window.exam_page, "setup_exam", fake_setup)
    monkeypatch.setattr(Exam, "find_exam_file", lambda self, exam_name: "dummy.xlsx")
    monkeypatch.setattr(Exam, "load_from_excel", lambda self, path: "")
    monkeypatch.setattr(main_window, "show_exam", lambda: captured.setdefault("shown", True))
    select_page._selected_file = "dummy.xlsx"

    select_page.untimed_switch.setChecked(True)
    select_page._on_start()
    assert captured == {"untimed": True, "shown": True}

    captured.clear()
    select_page.untimed_switch.setChecked(False)
    select_page._on_start()
    assert captured == {"untimed": False, "shown": True}


def test_close_event_saves_untimed_exam(main_window, tmp_path, monkeypatch):
    page = main_window.exam_page
    page.setup_exam(make_exam(), str(tmp_path / "exam.xlsx"), untimed=True)
    asked = []

    def fake_question(*args, **kwargs):
        asked.append(True)
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr("hnust_exam.views.main_window.themed_question", fake_question)
    event = QCloseEvent()
    main_window.closeEvent(event)

    assert event.isAccepted()
    assert asked == [True]
    progress = main_window.config_mgr.load_progress()
    assert progress["exam.xlsx"]["status"] == "started"
