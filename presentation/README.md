# Lower Yamuna Flood Intelligence Atlas — Presentation, Study & Viva Platform

Standalone academic presentation web application (`presentation/`) prepared for the B.Tech. Semester V GIS Final Course Evaluation (15 slides, 17:30 planned speaking time + 2:30 buffer before the 20:00 hard cutoff).

---

## 1. Quick Start

The presentation deck works **100% offline** (for slides, study notes, viva prep, figures, print backup, and Slide 14 offline demonstration fallback). For the **live interactive web atlas demonstration** on Slide 14, also run the separate Vite frontend server from `frontend/`.

### Option A — Serve Presentation + Live Atlas Together
Open two PowerShell terminals in the repository root:

```powershell
# Terminal 1: Start the Operational GIS Web Atlas (for Slide 14 live demo)
cd frontend
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

```powershell
# Terminal 2: Serve the repo root on static HTTP so relative evidence links & presentation/ work cleanly
python -m http.server 8000
```

Open **`http://127.0.0.1:8000/presentation/#present/1`** in Chromium / Edge / Chrome.
*(You can also open `presentation/index.html` directly via `file:///` offline; use HTTP for clean repo source preview links.)*

---

## 2. Setting Your Group Number Before Presenting

Because no group number appears in any submitted proposal or documentation file (`docs/GIS_Project_Proposal_Project2.tex`), Slide 1 defaults cleanly to `Group [Enter Group No.]`. Set it via either method:

1. **In the UI (Instant):** Go to **Team & Timing** (`#study/team`), type your Group Number in the setup box, and click **Apply to Slide 1** (persists automatically in `localStorage` for that browser).
2. **In Code (Permanent):** Edit line 1 of `presentation/opening.js`:
   ```js
   window.groupNumber = "04"; // example
   ```

*(You can also change the Slide 14 **Live Atlas URL** inside `#study/team` if using port `4173` or `4186` instead of `5173`.)*

---

## 3. Navigation, Rehearsal Timer & PDF Print Backup

| Control / Route | Purpose |
|---|---|
| `Presentation` (`#present/1`–`15`) | Clean 16:9 slide deck (`ArrowLeft/Right`, `PageUp/Down`, `Space`, `Home`, `End`) |
| `Fullscreen` button / `F` key | Hides browser header, bottom bar, and any presenter timer completely |
| `Timer` button / `T` key | Reveals/hides discrete rehearsal stopwatch (`00:00 / 17:30`) in footer only (hidden in Fullscreen & Print) |
| `Print / PDF` button | Exports clean 15-page landscape `1440×810` PDF slides (automatically strips Study/Viva/Buttons) |
| `Study Notes` (`#study/1`–`15`) | Complete A–K guide for every slide (concepts, math, figure guide, script, Q&As, traps, sources, priority) |
| `Team & Timing` (`#study/team`) | Speaker schedule (`Hemant 4:10`, `Aangir 5:15`, `Vraj 4:15`, `Ayush 3:50`), handoffs & cut-if-late plan |
| `Final Revision` (`#study/revision`) | 60-sec project summary, terms, 7 formulas, headline figures, viva traps, Top 20 Priority Questions |
| `Viva Prep` (`#viva`) | Searchable 8-domain Q&A bank anchored strictly to saved project outputs |

---

## 4. Regenerating Cartographic Maps & Benchmark Figures

All figures in `presentation/assets/` are generated deterministically from archived repository datasets without retraining models:

```powershell
# 1. Regenerate GDAL/pyproj/Matplotlib GeoTIFF maps (requires QGIS Python)
& 'C:\Program Files\QGIS 3.44.15/bin/python-qgis-ltr.bat' presentation/build_figures.py
python presentation/make_cover.py

# 2. Regenerate SVG vector diagrams & benchmark plots from JSON reports
node presentation/build_method_figures.cjs
```
