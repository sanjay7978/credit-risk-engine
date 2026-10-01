import { useCallback, useEffect, useRef, useState } from 'react';

import Icon from './Icon';
import { ToastContext } from './toastContext';

const TONE_ICON = { info: 'info', success: 'approve', warning: 'warning', error: 'reject' };
const DISMISS_AFTER_MS = 5000;

function Toast({ toast, onDismiss }) {
  const [leaving, setLeaving] = useState(false);
  const timer = useRef(null);

  const dismiss = useCallback(() => {
    setLeaving(true);
    setTimeout(() => onDismiss(toast.id), 180);
  }, [onDismiss, toast.id]);

  useEffect(() => {
    timer.current = setTimeout(dismiss, DISMISS_AFTER_MS);
    return () => clearTimeout(timer.current);
  }, [dismiss]);

  return (
    <div
      className={`ds-toast ds-toast--${toast.tone} ${leaving ? 'is-leaving' : ''}`}
      onMouseEnter={() => clearTimeout(timer.current)}
      onMouseLeave={() => { timer.current = setTimeout(dismiss, DISMISS_AFTER_MS); }}
    >
      <Icon name={TONE_ICON[toast.tone] ?? 'info'} size={18} />
      <div className="ds-toast__text">
        <div className="ds-toast__title">{toast.title}</div>
        {toast.message && <div className="ds-toast__message">{toast.message}</div>}
      </div>
      <button type="button" className="ds-icon-button" aria-label="Dismiss notification" onClick={dismiss}>
        <Icon name="close" size={14} />
      </button>
    </div>
  );
}

/**
 * Hosts notifications in a polite live region so they are announced without stealing
 * focus. Errors that block a task should be shown inline, not only as a toast.
 */
export default function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const nextId = useRef(1);

  const notify = useCallback(({ title, message, tone = 'info' }) => {
    const id = nextId.current++;
    setToasts((current) => [...current, { id, title, message, tone }]);
    return id;
  }, []);

  const remove = useCallback((id) => setToasts((current) => current.filter((t) => t.id !== id)), []);

  return (
    <ToastContext.Provider value={notify}>
      {children}
      <div className="ds-toast-region" role="status" aria-live="polite" aria-label="Notifications">
        {toasts.map((toast) => (
          <Toast key={toast.id} toast={toast} onDismiss={remove} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}
