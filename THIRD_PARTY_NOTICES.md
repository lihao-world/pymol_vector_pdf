# Third-Party Notices

This project (PyMOL Vector PDF Exporter) is licensed under the MIT License; see
[`LICENSE`](LICENSE).

## Bundled: VTracer 1.0.0 (Windows x86-64 runtime)

The release plugin ZIP bundles the VTracer Python extension for 64-bit Windows
(`src/pymol_vector_pdf/_vendor/vtracer/vtracer.pyd`, wheel tag `cp38-abi3`).

- Project: VTracer — https://github.com/visioncortex/vtracer
- Python bindings: https://pypi.org/project/vtracer/ (version 1.0.0)
- License: MIT (the package metadata also offers MIT OR Apache-2.0; the
  upstream repository `LICENSE` is MIT)
- Copyright: Copyright (c) 2024 TSANG, Hao Fung

The bundled license text is also shipped next to the binary at
`src/pymol_vector_pdf/_vendor/vtracer/LICENSE.txt`:

```text
Copyright (c) 2024 TSANG, Hao Fung

Permission is hereby granted, free of charge, to any
person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the
Software without restriction, including without
limitation the rights to use, copy, modify, merge,
publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software
is furnished to do so, subject to the following
conditions:

The above copyright notice and this permission notice
shall be included in all copies or substantial portions
of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF
ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED
TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT
SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY
CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR
IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
DEALINGS IN THE SOFTWARE.
```

On non-Windows platforms, or when the bundled binary cannot be loaded, the
plugin uses a separately installed `vtracer` Python package instead; that
package is not bundled with this project.

## Not bundled: PyMOL

This project is a plugin for PyMOL Open-Source
(https://github.com/schrodinger/pymol-open-source) and does not redistribute
PyMOL binaries. PyMOL is developed and maintained by Schrödinger, LLC; PyMOL
names and trademarks belong to their respective owners.

## Example data

The structures in `examples/data/` (1CRN, 1UBQ, 4HHB) come from the RCSB
Protein Data Bank and are available under CC0 1.0.
