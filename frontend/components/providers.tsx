"use client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useState } from "react";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: 1 } } }));
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

export function Nav() {
  const path = usePathname();
  return (
    <header className="border-b border-line">
      <nav aria-label="Main" className="mx-auto flex h-14 max-w-[1600px] items-center gap-1 px-5">
        <Link href="/" className="mr-6 text-base font-semibold">Warden</Link>
        {[["/", "Overview"], ["/runs", "Runs"], ["/compare", "Side by side"], ["/experiments", "Experiments"], ["/replay", "Replay"]].map(([href, label]) => {
          const here = href === "/" ? path === "/" : path.startsWith(href);
          return (
            <Link key={href} href={href} aria-current={here ? "page" : undefined}
              className={`rounded-md px-3 py-1.5 ${here ? "bg-raised text-ink" : "text-soft hover:text-ink"}`}>{label}</Link>
          );
        })}
      </nav>
    </header>
  );
}
