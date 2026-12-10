"use client";
import type { ComponentProps, ReactNode } from "react";
import { useEffect, useRef } from "react";

export const Page = ({ title, actions, children }: { title: ReactNode; actions?: ReactNode; children: ReactNode }) => (
  <main className="mx-auto w-full max-w-[1600px] space-y-5 px-5 py-6">
    <div className="flex flex-wrap items-center gap-3">
      <h1 className="text-xl font-semibold">{title}</h1>
      <div className="ml-auto flex gap-2">{actions}</div>
    </div>
    {children}
  </main>
);

export const Card = ({ title, note, children, className = "" }: { title?: ReactNode; note?: ReactNode; children: ReactNode; className?: string }) => (
  <section className={`min-w-0 rounded-lg border border-line bg-panel p-4 ${className}`}>
    {title && <h2 className="font-medium">{title}</h2>}
    {note && <p className="mt-0.5 text-[13px] text-soft">{note}</p>}
    {(title || note) && <div className="h-3" />}
    {children}
  </section>
);

const KIND = {
  primary: "bg-accent text-black hover:brightness-110", plain: "border border-line hover:bg-raised",
  danger: "border border-bad text-bad hover:bg-raised",
};
export const Button = ({ kind = "plain", className = "", ...p }: ComponentProps<"button"> & { kind?: keyof typeof KIND }) => (
  <button type="button" {...p} className={`rounded-md px-3 py-1.5 font-medium disabled:cursor-not-allowed disabled:opacity-40 ${KIND[kind]} ${className}`} />
);

const TONE: Record<string, string> = {
  running: "text-accent", paused: "text-warn", done: "text-ok", failed: "text-bad", stopped: "text-warn", queued: "text-soft",
};
export const Chip = ({ children, tone = "text-soft", pulse = false }: { children: ReactNode; tone?: string; pulse?: boolean }) => (
  <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-line px-2.5 py-0.5 text-[13px] ${tone}`}>
    <span aria-hidden className={`size-1.5 rounded-full bg-current ${pulse ? "animate-pulse" : ""}`} />{children}
  </span>
);
export const StatusChip = ({ status }: { status: string }) => (
  <Chip tone={TONE[status]} pulse={status === "running"}>{status[0].toUpperCase() + status.slice(1)}</Chip>
);

export const Loading = ({ what }: { what: string }) => <p role="status" className="py-10 text-center text-soft">Loading {what}…</p>;
export const Problem = ({ error }: { error: unknown }) => (
  <p role="alert" className="rounded-lg border border-bad p-4 text-bad">{error instanceof Error ? error.message : "Something went wrong"}</p>
);
export const Empty = ({ children }: { children: ReactNode }) => <p className="py-10 text-center text-soft">{children}</p>;

export const Stat = ({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) => (
  <div className="min-w-0"><div className="text-[13px] text-soft">{label}</div>
    <div className="text-lg font-semibold tabular-nums">{value}</div>{note && <div className="text-[13px] text-soft">{note}</div>}</div>
);

export const Table = ({ head, children }: { head: ReactNode[]; children: ReactNode }) => (
  <div className="overflow-x-auto">
    <table className="w-full text-left tabular-nums [&_td]:border-t [&_td]:border-line [&_td]:px-3 [&_td]:py-2 [&_th]:px-3 [&_th]:py-2 [&_th]:font-normal [&_th]:text-soft">
      <thead><tr>{head.map((h, i) => <th key={i} scope="col">{h}</th>)}</tr></thead>
      <tbody>{children}</tbody>
    </table>
  </div>
);

export function Dialog({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { if (open) ref.current?.showModal(); else ref.current?.close(); }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-label={title} className="m-auto w-[30rem] max-w-[92vw] rounded-lg border border-line bg-panel p-5 text-ink backdrop:bg-black/60">
      <h2 className="mb-4 text-lg font-semibold">{title}</h2>{open && children}
    </dialog>
  );
}
export const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <label className="block space-y-1"><span className="text-[13px] text-soft">{label}</span>{children}</label>
);
export const input = "w-full rounded-md border border-line bg-page px-3 py-2";
export const Simulated = () => (
  <p className="rounded-lg border border-warn px-4 py-2 text-warn">Simulated model. This shows how Warden works; the numbers are not results.</p>
);
