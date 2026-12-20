# -*- coding: utf-8 -*-
"""Integrate a ``File -> Export Image As -> PDF...`` entry into PyMOL.

PyMOL builds its application menu from ``pymol._gui.PyMOLDesktopGUI.get_menudata``
for both the Qt and the Tk GUI. Legacy plugins receive a ``pmgapp`` object in
``__init_plugin__`` after the menus have been created, so this module:

1. patches the nested submenu of the live menu bar (Tk ``Pmw.MenuBar`` or Qt
   ``QMenu`` reached through ``app.menuBar._menudict['File']``), and
2. wraps ``PyMOLDesktopGUI.get_menudata`` so the entry is also present if menus
   are rebuilt or created after plugin initialization.

Every operation checks for an existing ``PDF...`` entry and is safe to call more
than once.
"""

from __future__ import annotations

from typing import Any, Callable

PDF_MENU_LABEL = "PDF..."
FILE_MENU_LABEL = "File"
EXPORT_IMAGE_MENU_LABEL = "Export Image As"
TK_EXPORT_IMAGE_PATH = f"{FILE_MENU_LABEL}/{EXPORT_IMAGE_MENU_LABEL}"


def open_pdf_export_dialog() -> None:
    """Menu callback: open the Vector PDF Exporter dialog."""
    from .gui import launch_dialog

    launch_dialog()


def _clean_label(text: Any) -> str:
    return str(text).replace("&", "").strip()


def inject_pdf_into_menudata(
    menudata: Any, callback: Callable[[], None] = open_pdf_export_dialog
) -> bool:
    """Append ``PDF...`` to ``File -> Export Image As`` inside PyMOL menu data.

    ``menudata`` uses PyMOL's toolkit-independent format:
    ``[('menu', 'File', [('menu', 'Export Image As', [('command', 'PNG...', cb), ...]), ...]), ...]``.
    Returns True when the target submenu was found.
    """
    if not isinstance(menudata, (list, tuple)):
        return False
    found = False
    for top in menudata:
        if not (isinstance(top, (list, tuple)) and len(top) >= 3 and top[0] == "menu"):
            continue
        if _clean_label(top[1]) != FILE_MENU_LABEL:
            continue
        items = top[2]
        if not isinstance(items, list):
            continue
        for entry in items:
            if not (
                isinstance(entry, (list, tuple))
                and len(entry) >= 3
                and entry[0] == "menu"
                and _clean_label(entry[1]) == EXPORT_IMAGE_MENU_LABEL
            ):
                continue
            submenu = entry[2]
            if not isinstance(submenu, list):
                continue
            found = True
            exists = False
            for index, item in enumerate(submenu):
                if (
                    isinstance(item, (list, tuple))
                    and len(item) >= 2
                    and item[0] == "command"
                    and _clean_label(item[1]) == PDF_MENU_LABEL
                ):
                    exists = True
                    # Rebind to the current plugin's callback so a leftover
                    # entry from an older installed copy cannot open stale code.
                    submenu[index] = ("command", PDF_MENU_LABEL, callback)
            if not exists:
                submenu.append(("command", PDF_MENU_LABEL, callback))
    return found


def patch_menudata(callback: Callable[[], None] = open_pdf_export_dialog) -> bool:
    """Wrap ``PyMOLDesktopGUI.get_menudata`` so PDF... is included in menus."""
    try:
        from pymol import _gui  # type: ignore
    except Exception:
        return False
    gui_cls = getattr(_gui, "PyMOLDesktopGUI", None)
    if gui_cls is None:
        return False
    original = gui_cls.get_menudata
    if getattr(original, "_pymol_vector_pdf_patched", False):
        if getattr(original, "_pymol_vector_pdf_rebindable", False):
            # Same implementation loaded again (e.g. reinstall/reload): point
            # the existing wrapper at the current callback.
            original._pymol_vector_pdf_callback = callback  # type: ignore[attr-defined]
            return True
        # Wrapper installed by an older plugin version: wrap it once so the
        # PDF... entry is rebound to this plugin's callback.
    else:
        original_callback = getattr(original, "_pymol_vector_pdf_callback", callback)

    def get_menudata(self, *args, **kwargs):
        data = original(self, *args, **kwargs)
        try:
            inject_pdf_into_menudata(data, get_menudata._pymol_vector_pdf_callback)
        except Exception:
            pass
        return data

    get_menudata._pymol_vector_pdf_patched = True  # type: ignore[attr-defined]
    get_menudata._pymol_vector_pdf_rebindable = True  # type: ignore[attr-defined]
    if getattr(original, "_pymol_vector_pdf_patched", False):
        get_menudata._pymol_vector_pdf_callback = callback  # type: ignore[attr-defined]
    else:
        get_menudata._pymol_vector_pdf_callback = original_callback  # type: ignore[attr-defined]
    get_menudata.__name__ = "get_menudata"
    gui_cls.get_menudata = get_menudata
    return True


def _find_tk_submenu(menu_bar: Any, path: str):
    """Return the live Tk submenu for ``path`` when it can be inspected."""
    # Pmw.MenuBar names submenu components ``<path>-menu``; plain Tk wrappers
    # may expose the path itself, so try both spellings.
    for component_name in (f"{path}-menu", path):
        try:
            candidate = menu_bar.component(component_name)
        except Exception:
            candidate = None
        if candidate is not None and hasattr(candidate, "index"):
            return candidate
    return None


