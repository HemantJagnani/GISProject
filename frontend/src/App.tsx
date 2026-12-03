import { useEffect, useMemo, useRef, useState } from 'react';
import { WORKSPACES } from './data/catalog';
import {
  useAtlasManifest,
  useReachPayload,
  useResearchAtlas,
  useResponseExercise,
} from './hooks/useFloodData';
import type {
  BasemapKey,
  ModelOverlayKey,
  ReachEventData,
  ReachKey,
  WorkspaceId,
} from './types/flood';
import { AtlasHeader } from './components/shell/AtlasHeader';
import { StateNotice } from './components/ui/AtlasPrimitives';
import { OverviewView } from './components/views/OverviewView';
import { FloodAtlasWorkbench } from './components/views/FloodAtlasWorkbench';
import { ResearchFindingsView } from './components/views/ResearchFindingsView';
import { ResponseWorkbench } from './components/views/ResponseWorkbench';
import { MethodologyView } from './components/views/MethodologyView';

export default function App() {
  const { manifest, error: manifestError } = useAtlasManifest();
  const { atlas, loading: atlasLoading, error: atlasError } = useResearchAtlas();

  const [activeWorkspace, setActiveWorkspace] = useState<WorkspaceId>('overview');
  const [currentReach, setCurrentReach] = useState<ReachKey>('kalpi');
  const [currentEvent, setCurrentEvent] = useState<string>('2023');
  const [currentModel, setCurrentModel] = useState<ModelOverlayKey>('morph_ens');
  const [basemap, setBasemap] = useState<BasemapKey>('sat');
  const [episodeNotice, setEpisodeNotice] = useState<string | null>(null);

  const mainRef = useRef<HTMLElement | null>(null);

  const reachesList = useMemo(() => {
    if (manifest?.reaches?.length) return manifest.reaches;
    if (atlas?.study_reaches?.length) {
      return atlas.study_reaches.map((r) => ({
        key: r.key,
        shortLabel: r.shortLabel,
        station: r.station,
      }));
    }
    return [];
  }, [manifest, atlas]);

  useEffect(() => {
    if (!reachesList.length) return;
    if (!reachesList.some((r) => r.key === currentReach)) {
      setCurrentReach(reachesList[0].key);
    }
  }, [reachesList, currentReach]);

  const { data: reachPayload, loading: reachLoading, error: reachError } =
    useReachPayload(currentReach);

  // Maintain valid event mapping during async loads
  const availableEvents: Record<string, ReachEventData> = useMemo(() => {
    if (reachPayload?.key === currentReach) {
      return reachPayload.events;
    }
    const stub: Record<string, ReachEventData> = {};
    if (atlas) {
      for (const ep of atlas.episodes) {
        if (ep.reach === currentReach) {
          stub[ep.event_key] = {
            label: ep.episode_label,
            sar_png: '',
            pos_cells: ep.radar_positive_cells,
            pos_ha: ep.possible_water_ha,
            prevalence: ep.prevalence_pct,
            metrics: null,
            curves: null,
          };
        }
      }
    }
    return stub;
  }, [reachPayload, atlas, currentReach]);

  const resolvedEvent = useMemo(() => {
    const keys = Object.keys(availableEvents);
    if (!keys.length) return currentEvent;
    if (keys.includes(currentEvent)) return currentEvent;
    if (reachPayload?.key === currentReach && reachPayload.default_event) {
      return reachPayload.default_event;
    }
    return keys[keys.length - 1];
  }, [availableEvents, currentEvent, reachPayload, currentReach]);

  useEffect(() => {
    if (resolvedEvent && resolvedEvent !== currentEvent) {
      setCurrentEvent(resolvedEvent);
    }
  }, [resolvedEvent, currentEvent]);

  // Guard overlay model when switching to a reach lacking AHP or 2D depth
  useEffect(() => {
    if (reachPayload?.key !== currentReach) return;
    if (!reachPayload.overlays[currentModel]) {
      setCurrentModel('morph_ens');
    }
  }, [reachPayload, currentReach, currentModel]);

  const {
    exercise,
    loading: exerciseLoading,
    error: exerciseError,
  } = useResponseExercise(currentReach, resolvedEvent, activeWorkspace === 'response');

  function handleSelectReach(nextReach: ReachKey, explicitReason?: string) {
    if (nextReach === currentReach && !explicitReason) return;
    const prevEventLabel = availableEvents[resolvedEvent]?.label ?? currentEvent;
    setCurrentReach(nextReach);

    const meta = atlas?.study_reaches.find((r) => r.key === nextReach);
    if (meta) {
      if (!meta.event_keys.includes(currentEvent) && meta.event_keys.length > 0) {
        const fallbackKey = meta.event_keys.includes('2023')
          ? '2023'
          : meta.event_keys[meta.event_keys.length - 1];
        const fallbackLabel =
          atlas?.episodes.find((e) => e.reach === nextReach && e.event_key === fallbackKey)
            ?.episode_label ?? fallbackKey;
        setCurrentEvent(fallbackKey);
        setEpisodeNotice(
          `${prevEventLabel} is unavailable for ${meta.shortLabel} — switched to ${fallbackLabel}.`
        );
      } else {
        setEpisodeNotice(explicitReason ?? null);
      }

      if (!meta.overlays_available[currentModel]) {
        setCurrentModel('morph_ens');
      }
    } else if (explicitReason) {
      setEpisodeNotice(explicitReason);
    }
  }

  function handleSelectEvent(evKey: string) {
    setCurrentEvent(evKey);
    setEpisodeNotice(null);
  }

  function handleSelectEpisode(nextReach: ReachKey, nextEvent: string) {
    setCurrentReach(nextReach);
    setCurrentEvent(nextEvent);
    setEpisodeNotice(null);
    const meta = atlas?.study_reaches.find((r) => r.key === nextReach);
    if (meta && !meta.overlays_available[currentModel]) {
      setCurrentModel('morph_ens');
    }
  }

  function handleNavigate(ws: WorkspaceId) {
    setActiveWorkspace(ws);
    mainRef.current?.scrollTo({ top: 0 });
    window.scrollTo({ top: 0 });
  }

  const workspaceMeta = WORKSPACES.find((w) => w.id === activeWorkspace);
  const showContextBar = activeWorkspace !== 'methodology';
  const showEventSelector = activeWorkspace !== 'methodology';

  if ((manifestError || atlasError) && !atlas) {
    return (
      <div className="page-container">
        <StateNotice
          title="Atlas datasets failed to load"
          message={manifestError || atlasError || 'Unknown data loading error.'}
          tone="danger"
        />
      </div>
    );
  }

  return (
    <div className={`atlas-shell ${workspaceMeta?.mapDriven ? 'map-locked' : 'doc-scroll'}`}>
      <AtlasHeader
        activeWorkspace={activeWorkspace}
        onSelectWorkspace={handleNavigate}
        reaches={reachesList}
        studyReaches={atlas?.study_reaches}
        currentReach={currentReach}
        onSelectReach={handleSelectReach}
        events={availableEvents}
        currentEvent={resolvedEvent}
        onSelectEvent={handleSelectEvent}
        showContextBar={showContextBar}
        showEventSelector={showEventSelector}
        episodeNotice={episodeNotice}
        onDismissNotice={() => setEpisodeNotice(null)}
      />

      <main ref={mainRef} className="atlas-main">
        {activeWorkspace === 'overview' &&
          (atlas ? (
            <OverviewView
              atlas={atlas}
              currentReach={currentReach}
              currentEvent={resolvedEvent}
              onSelectReach={handleSelectReach}
              onSelectEpisode={(r, ev) => {
                handleSelectEpisode(r, ev);
                handleNavigate('atlas');
              }}
              onNavigate={handleNavigate}
            />
          ) : (
            <div className="page-container">
              <StateNotice
                title={atlasLoading ? 'Loading Lower Yamuna Flood Atlas…' : 'Initializing workspace'}
                message="Reading study corridor index, archived episodes, and evaluation benchmarks."
              />
            </div>
          ))}

        {activeWorkspace === 'atlas' && (
          <FloodAtlasWorkbench
            atlas={atlas}
            reach={reachPayload}
            loading={reachLoading}
            error={reachError}
            currentEvent={resolvedEvent}
            currentModel={currentModel}
            onSelectModel={setCurrentModel}
            basemap={basemap}
            onSelectBasemap={setBasemap}
            onOpenFindings={() => handleNavigate('findings')}
          />
        )}

        {activeWorkspace === 'findings' &&
          (atlas ? (
            <ResearchFindingsView
              atlas={atlas}
              reach={reachPayload}
              currentReach={currentReach}
              currentEvent={resolvedEvent}
            />
          ) : (
            <div className="page-container">
              <StateNotice
                title="Loading research benchmarks…"
                message="Preparing inspection-budget evaluations, Hamirpur tributary results, and optical audits."
              />
            </div>
          ))}

        {activeWorkspace === 'response' && (
          <ResponseWorkbench
            atlas={atlas}
            reach={reachPayload}
            exercise={exercise}
            loading={exerciseLoading}
            error={exerciseError}
            currentReach={currentReach}
            currentEvent={resolvedEvent}
            basemap={basemap}
            onSelectBasemap={setBasemap}
            onSelectReach={handleSelectReach}
          />
        )}

        {activeWorkspace === 'methodology' &&
          (atlas ? (
            <MethodologyView
              atlas={atlas}
              onSelectEpisode={(r, ev) => {
                handleSelectEpisode(r, ev);
                handleNavigate('atlas');
              }}
            />
          ) : (
            <div className="page-container">
              <StateNotice
                title="Loading methodology reference…"
                message="Fetching study grid dimensions, historical pass inventory, and sensor audits."
              />
            </div>
          ))}
      </main>
    </div>
  );
}
