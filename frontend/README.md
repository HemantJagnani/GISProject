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

## Archived response exercises

The atlas starts on the July 2023 Kalpi inspection exercise. Reach and episode selectors load an inspection queue for each of the twelve archived reach-events. Search by settlement name and select a location to zoom to its 500 m search area. Population estimates use WorldPop 2023 counts apportioned by overlap area. Sites are approximate GeoNames points. Circles can overlap, so adding their population estimates could double-count residents. Practice checks, including manually reported shelter status and capacity, are stored by reach and episode in the current browser. Import merges newer reports for the same exercise. The download contains all places, while the printable checklist includes the first eight, the selected site, and sites with reports.

Choose **Explore maps** for the six-reach research atlas and **How well did this work?** for the historical inspection-budget chart. Rebuild the exercise data from the repository root with `python -m analysis.build_kalpi_response` followed by `python -m analysis.build_response_queues`.

**Show modeled access** opens the Kalpi road exercise. Compare the baseline road geometry with closures simulated at different gauge levels. The model highlights excluded baseline segments and draws dashed connectors for the unmapped gaps to the two checkpoints. Kalpi Tehsil is a candidate destination with unverified shelter status. Rebuild routing before rebuilding the response data with `python -m analysis.network_evacuation_routing` in the QGIS Python environment.

**Compare roads to another place** works with the archived road graph in any reach. It compares the shortest mapped route with a route that excludes road segments touching that event’s radar detections. Dashed approaches flag straight-line gaps to the graph. Routing treats archived roads as bidirectional and estimates graph connectivity. Field teams need to confirm road rules, passability, and destination status.

Open **Local shelters and protection works** to import a supplied inventory. Each asset needs a unique ID, name, kind (`Shelter`, `Embankment`, or `Drainage crossing`), coordinates in latitude/longitude order, source, check date, and reported status. The optional `availableSpaces` field records shelter capacity. Imported shelters become candidate routing destinations. To share this separate inventory with another device, reuse the source file. Example schema with illustrative values:

```json
{
  "reach": "kalpi",
  "assets": [
    {
      "id": "district-shelter-01",
      "name": "Example shelter",
      "kind": "Shelter",
      "center": [26.14, 79.75],
      "source": "Replace with the district or field-team source",
      "checkedOn": "2026-12-04",
      "status": "Unverified",
      "availableSpaces": 0
    }
  ]
}
```

### Response data sources

- Population is [WorldPop Global2 R2025A v1](https://hub.worldpop.org/doi/10.5258/SOTON/WP00839), CC BY 4.0. The six small GeoTIFFs were requested from the [WorldPop raster API](https://api.worldpop.org/v3/documentation) using a rectangular polygon per reach, year 2023 and 100 m resolution. The request bounds are recorded in the response builder. The exposure estimate allocates each source cell's population by its area overlapping the radar detections. It is suppressed for partial radar coverage.
- Named settlement points come from the filtered [GeoNames India export](https://download.geonames.org/export/dump/IN.zip), CC BY 4.0. The two legacy Kalpi points come from the routing exercise.
- Road and facility layers use [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The snapshots represent mapped features. A road overlapping radar detections is a field inspection candidate. The preparedness card reports cells and intersections appearing in at least two archived observations.
