import React, { useEffect, useMemo, useState } from 'react';
import { API, apiRequest } from '../api';

export function getBgPrefs() {
  try {
    const raw = localStorage.getItem('aether_bg_prefs');
    if (raw) return JSON.parse(raw);
  } catch {
    // ignore
  }
  return { enabled: true, slideshow: true, reducedMotion: false, intensity: 'subtle' };
}

export function saveBgPrefs(prefs) {
  localStorage.setItem('aether_bg_prefs', JSON.stringify(prefs));
  window.dispatchEvent(new Event('aether-bg-prefs-changed'));
}

export default function BackgroundSystem({ page = 'dashboard' }) {
  const [items, setItems] = useState([]);
  const [config, setConfig] = useState({
    slideshow_duration_ms: 10000,
    transition_speed_ms: 2000,
    overlay_opacity: 0.68,
    blur_intensity_px: 18,
    animations_enabled: true,
  });
  const [index, setIndex] = useState(0);
  const [prefs, setPrefs] = useState(getBgPrefs);
  const [osReduced, setOsReduced] = useState(
    () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  );
  const [failedUrls, setFailedUrls] = useState({});

  async function loadActive() {
    try {
      const res = await apiRequest(`/api/v1/backgrounds/active?page=${encodeURIComponent(page)}`);
      if (res.items?.length) setItems(res.items);
      if (res.settings) setConfig(res.settings);
    } catch {
      // Fallback to local static scene if API unavailable
      setItems([
        {
          id: 'fallback-1',
          image_url: '/backgrounds/bg-01.svg',
          asset_type: 'image',
          display_name: 'Artificial Intelligence',
          animation_type: 'kenburns',
        },
      ]);
    }
  }

  useEffect(() => {
    loadActive();
    const onPrefs = () => setPrefs(getBgPrefs());
    const onBgUpdated = () => loadActive();
    window.addEventListener('aether-bg-prefs-changed', onPrefs);
    window.addEventListener('aether-bg-updated', onBgUpdated);

    const mq = window.matchMedia?.('(prefers-reduced-motion: reduce)');
    const onMq = (e) => setOsReduced(e.matches);
    mq?.addEventListener?.('change', onMq);

    return () => {
      window.removeEventListener('aether-bg-prefs-changed', onPrefs);
      window.removeEventListener('aether-bg-updated', onBgUpdated);
      mq?.removeEventListener?.('change', onMq);
    };
  }, [page]);

  // Preload next image only
  useEffect(() => {
    if (items.length <= 1) return;
    const nextItem = items[(index + 1) % items.length];
    if (nextItem && nextItem.asset_type !== 'video') {
      const img = new Image();
      img.src = nextItem.image_url.startsWith('/api/') ? API + nextItem.image_url : nextItem.image_url;
    }
  }, [index, items]);

  const animationsAllowed =
    prefs.enabled && config.animations_enabled && !prefs.reducedMotion && !osReduced;

  // Slideshow timer
  useEffect(() => {
    if (!prefs.enabled || !prefs.slideshow || items.length <= 1 || !animationsAllowed) return;
    const id = setInterval(() => {
      setIndex((i) => (i + 1) % items.length);
    }, config.slideshow_duration_ms || 10000);
    return () => clearInterval(id);
  }, [prefs.enabled, prefs.slideshow, items.length, config.slideshow_duration_ms, animationsAllowed]);

  const activeItem = items[index % Math.max(1, items.length)];
  const resolvedUrl = useMemo(() => {
    if (!activeItem) return '';
    if (failedUrls[activeItem.id]) return '/backgrounds/bg-01.svg';
    return activeItem.image_url.startsWith('/api/') ? API + activeItem.image_url : activeItem.image_url;
  }, [activeItem, failedUrls]);

  if (!prefs.enabled) return null;

  const overlayAlpha =
    prefs.intensity === 'cinematic' ? Math.max(0.32, (config.overlay_opacity || 0.68) - 0.22) : config.overlay_opacity || 0.68;

  return (
    <div className="bg-stage" aria-hidden="true">
      {activeItem && (
        activeItem.asset_type === 'video' && !failedUrls[activeItem.id] ? (
          <video
            key={activeItem.id}
            className={`bg-media ${animationsAllowed ? `anim-${activeItem.animation_type || 'kenburns'}` : ''}`}
            src={resolvedUrl}
            autoPlay
            loop
            muted
            playsInline
            onError={() => setFailedUrls((m) => ({ ...m, [activeItem.id]: true }))}
          />
        ) : (
          <img
            key={activeItem.id}
            className={`bg-media ${animationsAllowed ? `anim-${activeItem.animation_type || 'kenburns'}` : ''}`}
            style={{ transitionDuration: `${config.transition_speed_ms || 2000}ms` }}
            src={resolvedUrl}
            alt=""
            loading="eager"
            onError={() => setFailedUrls((m) => ({ ...m, [activeItem.id]: true }))}
          />
        )
      )}
      <div
        className="bg-gradient-overlay"
        style={{
          opacity: overlayAlpha,
          backdropFilter: `blur(${Math.min(8, Math.round((config.blur_intensity_px || 18) / 4))}px)`,
        }}
      />
      {animationsAllowed && <div className="bg-particles" />}
    </div>
  );
}
