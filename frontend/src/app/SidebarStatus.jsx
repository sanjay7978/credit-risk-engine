import { useEffect, useState } from 'react';

import { getChampion } from '../api/client';
import { normalizeChampion } from '../lib/champion';
import EngineStatus from './EngineStatus';

/**
 * Engine liveness plus the model and policy now serving. The champion is fetched only once the
 * sidebar has been opened (`load`), so a collapsed rail costs no extra request.
 */
export default function SidebarStatus({ load }) {
  const [champion, setChampion] = useState({ status: 'idle' });
  const shouldLoad = load && champion.status === 'idle';

  useEffect(() => {
    if (!shouldLoad) return undefined;
    const controller = new AbortController();
    getChampion({ signal: controller.signal })
      .then((raw) => setChampion({ status: 'ready', data: normalizeChampion(raw) }))
      .catch((error) => {
        if (error?.name !== 'AbortError') setChampion({ status: 'error' });
      });
    return () => controller.abort();
  }, [shouldLoad]);

  const data = champion.status === 'ready' ? champion.data : null;
  const policy = data?.manifest?.policy_version ?? data?.registry?.policy_version;
  return (
    <div className="rail-status" aria-label="Engine status">
      <EngineStatus />
      <dl className="rail-status__facts">
        <div><dt>Serving</dt><dd className="mono">{data?.bundleId ?? (champion.status === 'error' ? 'unavailable' : '…')}</dd></div>
        <div><dt>Policy</dt><dd className="mono">{policy ?? (champion.status === 'error' ? 'unavailable' : '…')}</dd></div>
      </dl>
    </div>
  );
}
