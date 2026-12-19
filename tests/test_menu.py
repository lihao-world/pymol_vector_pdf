# -*- coding: utf-8 -*-
from __future__ import annotations

from pymol_vector_pdf import menu


def sample_menudata():
    return [
        ("menu", "Edit", [("command", "Undo", object())]),
        (
            "menu",
            "File",
            [
                ("command", "Open...", object()),
                (
                    "menu",
                    "Export Image As",
                    [
                        ("command", "PNG...", object()),
                        ("separator",),
                        ("command", "POV-Ray...", object()),
                    ],
                ),
                ("menu", "Export Movie As", [("command", "MPEG...", object())]),
            ],
        ),
    ]


def export_items(data):
    for top in data:
        if top[0] == "menu" and top[1] == "File":
            for entry in top[2]:
                if entry[0] == "menu" and entry[1] == "Export Image As":
                    return [item[1] for item in entry[2] if item[0] == "command"]
    raise AssertionError("Export Image As submenu missing")


class TestMenuDataInjection:
    def test_adds_pdf_to_file_export_image_as(self):
        data = sample_menudata()
        called = []
        assert menu.inject_pdf_into_menudata(data, lambda: called.append(True)) is True
        assert export_items(data) == ["PNG...", "POV-Ray...", "PDF..."]
        callback = [
            item[2]
            for top in data
            if top[0] == "menu" and top[1] == "File"
            for entry in top[2]
            if entry[0] == "menu" and entry[1] == "Export Image As"
            for item in entry[2]
            if item[0] == "command" and item[1] == "PDF..."
        ][0]
        callback()
        assert called == [True]

    def test_is_idempotent(self):
        data = sample_menudata()
        assert menu.inject_pdf_into_menudata(data) is True
        assert menu.inject_pdf_into_menudata(data) is True
        assert export_items(data).count("PDF...") == 1

    def test_missing_export_image_menu_returns_false(self):
        data = [("menu", "File", [("command", "Open...", object())])]
        assert menu.inject_pdf_into_menudata(data) is False
        assert [x[1] for x in data[0][2]] == ["Open..."]

    def test_non_list_input_returns_false(self):
        assert menu.inject_pdf_into_menudata(None) is False
        assert menu.inject_pdf_into_menudata({"menu": "File"}) is False

    def test_ampersand_labels_are_matched(self):
        data = [
            (
                "menu",
                "&File",
                [
                    (
                        "menu",
                        "Export &Image As",
                        [("command", "PNG...", object())],
                    )
                ],
            )
        ]
        assert menu.inject_pdf_into_menudata(data) is True
        assert [x[1] for x in data[0][2][0][2]] == ["PNG...", "PDF..."]


class TestPatchMenudata:
    def test_patch_adds_pdf_and_is_idempotent(self, monkeypatch):
        pytest = __import__("pytest")
        pytest.importorskip("pymol")
        from pymol import _gui

        def fake_original(self, *args, **kwargs):
            return sample_menudata()

        monkeypatch.setattr(_gui.PyMOLDesktopGUI, "get_menudata", fake_original)
        assert menu.patch_menudata() is True
        patched = _gui.PyMOLDesktopGUI.get_menudata
        assert getattr(patched, "_pymol_vector_pdf_patched", False) is True
        assert menu.patch_menudata() is True
        assert _gui.PyMOLDesktopGUI.get_menudata is patched

        data = _gui.PyMOLDesktopGUI().get_menudata()
        assert "PDF..." in export_items(data)
        assert export_items(data).count("PDF...") == 1