def _tk_pdf_entry_index(submenu: Any, label: str):
    """Return the index of the ``label`` command in a Tk submenu, or None."""
    try:
        end = submenu.index("end")
        if end is None:
            return None
        for index in range(int(end) + 1):
            try:
                if submenu.type(index) in ("command", "cascade", "checkbutton", "radiobutton"):
                    if _clean_label(submenu.entrycget(index, "label")) == label:
                        return index
            except Exception:
                continue
    except Exception:
        return None
    return None


def _tk_submenu_has_pdf(menu_bar: Any, path: str, label: str) -> bool:
    """Return True if the live Tk submenu already contains ``label``."""
    submenu = _find_tk_submenu(menu_bar, path)
    if submenu is None:
        return False
    return _tk_pdf_entry_index(submenu, label) is not None


def add_to_tk_menu(
    menu_bar: Any, callback: Callable[[], None] = open_pdf_export_dialog
) -> bool:
    """Add or rebind ``PDF...`` in the live Tk ``File/Export Image As`` submenu."""
    submenu = _find_tk_submenu(menu_bar, TK_EXPORT_IMAGE_PATH)
    if submenu is not None:
        existing = _tk_pdf_entry_index(submenu, PDF_MENU_LABEL)
        if existing is not None:
            # Rebind an entry left by an older loaded copy of the plugin.
            try:
                submenu.entryconfigure(existing, command=callback)
                return True
            except Exception:
                pass
            try:
                submenu.delete(existing)
            except Exception:
                # Opaque test doubles / menus without mutation support: keep
                # the existing entry rather than creating a duplicate label.
                return True
    try:
        menu_bar.addmenuitem(
            TK_EXPORT_IMAGE_PATH,
            "command",
            "Export the current view as a vector PDF",
            label=PDF_MENU_LABEL,
            command=callback,
        )
        return True
    except Exception:
        return False


def find_qt_export_image_menu(menu_bar: Any):
    """Return the Qt ``QMenu`` for ``File -> Export Image As`` if available."""
    menudict = getattr(menu_bar, "_menudict", None)
    if not isinstance(menudict, dict):
        return None
    file_menu = menudict.get(FILE_MENU_LABEL)
    if file_menu is None:
        return None
    try:
        actions = list(file_menu.actions())
    except Exception:
        return None
    for action in actions:
        try:
            submenu = action.menu()
        except Exception:
            submenu = None
        if submenu is not None and _clean_label(action.text()) == EXPORT_IMAGE_MENU_LABEL:
            return submenu
    return None


def add_to_qt_menu(
    menu_bar: Any, callback: Callable[[], None] = open_pdf_export_dialog
) -> bool:
    """Add or rebind ``PDF...`` in the live Qt ``File -> Export Image As`` submenu."""
    export_menu = find_qt_export_image_menu(menu_bar)
    if export_menu is None:
        return False

    def trigger(_checked: bool = False) -> None:
        callback()

    existing = None
    try:
        for action in export_menu.actions():
            if _clean_label(action.text()) == PDF_MENU_LABEL:
                existing = action
                break
    except Exception:
        return False

    if existing is not None:
        # A menu entry left by an older loaded copy must call this plugin's
        # callback, not the stale dialog/worker from the old installation.
        disconnected = False
        removed = False
        try:
            existing.triggered.disconnect()
            disconnected = True
        except Exception:
            pass
        try:
            export_menu.removeAction(existing)
            removed = True
            try:
                existing.deleteLater()
            except Exception:
                pass
        except Exception:
            pass
        if disconnected and not removed:
            try:
                existing.triggered.connect(trigger)
                return True
            except Exception:
                pass
        if not disconnected and not removed:
            # Opaque test doubles / toolkits without mutation support: keep
            # the single existing entry instead of creating a duplicate.
            return True

    try:
        # Works with PyQt5, PyQt6, PySide2 and PySide6.
        export_menu.addAction(PDF_MENU_LABEL, trigger)
        return True
    except Exception:
        pass
    try:
        from pymol.Qt import QtGui  # type: ignore

        qaction = QtGui.QAction(PDF_MENU_LABEL, export_menu)
        qaction.triggered.connect(trigger)
        export_menu.addAction(qaction)
        return True
    except Exception:
        return False


def install_export_menu(app: Any = None, menu_bar: Any = None) -> bool:
    """Install the PDF... entry into the live File -> Export Image As menu.

    Returns True if the entry was added or already present. Safe to call in
    headless sessions (returns False when no GUI menu bar exists).
    """
    patch_menudata()
    if menu_bar is None and app is not None:
        menu_bar = getattr(app, "menuBar", None)
    if menu_bar is None:
        try:
            from pymol import plugins  # type: ignore

            pmgapp = plugins.get_pmgapp()
            menu_bar = getattr(pmgapp, "menuBar", None) if pmgapp is not None else None
        except Exception:
            menu_bar = None
    if menu_bar is None:
        return False
    if getattr(menu_bar, "_menudict", None) is not None:
        return add_to_qt_menu(menu_bar)
    return add_to_tk_menu(menu_bar)
