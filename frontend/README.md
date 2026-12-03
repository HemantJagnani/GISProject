# Lower Yamuna Flood Intelligence Atlas — React + Vite Frontend

A clean, modular, static-data React + TypeScript + Vite frontend for the Lower Yamuna Flood Mapping project (**no backend required**).

## Structure

- `public/data/` — Static JSON & PNG assets exported by `python -m analysis.build_all_reaches_map`
- `src/types/flood.ts` — TypeScript definitions for reaches, models, curves, probes, and facilities
- `src/hooks/useFloodData.ts` — Static fetch + in-memory cache hooks for `/data/manifest.json` and `/data/reaches/<reach>.json`
- `src/components/TopNavbar.tsx` — Reach switcher, flood episode switcher, basemap selector, Analytics toggle
- `src/components/SidebarControls.tsx` — 6-model switcher, opacity slider, vector toggles, Kalpi CWC Stage Simulator
- `src/components/FloodMap.tsx` — Leaflet map canvas & interactive click-anywhere pixel probe
- `src/components/AnalyticsPanel.tsx` — Recharts interactive visualizations:
  - ROC Curves & ROC-AUC comparison
  - Precision-Recall Curves & Average Precision (AP) vs prevalence
  - Equal-Area Budget Recall Curves (1, 2, 5, 10, 20 km²)
  - 12-Event Cross-Reach Summary, Stage-Hybrid totals, and LightGBM feature importances
- `src/components/ExposureCard.tsx`, `LegendCard.tsx`, `PixelProbeCard.tsx`

## Run Locally

```powershell
# 1. Refresh static data assets (optional if already exported)
python -m analysis.build_all_reaches_map

# 2. Install & start dev server (from frontend/)
cd frontend
npm install
npm run dev
```

Open the printed `http://localhost:5173` URL in your browser. For a production build, run `npm run build` and `npm run preview`.
