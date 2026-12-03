import { useEffect, useRef, useState } from 'react';
import type { AtlasManifest, ReachKey, ReachPayload } from '../types/flood';

export function useAtlasManifest() {
  const [manifest, setManifest] = useState<AtlasManifest | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetch('/data/manifest.json')
      .then((r) => {
        if (!r.ok) throw new Error(`Failed to load manifest (${r.status})`);
        return r.json() as Promise<AtlasManifest>;
      })
      .then((data) => {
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

export function useReachPayload(reachKey: ReachKey) {
  const cacheRef = useRef<Partial<Record<ReachKey, ReachPayload>>>({});
  const [data, setData] = useState<ReachPayload | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const cached = cacheRef.current[reachKey];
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
        cacheRef.current[reachKey] = payload;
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

  return { data, loading, error };
}
