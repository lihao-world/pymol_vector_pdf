# PyMOL script example for the Vector PDF Exporter plugin.
#
# Run from the repository root inside PyMOL with:
#   @examples/example.pml
# or headless from a terminal in the project environment:
#   .venv\Scripts\pymol.exe -cq examples/example.pml
#   pymol -cq examples/example.pml             # Linux / macOS
#
# The output is examples/output/ubiquitin-example.pdf (a new file and the
# showcase PDFs in examples/output are not overwritten).

# In GUI sessions the plugin is already loaded. For headless command-line
# sessions started outside the PyMOL startup folder, make sure the plugin
# package can be imported (pip install -e . or copy it into pmg_tk\startup).
python
from pymol import cmd as _pymol_cmd
if "pdf" not in _pymol_cmd.keyword:
    try:
        import pymol_vector_pdf  # noqa: F401  (registers pdf / vector_pdf)
    except Exception as _exc:
        print(" Vector PDF Exporter is not loaded:", _exc)
python end

load examples/data/1UBQ.pdb, ubiquitin
hide everything, all
show cartoon, ubiquitin
spectrum count, rainbow, ubiquitin, byres=1
set ray_shadows, 0
set antialias, 2
bg_color white
set opaque_background, on
orient ubiquitin
zoom ubiquitin, 2

# Optional residue labels: real, editable PDF text by default.
# With no label_color set, PDF labels are black. Setting label_color uses
# that exact RGB value (for example red is output as pure RGB red).
label resi 10 and name CA, "Gly 10"
set label_color, red, resi 10 and name CA
label resi 20 and name CA, "Asp 20"
set label_color, blue, resi 20 and name CA
set label_size, 20

# Export the current view as a true vector PDF (no embedded raster images).
# PNG-style command: pdf filename [, width [, height [, dpi [, ray]]]]
# Height omitted (or height=0) follows the current PyMOL viewport aspect ratio.
pdf examples/output/ubiquitin-example.pdf, width=2400, dpi=300, detail=fine, background=white, ray=0, editable_text=1, quiet=0
