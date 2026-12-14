import { useEffect, useId, useRef } from 'react';

interface ConfirmPanelProps {
  message: string;
  confirmLabel: string;
  danger: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

/** Inline confirmation; focus goes to the safe choice (cancel). */
export function ConfirmPanel({ message, confirmLabel, danger, onConfirm, onCancel }: ConfirmPanelProps) {
  const messageId = useId();
  const cancelRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    cancelRef.current?.focus();
  }, [message]);

  return (
    <div role="alertdialog" aria-label="Confirmation" aria-describedby={messageId} className="confirm">
      <p id={messageId}>{message}</p>
      <div className="actions">
        <button type="button" className={`button ${danger ? 'button-danger' : 'button-primary'}`} onClick={onConfirm}>
          {confirmLabel}
        </button>
        <button ref={cancelRef} type="button" className="button" onClick={onCancel}>
          Annuler
        </button>
      </div>
    </div>
  );
}
