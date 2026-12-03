import { useEffect, useState } from 'react';
import { AnalyticsPanel } from './components/AnalyticsPanel';
import { ExposureCard } from './components/ExposureCard';
import { FloodMap } from './components/FloodMap';
import { LegendCard } from './components/LegendCard';
import { PixelProbeCard } from './components/PixelProbeCard';
import { SidebarControls } from './components/SidebarControls';
import { TopNavbar } from './components/TopNavbar';
import { useAtlasManifest, useReachPayload } from './hooks/useFloodData';
import type { BasemapKey, ModelOverlayKey, ProbeResult, ReachKey } from './types/flood';

export default function App() {
  const { manifest, error: manifestErr } = useAtlasManifest();
  const [currentReach, setCurrentReach] = useState<ReachKey>('kalpi');
  const { data: reachData, loading, error: reachErr } = useReachPayload(currentReach);

  const [currentEvent, setCurrentEvent] = useState<string>('2023');
  const [currentModel, setCurrentModel] = useState<ModelOverlayKey>('morph_ens');
  const [basemap, setBasemap] = useState<BasemapKey>('sat');
  const [opacity, setOpacity] = useState<number>(0.78);
  const [layers, setLayers] = useState({
    sar: true,
    rivers: true,
    priority: false,
    roads: true,
    facilities: true,
  });
  const [stageEnabled, setStageEnabled] = useState<boolean>(false);
  const [stageIndex, setStageIndex] = useState<number>(1);
  const [showAnalytics, setShowAnalytics] = useState<boolean>(false);
  const [probeResult, setProbeResult] = useState<ProbeResult | null>(null);

  useEffect(() => {
    if (!reachData) return;
    setCurrentEvent(reachData.default_event);
    setStageEnabled(false);
    setProbeResult(null);
    if (!reachData.overlays[currentModel]) {
      setCurrentModel('morph_ens');
    }
  }, [reachData]);

  const handleToggleLayer = (key: keyof typeof layers) => {
    setLayers((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleJumpStage = (targetStageM: number) => {
    const frames = reachData?.stage_sim?.frames;
    if (!frames) return;
    let bestIdx = 0;
    let bestDiff = 1e9;
    frames.forEach((fr, idx) => {
      const d = Math.abs(fr.stage_m - targetStageM);
      if (d < bestDiff) {
        bestDiff = d;
        bestIdx = idx;
      }
    });
    setStageIndex(bestIdx);
    setStageEnabled(true);
  };

  const reachesNav = manifest?.reaches ?? [
    { key: 'agra', shortLabel: 'Agra', title: 'Agra', station: '001-LYDAGRA' },
    { key: 'bateshwar', shortLabel: 'Bateshwar', title: 'Bateshwar', station: '033-LYDAGRA' },
    { key: 'etawah', shortLabel: 'Etawah', title: 'Etawah', station: '002-LYDAGRA' },
    { key: 'auraiya', shortLabel: 'Auraiya', title: 'Auraiya', station: '005-LYDAGRA' },
    { key: 'kalpi', shortLabel: 'Kalpi', title: 'Kalpi', station: '006-LYDAGR' },
    { key: 'hamirpur', shortLabel: 'Hamirpur (Betwa)', title: 'Hamirpur', station: '016-LYDAGRA' },
  ];

  return (
    <div className="app-shell">
      <TopNavbar
        reaches={reachesNav}
        currentReach={currentReach}
        onSelectReach={(r) => setCurrentReach(r)}
        events={reachData?.events ?? {}}
        currentEvent={currentEvent}
        onSelectEvent={(ev) => setCurrentEvent(ev)}
        basemap={basemap}
        onSelectBasemap={(bm) => setBasemap(bm)}
        showAnalytics={showAnalytics}
        onToggleAnalytics={() => setShowAnalytics((v) => !v)}
      />

      <main className="workspace">
        <FloodMap
          reach={reachData}
          currentEvent={currentEvent}
          currentModel={currentModel}
          basemap={basemap}
          opacity={opacity}
          layers={layers}
          stageEnabled={stageEnabled}
          stageIndex={stageIndex}
          onProbe={setProbeResult}
        />

        <aside className="left-drawer glass">
          {(manifestErr || reachErr) && (
            <div className="card" style={{ borderColor: '#ef4444', color: '#fecaca', fontSize: 12 }}>
              Error loading static data: {manifestErr || reachErr}. Run{' '}
              <code>python -m analysis.build_all_reaches_map</code> from the repo root.
            </div>
          )}

          {loading || !reachData ? (
            <div className="card" style={{ fontSize: 12, color: 'var(--muted)' }}>
              Loading {currentReach} reach telemetry &amp; raster overlays...
            </div>
          ) : (
            <>
              <SidebarControls
                reach={reachData}
                currentModel={currentModel}
                onSelectModel={setCurrentModel}
                opacity={opacity}
                onChangeOpacity={setOpacity}
                layers={layers}
                onToggleLayer={handleToggleLayer}
                stageEnabled={stageEnabled}
                onToggleStage={setStageEnabled}
                stageIndex={stageIndex}
                onChangeStageIndex={setStageIndex}
                onJumpStage={handleJumpStage}
              />

              <ExposureCard
                reach={reachData}
                currentEvent={currentEvent}
                onOpenAnalytics={() => setShowAnalytics(true)}
              />

              <LegendCard currentModel={currentModel} />
            </>
          )}
        </aside>

        {!showAnalytics && <PixelProbeCard probeResult={probeResult} />}

        {showAnalytics && reachData && (
          <AnalyticsPanel
            manifest={manifest}
            reach={reachData}
            currentEvent={currentEvent}
            onClose={() => setShowAnalytics(false)}
          />
        )}
      </main>
    </div>
  );
}
