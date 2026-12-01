import { X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";

interface Props {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** When false, Escape and the backdrop do not close the dialog. */
  dismissible?: boolean;
}

export function Modal({ open, title, onClose, children, dismissible = true }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    // jsdom has no showModal(); the dialog then renders with the `open` attribute below.
    if (open && !d.open && typeof d.showModal === "function") d.showModal();
  }, [open]);

  if (!open) return null;
  return (
    <dialog
      ref={ref}
      open={typeof HTMLDialogElement.prototype.showModal !== "function" || undefined}
      aria-labelledby="modal-title"
      aria-modal="true"
      onCancel={(e) => {
        e.preventDefault();
        if (dismissible) onClose();
      }}
      onClick={(e) => {
        if (dismissible && e.target === ref.current) onClose();
      }}
      className="m-auto w-[min(34rem,calc(100vw-2rem))] border border-rule bg-surface p-0 text-text shadow-2xl backdrop:bg-black/55"
    >
      <div className="flex items-center justify-between border-b border-border px-5 py-4">
        <h2 id="modal-title" className="text-lg font-bold tracking-tight">
          {title}
        </h2>
        {dismissible && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Mbyll"
            className="p-1.5 text-muted hover:bg-surface-2 hover:text-text"
          >
            <X className="size-5" />
          </button>
        )}
      </div>
      <div className="px-5 py-4">{children}</div>
    </dialog>
  );
}
