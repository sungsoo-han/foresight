import { useEffect, useRef, type ReactNode } from "react";

/** Native <dialog>: focus trapping, Esc to close, and a backdrop for free. */
export function Dialog({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} className={`dialog ${wide ? "wide" : ""}`} onClose={onClose} aria-label={title}>
      <div className="dialog-head">
        <h2 className="dialog-title">{title}</h2>
        <button className="btn" onClick={onClose} aria-label="Close">Close</button>
      </div>
      <div className="dialog-body">{children}</div>
    </dialog>
  );
}
