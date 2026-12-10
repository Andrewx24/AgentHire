"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export function Nav() {
  const path = usePathname() ?? "/";
  const onFind = path === "/" || path.startsWith("/roles");
  const onConnectors = path.startsWith("/connectors");
  return (
    <nav className="nav" aria-label="Primary">
      <Link href="/" aria-current={onFind ? "page" : undefined}>
        Find
      </Link>
      <Link href="/connectors" aria-current={onConnectors ? "page" : undefined}>
        Connectors
      </Link>
    </nav>
  );
}
