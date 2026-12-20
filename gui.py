# -*- coding: utf-8 -*-
"""Optional GUI front-ends (Qt for PyMOL Qt builds, Tk otherwise).

Both front-ends share :func:`parse_form_values` and call the same core export
pipeline as the ``vector_pdf`` command, so GUI and command-line exports are
identical. GUI toolkits are imported lazily so headless use never requires a
display or extra dependencies.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .core import (
    DEFAULT_BACKGROUND,
    DEFAULT_DETAIL,
    DEFAULT_DPI,
    DEFAULT_EDITABLE_TEXT,
    DEFAULT_RAY,
    DEFAULT_SUPERSAMPLE,
    DEFAULT_WIDTH,
    export_vector_pdf,
    parse_bool,
    recommended_height,
    resolve_output_path,
    validate_dimensions,
    validate_dpi,
    validate_supersample,
    viewport_size,
)
from .tracer import DETAIL_NAMES, normalize_detail


@dataclass
class FormValues:
    """Raw string values collected from a dialog form."""

    filename: str
    width: str
    height: str
    dpi: str
    detail: str = DEFAULT_DETAIL
    background: str = DEFAULT_BACKGROUND
    ray: bool = DEFAULT_RAY
    keep_work: bool = False
    supersample: str = f"{DEFAULT_SUPERSAMPLE}"
    editable_text: bool = DEFAULT_EDITABLE_TEXT


def desktop_directory() -> Path:
    """Return the user's Desktop folder (honours Windows folder redirection)."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            buffer = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # CSIDL_DESKTOPDIRECTORY = 0x0010
            hr = ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buffer)
            if hr == 0 and buffer.value:
                candidate = Path(buffer.value)
                if candidate.is_dir():
                    return candidate
        except Exception:
            pass
    for candidate in (Path.home() / "Desktop", Path.home() / "桌面"):
        if candidate.is_dir():
            return candidate
    return Path.home()


def default_output_path() -> str:
    """Return the initial output path shown in dialogs (Desktop/pymol_vector.pdf)."""
    return str(desktop_directory() / "pymol_vector.pdf")


def format_size_hint(width: Any, height: Any, dpi: Any) -> str:
    """Format the physical page size for live feedback in dialogs."""
    try:
        w, h = validate_dimensions(width, height)
        d = validate_dpi(dpi)
    except ValueError as exc:
        return str(exc)
    return (
        f"{w / d:.2f} x {h / d:.2f} in "
        f"({w / d * 2.54:.2f} x {h / d * 2.54:.2f} cm)"
    )


def parse_form_values(values: FormValues) -> dict[str, Any]:
    """Validate dialog values and return keyword arguments for export_vector_pdf."""
    width, height = validate_dimensions(values.width, values.height)
    dpi = validate_dpi(values.dpi)
    detail = normalize_detail(values.detail)
    supersample = validate_supersample(values.supersample)
    output_path = resolve_output_path(values.filename)
    background = (values.background or "").strip() or DEFAULT_BACKGROUND
    ray = parse_bool(values.ray, "ray")
    keep_work = parse_bool(values.keep_work, "keep_work")
    editable_text = parse_bool(values.editable_text, "editable_text")
    return {
        "filename": str(output_path),
        "width": width,
        "height": height,
        "dpi": dpi,
        "detail": detail,
        "background": background,
        "ray": ray,
        "supersample": supersample,
        "editable_text": editable_text,
        "keep_work": keep_work,
    }


def _run_export_from_form(values: FormValues):
    kwargs = parse_form_values(values)
    return export_vector_pdf(**kwargs)


# ---------------------------------------------------------------------------
# Tk front-end (default PyMOL open-source GUI)
# ---------------------------------------------------------------------------


