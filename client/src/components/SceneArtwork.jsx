import React, { useEffect, useState } from 'react';
import { apiHeaders } from '../apiHeaders';
import harbor from '../../../docs/design/artwork/the-open-road/stoneglass-harbor.png';

/** Optional, cached artwork only. Never waits for or invokes a generation service. */
export default function SceneArtwork({ location, refreshKey, starterId }) {
  const [art, setArt] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    let url;
    setArt(null);
    if (location) (async () => {
      try {
        const res = await fetch('/api/v2/assets/scene', { headers: apiHeaders(), signal: controller.signal });
        if (!res.ok) return;
        const state = await res.json();
        if (!state.digest || state.location !== location) return;
        const img = await fetch(`/api/v2/assets/image/${encodeURIComponent(state.digest)}`, { headers: apiHeaders(), signal: controller.signal });
        if (!img.ok) return;
        const blob = await img.blob();
        if (!controller.signal.aborted) { url = URL.createObjectURL(blob); setArt({ url, location }); }
      } catch (err) {
        // Missing artwork must never interrupt the story; errors are visible in the workshop.
        if (err.name !== 'AbortError') console.warn('Scene artwork unavailable:', err.message);
      }
    })();
    return () => { controller.abort(); if (url) URL.revokeObjectURL(url); };
  }, [location, refreshKey]);
  const src = art?.location === location ? art.url : starterId === 'open_road' && location === 'Stoneglass Harbor' ? harbor : null;
  return src && <img className="scene-artwork" src={src} alt={`Illustration of ${location}`} />;
}
