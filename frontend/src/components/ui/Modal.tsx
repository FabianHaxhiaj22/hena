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
      className="m-auto w-[min(32rem,calc(100vw-2rem))] rounded-xl border border-border bg-surface p-0 text-text shadow-xl backdrop:bg-black/50"
    >
      <div className="flex items-center justify-between border-b border-border px-5 py-4">
        <h2 id="modal-title" className="text-base font-semibold">
          {title}
        </h2>
        {dismissible && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Mbyll"
            className="rounded-md p-1 text-muted hover:bg-surface-2"
          >
            <X className="size-4" />
          </button>
        )}
      </div>
      <div className="px-5 py-4">{children}</div>
    </dialog>
  );
}