def _run_tk_dialog():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("Vector PDF Exporter")
    root.resizable(False, False)

    style = ttk.Style(root)
    if "vista" in style.theme_names():
        style.theme_use("vista")
    elif "clam" in style.theme_names():
        style.theme_use("clam")

    initial_viewport = viewport_size()
    initial_height = recommended_height(DEFAULT_WIDTH, initial_viewport)
    aspect_syncing = {"on": False}
    filename_var = tk.StringVar(value=default_output_path())
    width_var = tk.StringVar(value=str(DEFAULT_WIDTH))
    height_var = tk.StringVar(value=str(initial_height))
    dpi_var = tk.StringVar(value=f"{DEFAULT_DPI:g}")
    detail_var = tk.StringVar(value=DEFAULT_DETAIL)
    supersample_var = tk.StringVar(value=f"{DEFAULT_SUPERSAMPLE}x")
    ray_var = tk.BooleanVar(value=DEFAULT_RAY)
    keep_var = tk.BooleanVar(value=False)
    size_var = tk.StringVar(value=format_size_hint(DEFAULT_WIDTH, initial_height, DEFAULT_DPI))
    status_var = tk.StringVar(value="Ready.")

    outer = ttk.Frame(root, padding=14)
    outer.grid(row=0, column=0, sticky="nsew")

    header = ttk.Label(
        outer,
        text="Export the current PyMOL view as a vector PDF",
        font=("Segoe UI", 11, "bold") if os.name == "nt" else ("TkDefaultFont", 11, "bold"),
    )
    header.grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(
        outer,
        text="100% vector paths, no embedded raster images. All visible representations are included.",
        foreground="#555555",
    ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 10))

    form = ttk.Frame(outer)
    form.grid(row=2, column=0, columnspan=3, sticky="ew")

    ttk.Label(form, text="Output PDF").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
    output_entry = ttk.Entry(form, textvariable=filename_var, width=54)
    output_entry.grid(row=0, column=1, columnspan=2, sticky="ew", pady=4)

    def browse():
        current = filename_var.get().strip() or default_output_path()
        chosen = filedialog.asksaveasfilename(
            parent=root,
            title="Save vector PDF as",
            defaultextension=".pdf",
            initialdir=os.path.dirname(os.path.abspath(current)) or os.getcwd(),
            initialfile=os.path.basename(current),
            filetypes=[("PDF document", "*.pdf"), ("All files", "*.*")],
        )
        if chosen:
            filename_var.set(chosen)

    ttk.Button(form, text="Browse...", command=browse, width=10).grid(
        row=0, column=3, sticky="e", padx=(8, 0), pady=4
    )

    ttk.Label(form, text="Width (px)").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
    width_spin = ttk.Spinbox(
        form, from_=64, to=12000, increment=100, textvariable=width_var, width=10
    )
    width_spin.grid(row=1, column=1, sticky="w", pady=4)

    ttk.Label(form, text="Height (px)").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=4)
    height_spin = ttk.Spinbox(
        form, from_=64, to=12000, increment=100, textvariable=height_var, width=10
    )
    height_spin.grid(row=2, column=1, sticky="w", pady=4)
    ttk.Label(form, text="follows the window aspect when width changes", foreground="#555555").grid(
        row=2, column=2, columnspan=2, sticky="w", padx=(12, 0), pady=4
    )

    ttk.Label(form, text="Resolution (DPI)").grid(row=3, column=0, sticky="w", padx=(0, 8), pady=4)
    dpi_spin = ttk.Spinbox(
        form, from_=36, to=2400, increment=25, textvariable=dpi_var, width=10
    )
    dpi_spin.grid(row=3, column=1, sticky="w", pady=4)
    ttk.Label(form, textvariable=size_var, foreground="#555555").grid(
        row=3, column=2, columnspan=2, sticky="w", padx=(12, 0), pady=4
    )

    ttk.Label(form, text="Detail").grid(row=4, column=0, sticky="w", padx=(0, 8), pady=4)
    detail_box = ttk.Combobox(
        form,
        textvariable=detail_var,
        values=DETAIL_NAMES,
        state="readonly",
        width=10,
    )
    detail_box.grid(row=4, column=1, sticky="w", pady=4)
    ttk.Label(
        form,
        text="compact = smaller  |  balanced = medium  |  fine = recommended  |  ultra = maximum",
        foreground="#555555",
    ).grid(row=4, column=2, columnspan=2, sticky="w", padx=(12, 0), pady=4)

    ttk.Label(form, text="Supersample").grid(row=5, column=0, sticky="w", padx=(0, 8), pady=4)
    supersample_box = ttk.Combobox(
        form,
        textvariable=supersample_var,
        values=("1x", "2x", "3x"),
        state="readonly",
        width=10,
    )
    supersample_box.grid(row=5, column=1, sticky="w", pady=4)
    ttk.Label(
        form,
        text="1x = fast (default)  |  2x / 3x = extra fine labels and thin sticks (slower)",
        foreground="#555555",
    ).grid(row=5, column=2, columnspan=2, sticky="w", padx=(12, 0), pady=4)

    ray_check = ttk.Checkbutton(
        form,
        text="Ray-trace before tracing (optional; lighting/shadows differ slightly from the window)",
        variable=ray_var,
    )
    ray_check.grid(row=7, column=0, columnspan=4, sticky="w", pady=(8, 2))
    keep_check = ttk.Checkbutton(
        form,
        text="Keep intermediate PNG and SVG next to the PDF",
        variable=keep_var,
    )
    keep_check.grid(row=8, column=0, columnspan=4, sticky="w", pady=(0, 4))

    def update_size_hint(*_args):
        size_var.set(format_size_hint(width_var.get(), height_var.get(), dpi_var.get()))

    def sync_height_to_aspect(*_args):
        if aspect_syncing["on"]:
            return
        aspect_syncing["on"] = True
        try:
            height_var.set(str(recommended_height(width_var.get(), initial_viewport)))
        finally:
            aspect_syncing["on"] = False

    for var in (width_var, height_var, dpi_var):
        var.trace_add("write", update_size_hint)
    width_var.trace_add("write", sync_height_to_aspect)

    status_label = ttk.Label(
        outer,
        textvariable=status_var,
        foreground="#1f5f99",
        wraplength=640,
        justify="left",
    )
    status_label.grid(row=3, column=0, columnspan=3, sticky="w", pady=(10, 8))

    buttons = ttk.Frame(outer)
    buttons.grid(row=4, column=0, columnspan=3, sticky="e")

    def do_export():
        values = FormValues(
            filename=filename_var.get(),
            width=width_var.get(),
            height=height_var.get(),
            dpi=dpi_var.get(),
            detail=detail_var.get(),
            ray=bool(ray_var.get()),
            keep_work=bool(keep_var.get()),
            supersample=supersample_var.get(),
        )
        try:
            target = resolve_output_path(values.filename)
            if target.exists() and not messagebox.askyesno(
                "Overwrite existing PDF?",
                f"{target}\n\nalready exists. Overwrite it?",
                parent=root,
            ):
                return
            export_button.config(state="disabled")
            status_var.set("Rendering in PyMOL, tracing vectors and writing the PDF...")
            root.config(cursor="watch")
            root.update()
            result = _run_export_from_form(values)
        except Exception as exc:  # surfaced to the user, never silently swallowed
            status_var.set(f"Export failed: {exc}")
            messagebox.showerror("Vector PDF export failed", str(exc), parent=root)
            return
        finally:
            export_button.config(state="normal")
            root.config(cursor="")
            root.update_idletasks()

        print(result.summary())
        status_var.set(
            f"Done: {result.path_count} vector paths, {result.text_count} editable text labels, "
            f"{result.pdf_bytes / 1024.0:.1f} KiB, 0 raster images -> {result.output}"
        )
        messagebox.showinfo("Vector PDF exported", result.summary(), parent=root)

    export_button = ttk.Button(buttons, text="Export PDF", command=do_export)
    export_button.grid(row=0, column=0, padx=(0, 8))
    close_button = ttk.Button(buttons, text="Close", command=root.destroy)
    close_button.grid(row=0, column=1)

    root.bind("<Return>", lambda _event: do_export())
    root.bind("<Escape>", lambda _event: root.destroy())
    root.protocol("WM_DELETE_WINDOW", root.destroy)

    root.update_idletasks()
    window_w = max(root.winfo_reqwidth(), 680)
    window_h = root.winfo_reqheight()
    x = max(0, (root.winfo_screenwidth() - window_w) // 2)
    y = max(0, (root.winfo_screenheight() - window_h) // 3)
    root.geometry(f"{window_w}x{window_h}+{x}+{y}")
    output_entry.focus_set()
    root.mainloop()


# ---------------------------------------------------------------------------
# Qt front-end (PyMOL builds with Qt / PySide / PyQt)
# ---------------------------------------------------------------------------


def _run_qt_dialog():
    from pymol.Qt import QtWidgets  # type: ignore

    def enum(name: str):
        holder = getattr(QtWidgets.QMessageBox, "StandardButton", QtWidgets.QMessageBox)
        return getattr(holder, name)

    parent = None
    try:
        from pymol.gui import get_qtwindow  # type: ignore

        parent = get_qtwindow()
    except Exception:
        parent = None

    dialog = QtWidgets.QDialog(parent)
    dialog.setWindowTitle("Vector PDF Exporter")
    dialog.setModal(True)

    layout = QtWidgets.QVBoxLayout(dialog)
    title = QtWidgets.QLabel("Export the current PyMOL view as a vector PDF")
    title.setStyleSheet("font-weight: 600; font-size: 11pt;")
    layout.addWidget(title)
    subtitle = QtWidgets.QLabel(
        "100% vector paths, no embedded raster images. All visible representations are included."
    )
    subtitle.setStyleSheet("color: #555555;")
    layout.addWidget(subtitle)

    form = QtWidgets.QFormLayout()
    layout.addLayout(form)

    output_edit = QtWidgets.QLineEdit(default_output_path())
    browse_button = QtWidgets.QPushButton("Browse...")
    output_row = QtWidgets.QHBoxLayout()
    output_row.addWidget(output_edit)
    output_row.addWidget(browse_button)
    form.addRow("Output PDF", output_row)

    initial_viewport = viewport_size()
    aspect_syncing = {"on": False}
    width_spin = QtWidgets.QSpinBox()
    width_spin.setRange(64, 12000)
    width_spin.setSingleStep(100)
    width_spin.setValue(DEFAULT_WIDTH)
    width_spin.setSuffix(" px")
    form.addRow("Width", width_spin)

    height_spin = QtWidgets.QSpinBox()
    height_spin.setRange(64, 12000)
    height_spin.setSingleStep(100)
    height_spin.setValue(recommended_height(DEFAULT_WIDTH, initial_viewport))
    height_spin.setSuffix(" px")
    height_spin.setToolTip(
        "Initial height follows the current PyMOL viewport aspect ratio so the export keeps "
        "the window framing. It is recalculated when Width changes; edit it for a fixed frame."
    )
    form.addRow("Height", height_spin)

    dpi_spin = QtWidgets.QSpinBox()
    dpi_spin.setRange(36, 2400)
    dpi_spin.setSingleStep(25)
    dpi_spin.setValue(int(DEFAULT_DPI))
    dpi_spin.setSuffix(" dpi")
    form.addRow("Resolution", dpi_spin)

    size_label = QtWidgets.QLabel()
    size_label.setStyleSheet("color: #555555;")
    form.addRow("Page size", size_label)

    detail_combo = QtWidgets.QComboBox()
    detail_combo.addItems(list(DETAIL_NAMES))
    detail_combo.setCurrentText(DEFAULT_DETAIL)
    detail_combo.setToolTip(
        "compact = smaller, balanced = medium, fine = recommended, ultra = maximum fidelity"
    )
    form.addRow("Detail", detail_combo)

    supersample_combo = QtWidgets.QComboBox()
    supersample_combo.addItems(["1x", "2x", "3x"])
    supersample_combo.setCurrentText(f"{DEFAULT_SUPERSAMPLE}x")
    supersample_combo.setToolTip(
        "Render and trace at N x resolution (1x fast, 2x/3x extra detail), then scale onto the same page size"
    )
    form.addRow("Supersample", supersample_combo)

    ray_check = QtWidgets.QCheckBox(
        "Ray-trace before tracing (optional; lighting/shadows differ slightly from the window)"
    )
    ray_check.setChecked(DEFAULT_RAY)
    layout.addWidget(ray_check)
    keep_check = QtWidgets.QCheckBox("Keep intermediate PNG and SVG next to the PDF")
    layout.addWidget(keep_check)

    status_label = QtWidgets.QLabel("Ready.")
    status_label.setWordWrap(True)
    status_label.setStyleSheet("color: #1f5f99;")
    layout.addWidget(status_label)

    button_row = QtWidgets.QHBoxLayout()
    button_row.addStretch(1)
    export_button = QtWidgets.QPushButton("Export PDF")
    export_button.setDefault(True)
    close_button = QtWidgets.QPushButton("Close")
    button_row.addWidget(export_button)
    button_row.addWidget(close_button)
    layout.addLayout(button_row)

    def update_size_hint(*_args):
        size_label.setText(
            format_size_hint(width_spin.value(), height_spin.value(), dpi_spin.value())
        )

    def width_changed(*_args):
        if not aspect_syncing["on"]:
            aspect_syncing["on"] = True
            try:
                height_spin.setValue(recommended_height(width_spin.value(), initial_viewport))
            finally:
                aspect_syncing["on"] = False
        update_size_hint()

    def height_changed(*_args):
        update_size_hint()

    width_spin.valueChanged.connect(width_changed)
    height_spin.valueChanged.connect(height_changed)
    dpi_spin.valueChanged.connect(update_size_hint)
    update_size_hint()

    def browse():
        current = output_edit.text().strip() or default_output_path()
        chosen, _selected = QtWidgets.QFileDialog.getSaveFileName(
            dialog,
            "Save vector PDF as",
            current,
            "PDF document (*.pdf);;All files (*)",
        )
        if chosen:
            output_edit.setText(chosen)

    def do_export():
        values = FormValues(
            filename=output_edit.text(),
            width=str(width_spin.value()),
            height=str(height_spin.value()),
            dpi=str(dpi_spin.value()),
            detail=detail_combo.currentText(),
            ray=bool(ray_check.isChecked()),
            keep_work=bool(keep_check.isChecked()),
            supersample=supersample_combo.currentText(),
        )
        try:
            target = resolve_output_path(values.filename)
            if target.exists():
                reply = QtWidgets.QMessageBox.question(
                    dialog,
                    "Overwrite existing PDF?",
                    f"{target}\n\nalready exists. Overwrite it?",
                    enum("Yes") | enum("No"),
                    enum("No"),
                )
                if reply != enum("Yes"):
                    return
            export_button.setEnabled(False)
            status_label.setText("Rendering in PyMOL, tracing vectors and writing the PDF...")
            QtWidgets.QApplication.processEvents()
            result = _run_export_from_form(values)
        except Exception as exc:  # surfaced to the user
            status_label.setText(f"Export failed: {exc}")
            QtWidgets.QMessageBox.critical(dialog, "Vector PDF export failed", str(exc))
            return
        finally:
            export_button.setEnabled(True)

        print(result.summary())
        status_label.setText(
            f"Done: {result.path_count} vector paths, {result.text_count} editable text labels, "
            f"{result.pdf_bytes / 1024.0:.1f} KiB, 0 raster images -> {result.output}"
        )
        QtWidgets.QMessageBox.information(dialog, "Vector PDF exported", result.summary())

    browse_button.clicked.connect(browse)
    export_button.clicked.connect(do_export)
    close_button.clicked.connect(dialog.reject)
    output_edit.returnPressed.connect(do_export)

    exec_fn = getattr(dialog, "exec", None) or getattr(dialog, "exec_", None)
    return exec_fn()


def launch_dialog() -> None:
    """Open the Vector PDF Exporter dialog using the best available toolkit."""
    use_qt = False
    try:
        from pymol import plugins  # type: ignore

        use_qt = bool(getattr(plugins, "HAVE_QT", False))
    except Exception:
        use_qt = False

    if use_qt:
        try:
            _run_qt_dialog()
            return
        except ImportError:
            pass
    _run_tk_dialog()
