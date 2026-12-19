# -*- coding: utf-8 -*-
"""Smoke test for the Tk dialog: builds the UI, clicks Export, checks the PDF."""

from __future__ import annotations

import pytest

from pdf_checks import open_document
from pymol_vector_pdf import gui


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def test_tk_dialog_exports_pdf(pymol_cmd, examples_data, tmp_path, monkeypatch):
    tkinter = pytest.importorskip("tkinter")
    from tkinter import messagebox

    try:
        probe = tkinter.Tk()
        probe.destroy()
    except tkinter.TclError as exc:  # pragma: no cover - no display
        pytest.skip(f"Tk display is unavailable: {exc}")

    pymol_cmd.reinitialize()
    pymol_cmd.load(str(examples_data / "1CRN.pdb"), "crambin")
    pymol_cmd.hide("everything")
    pymol_cmd.show("sticks", "crambin")
    pymol_cmd.orient("crambin")
    pymol_cmd.bg_color("white")
    pymol_cmd.set("opaque_background", 1)
    pymol_cmd.label("resi 10 and name CA", '"CYS 10"')  # no label_color -> PDF black

    captured = {"info": [], "error": [], "asked": []}

    def fake_showinfo(title, message, **kwargs):
        captured["info"].append((title, message))
        return "ok"

    def fake_showerror(title, message, **kwargs):
        captured["error"].append((title, message))
        return "ok"

    def fake_askyesno(title, message, **kwargs):
        captured["asked"].append((title, message))
        return True

    monkeypatch.setattr(messagebox, "showinfo", fake_showinfo)
    monkeypatch.setattr(messagebox, "showerror", fake_showerror)
    monkeypatch.setattr(messagebox, "askyesno", fake_askyesno)
    monkeypatch.setattr(gui, "desktop_directory", lambda: tmp_path)

    real_tk = tkinter.Tk

    class AutoTk(real_tk):
        def mainloop(self, n=0):
            def click_export():
                for widget in _walk(self):
                    try:
                        if widget.winfo_class() == "TButton" and widget.cget("text") == "Export PDF":
                            self.after(50, widget.invoke)
                            break
                    except Exception:
                        continue
                self.after(15000, self.destroy)  # safety timeout

            def finish():
                if self.winfo_exists():
                    self.destroy()

            self.after(100, click_export)

            # Destroy shortly after the export callback has completed.
            def watch():
                if captured["info"] or captured["error"]:
                    self.after(100, finish)
                else:
                    self.after(100, watch)

            self.after(150, watch)
            super().mainloop(n)

    monkeypatch.setattr(tkinter, "Tk", AutoTk)
    gui._run_tk_dialog()

    assert not captured["error"], captured["error"]
    assert len(captured["info"]) == 1
    output = tmp_path / "pymol_vector.pdf"
    assert output.is_file() and output.stat().st_size > 5000
    doc = open_document(output)
    assert doc.page_count == 1
    assert len(doc[0].get_images(full=True)) == 0
    assert len(doc[0].get_drawings()) > 0
    # Simplified dialog keeps editable labels on; unset label colour -> black.
    spans = [
        span
        for block in doc[0].get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for span in line.get("spans", [])
        if span["text"].strip()
    ]
    assert any(span["text"].strip() == "CYS 10" for span in spans)
    assert next(span["color"] for span in spans if span["text"].strip() == "CYS 10") == 0x000000
    doc.close()
    assert "Vector paths:" in captured["info"][0][1]