class TestTkMenu:
    def test_uses_pmw_submenu_path_and_avoids_duplicates(self):
        class FakeSubmenu:
            def __init__(self, labels):
                self.labels = list(labels)

            def index(self, which):
                assert which == "end"
                return len(self.labels) - 1

            def type(self, index):
                return "command"

            def entrycget(self, index, option):
                assert option == "label"
                return self.labels[index]

        class FakeMenuBar:
            def __init__(self):
                self.submenu = FakeSubmenu(["PNG..."])
                self.calls = []

            def component(self, name):
                if name == "File/Export Image As-menu":
                    return self.submenu
                raise KeyError(name)

            def addmenuitem(self, parent, kind, help_text, **kwargs):
                self.calls.append((parent, kind, help_text, kwargs))
                self.submenu.labels.append(kwargs["label"])

        bar = FakeMenuBar()
        called = []
        assert menu.add_to_tk_menu(bar, lambda: called.append("pdf")) is True
        assert len(bar.calls) == 1
        parent, kind, _help, kwargs = bar.calls[0]
        assert parent == "File/Export Image As"
        assert kind == "command"
        assert kwargs["label"] == "PDF..."
        kwargs["command"]()
        assert called == ["pdf"]

        # Second call must not add a duplicate.
        assert menu.add_to_tk_menu(bar, lambda: called.append("again")) is True
        assert bar.submenu.labels == ["PNG...", "PDF..."]
        assert len(bar.calls) == 1

    def test_missing_submenu_returns_false_without_raising(self):
        class BrokenMenuBar:
            def component(self, name):
                raise KeyError(name)

            def addmenuitem(self, *args, **kwargs):
                raise RuntimeError("no such submenu")

        assert menu.add_to_tk_menu(BrokenMenuBar()) is False


class TestQtMenu:
    class FakeAction:
        def __init__(self, text, submenu=None, slot=None):
            self._text = text
            self._submenu = submenu
            self.slot = slot

        def text(self):
            return self._text

        def menu(self):
            return self._submenu

    class FakeMenu:
        def __init__(self, actions=None):
            self._actions = list(actions or [])

        def actions(self):
            return list(self._actions)

        def addAction(self, label, slot=None):
            self._actions.append(TestQtMenu.FakeAction(label, slot=slot))

    class FakeMenuBar:
        def __init__(self):
            self.export_menu = TestQtMenu.FakeMenu(
                [TestQtMenu.FakeAction("PNG..."), TestQtMenu.FakeAction("USDZ...")]
            )
            self.file_menu = TestQtMenu.FakeMenu(
                [
                    TestQtMenu.FakeAction("Open..."),
                    TestQtMenu.FakeAction("&Export Image As", submenu=self.export_menu),
                ]
            )
            self._menudict = {"File": self.file_menu, "Edit": TestQtMenu.FakeMenu()}

    def test_finds_and_adds_pdf_action(self):
        bar = self.FakeMenuBar()
        assert menu.find_qt_export_image_menu(bar) is bar.export_menu
        called = []
        assert menu.add_to_qt_menu(bar, lambda: called.append("pdf")) is True
        labels = [a.text() for a in bar.export_menu.actions()]
        assert labels == ["PNG...", "USDZ...", "PDF..."]
        pdf_action = bar.export_menu.actions()[-1]
        pdf_action.slot(False)
        assert called == ["pdf"]

        # Idempotent
        assert menu.add_to_qt_menu(bar, lambda: called.append("again")) is True
        assert [a.text() for a in bar.export_menu.actions()].count("PDF...") == 1

    def test_missing_menu_returns_false(self):
        class EmptyBar:
            _menudict = {"File": object()}

        assert menu.find_qt_export_image_menu(EmptyBar()) is None
        assert menu.add_to_qt_menu(EmptyBar()) is False
        assert menu.add_to_qt_menu(object()) is False

    def test_real_pyqt_when_available(self):
        pytest = __import__("pytest")
        QtWidgets = pytest.importorskip("PyQt5.QtWidgets")
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

        file_menu = QtWidgets.QMenu("File")
        export_menu = file_menu.addMenu("Export Image As")
        export_menu.addAction("PNG...")
        menu_bar = type("Bar", (), {"_menudict": {"File": file_menu}})()

        called = []
        assert menu.add_to_qt_menu(menu_bar, lambda: called.append("pdf")) is True
        assert [a.text() for a in export_menu.actions()] == ["PNG...", "PDF..."]
        export_menu.actions()[-1].trigger()
        app.processEvents()
        assert called == ["pdf"]
        assert menu.add_to_qt_menu(menu_bar, lambda: called.append("again")) is True
        assert [a.text() for a in export_menu.actions()] == ["PNG...", "PDF..."]
