# AYAT Performance Benchmark

Measured on Windows 11 (host `15.69 GB` RAM; primary low-end target profile: Intel Core i5 3rd gen, `8 GB` RAM, `1 GB` GPU):

| Metric | Measured Value |
|---|---|
| `dist/AYAT/AYAT.exe` size | `12.91 MB` |
| `AYAT.exe` smoke-test RAM | `47.29 MB` |
| AYAT process-tree RAM (`resource_governor`) | `17.73 MB` (`0.0%` CPU) |
| Host system RAM snapshot | `88.0%` used (`1.88 GB` free) -> auto-selected `lightweight` mode |
| `pytest tests/` (`34` tests) | `6.88 s` |
| `test_ayat_hub_deep.py` (`10` tests) | `0.54 s` |
| `ayat_doctor.py --mode full` | `15.36 s` |
| Local awareness cold-start (`5` runs) | `8.36 s` – `15.13 s` (`4174–4784` chars) |
