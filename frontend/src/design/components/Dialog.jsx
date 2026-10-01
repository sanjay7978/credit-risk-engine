import { useEffect, useId, useRef } from 'react';

import Icon from './Icon';

/**
 * Modal dialog built on the native <dialog> element: the browser provides the focus trap
 * (inert background), Escape-to-close and top-layer stacking. This component adds focus
 * return to the opener, backdrop click to close, and labelled semantics.
 */
export default function Dialog({ open, onClose, title, description, footer, children }) {
  const ref = useRef(null);
  const opener = useRef(null);
  const titleId = useId();
  const descriptionId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      opener.current = document.activeElement;
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return undefined;
    const handleClose = () => {
      onClose?.();
      if (opener.current && typeof opener.current.focus === 'function') opener.current.focus();
    };
    dialog.addEventListener('close', handleClose);
    return () => dialog.removeEventListener('close', handleClose);
  }, [onClose]);

  return (
    <dialog
      ref={ref}
      className="ds-dialog"
      aria-labelledby={titleId}
      aria-describedby={description ? descriptionId : undefined}
      onClick={(event) => {
        // A click on the <dialog> element itself (not its panel) is a backdrop click.
        if (event.target === ref.current) ref.current.close();
      }}
    >
      <div className="ds-dialog__panel">
        <header className="ds-dialog__header">
          <div>
            <h2 id={titleId} className="ds-dialog__title">{title}</h2>
            {description && <p id={descriptionId} className="ds-dialog__description">{description}</p>}
          </div>
          <button type="button" className="ds-icon-button" aria-label="Close dialog" onClick={() => ref.current.close()}>
            <Icon name="close" size={16} />
          </button>
        </header>
        <div className="ds-dialog__body">{children}</div>
        {footer && <footer className="ds-dialog__footer">{footer}</footer>}
      </div>
    </dialog>
  );
}
