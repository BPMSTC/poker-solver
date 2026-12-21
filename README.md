# River Poker Solver

This repository builds a no-limit Texas hold'em river subgame solver, starting with Kuhn and Leduc poker for validation. Core algorithms include CFR, CFR+, external-sampling MCCFR, Fictitious Play, and DCFR. Python is the reference implementation; C++ targets performance.

## Repository Layout

- `python/` reference implementation (algorithms, games, CLI tooling).
- `cpp/` optimized C++ river solver.

Contributor guide: see `AGENTS.md`.

## Quick Start

Python (Kuhn/Leduc):

```sh
PYTHONPATH=python/src python -m cli.run_exploitability --game kuhn --algo cfr
```

Python (river defaults):

```sh
PYTHONPATH=python/src python -m cli.run_river_exploitability --algo cfr+
```

Optimized C++ (river defaults):

```sh
cmake -S cpp -B cpp/build
cmake --build cpp/build -j
./cpp/build/river_solver_optimized --algo cfr+ --iters 2000
```

## Web App (WebAssembly & GitHub Pages)

The pure C++17 solver also compiles to WebAssembly so the full interactive app runs in any modern browser with zero backend server and zero database.

Build and preview locally:

```sh
python scripts/build_site.py
python -m http.server -d dist 8000
```

Then open `http://localhost:8000` (and `/guide/user_guide.html` for the illustrated manual). On GitHub, `.github/workflows/deploy-pages.yml` automatically builds the WASM module and deploys `dist/` to GitHub Pages on pushes to `main`.

## Subgame JSON Format

GUI exports a JSON file that both C++ solvers can load with `--config`. Key fields:

```json
{
  "board": ["Ks", "Th", "7s", "4d", "2s"],
  "pot": 1000,
  "stack": 9500,
  "bet_sizes": [1.0],
  "include_all_in": true,
  "max_raises": 1000,
  "players": [
    {"hands": ["AsKd", "..."], "weights": [1.0, "..."]},
    {"hands": ["AsKd", "..."], "weights": [1.0, "..."]}
  ]
}
```

Advanced sizing arrays (`oop_first_bets`, `ip_first_bets`, `oop_first_raises`, `ip_first_raises`, `oop_next_raises`,
`ip_next_raises`) are optional and default to `bet_sizes` when omitted.

## Notes

- Defaults use a uniform range, board `Ks Th 7s 4d 2s`, pot 1000, stacks 9500, and bet sizes `0.5, 1.0` with all-in enabled.
- For subgames saved from the GUI, pass `--config path/to/subgame.json`.
