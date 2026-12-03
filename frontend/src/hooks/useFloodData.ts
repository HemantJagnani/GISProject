import { useEffect, useState } from 'react';
import type {
  AtlasManifest,
  ReachKey,
  ReachPayload,
  ResearchAtlasPayload,
  ResponseExercise,
  ResponseGeometryPayload,
} from '../types/flood';

let manifestCache: AtlasManifest | null = null;
let researchCache: ResearchAtlasPayload | null = null;
const reachCache: Partial<Record<ReachKey, ReachPayload>> = {};
const exerciseCache: Record<string, ResponseExercise> = {};
const geomCache: Record<string, ResponseGeometryPayload> = {};

export function useAtlasManifest() {
  const [manifest, setManifest] = useState<AtlasManifest | null>(manifestCache);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (manifestCache) {
      setManifest(manifestCache);
      return;
    }
    let active = true;
    fetch('/data/manifest.json')
      .then((r) => {
        if (!r.ok) throw new Error(`Failed to load manifest (${r.status})`);
        return r.json() as Promise<AtlasManifest>;
      })
      .then((data) => {
        manifestCache = data;
        if (active) setManifest(data);
      })
      .catch((err) => {
        if (active) setError(String(err));
      });
    return () => {
      active = false;
    };
  }, []);

  return { manifest, error };
}

export function useResearchAtlas() {
  const [atlas, setAtlas] = useState<ResearchAtlasPayload | null>(researchCache);
  const [loading, setLoading] = useState<boolean>(!researchCache);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (researchCache) {
      setAtlas(researchCache);
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    fetch('/data/research-atlas.json')
      .then((r) => {
        if (!r.ok) throw new Error(`Failed to load research atlas (${r.status})`);
        return r.json() as Promise<ResearchAtlasPayload>;
      })
      .then((data) => {
        researchCache = data;
        if (active) {
          setAtlas(data);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setError(String(err));
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return { atlas, loading, error };
}

export function useReachPayload(reachKey: ReachKey) {
  const [data, setData] = useState<ReachPayload | null>(reachCache[reachKey] ?? null);
  const [loading, setLoading] = useState<boolean>(!reachCache[reachKey]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const cached = reachCache[reachKey];
    if (cached) {
      setData(cached);
      setLoading(false);
      setError(null);
      return;
    }

    let active = true;
    setLoading(true);
    setError(null);
    fetch(`/data/reaches/${reachKey}.json`)
      .then((r) => {
        if (!r.ok) throw new Error(`Failed to load reach ${reachKey} (${r.status})`);
        return r.json() as Promise<ReachPayload>;
      })
      .then((payload) => {
        reachCache[reachKey] = payload;
        if (active) {
          setData(payload);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setError(String(err));
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [reachKey]);

  return { data: data?.key === reachKey ? data : null, loading, error };
}

export function useResponseExercise(reachKey: ReachKey, eventKey: string, enabled: boolean) {
  const cacheKey = `${reachKey}-${eventKey}`;
  const [exercise, setExercise] = useState<ResponseExercise | null>(
    enabled ? exerciseCache[cacheKey] ?? null : null
  );
  const [loading, setLoading] = useState<boolean>(enabled && !exerciseCache[cacheKey]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!enabled || !reachKey || !eventKey) {
      return;
    }
    const cached = exerciseCache[cacheKey];
    if (cached) {
      setExercise(cached);
      setLoading(false);
      setError(null);
      return;
    }
    setExercise(null);
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetch(`/data/response/${cacheKey}.json`, { signal: controller.signal })
      .then((r) => {
        if (!r.ok) throw new Error(`Archived inspection exercise unavailable (${r.status})`);
        return r.json() as Promise<ResponseExercise>;
      })
      .then((payload) => {
        exerciseCache[cacheKey] = payload;
        if (!controller.signal.aborted) {
          setExercise(payload);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(String(err));
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [reachKey, eventKey, cacheKey, enabled]);

  const syncedExercise =
    exercise && exercise.reach === reachKey && exercise.event === eventKey ? exercise : null;
  return { exercise: syncedExercise, loading, error };
}

export function useResponseGeometry(reachKey: ReachKey, eventKey: string, enabled: boolean) {
  const cacheKey = `${reachKey}-${eventKey}`;
  const [geom, setGeom] = useState<ResponseGeometryPayload | null>(
    enabled ? geomCache[cacheKey] ?? null : null
  );

  useEffect(() => {
    if (!enabled || !reachKey || !eventKey) {
      return;
    }
    const cached = geomCache[cacheKey];
    if (cached) {
      setGeom(cached);
      return;
    }
    setGeom(null);
    const controller = new AbortController();
    fetch(`/data/response-geom/${cacheKey}.json`, { signal: controller.signal })
      .then((r) => (r.ok ? (r.json() as Promise<ResponseGeometryPayload>) : null))
      .then((payload) => {
        if (payload && !controller.signal.aborted) {
          geomCache[cacheKey] = payload;
          setGeom(payload);
        }
      })
      .catch(() => {
        /* Fallback gracefully to computed UTM-projected polygon in FloodMap */
      });
    return () => controller.abort();
  }, [reachKey, eventKey, cacheKey, enabled]);

  return geom && geom.reach === reachKey && geom.event === eventKey ? geom : null;
}
