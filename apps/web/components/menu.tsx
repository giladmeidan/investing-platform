"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const SCREENS = [
  ["/today", "Today"],
  ["/ideas", "Ideas"],
  ["/companies", "Companies"],
  ["/ask", "Ask"],
  ["/activity", "Floor activity"],
] as const;

/** At the side on a laptop, along the bottom on a narrow screen. */
export function Menu() {
  const here = usePathname();
  return (
    <nav aria-label="Screens">
      <ul className="flex sm:flex-col">
        {SCREENS.map(([href, name]) => (
          <li key={href} className="flex-1">
            <Link
              href={href}
              aria-current={
                here === href ? "page" : here.startsWith(`${href}/`) ? "true" : undefined
              }
              className="flex h-14 items-center justify-center border-t-2 border-transparent px-1 text-center text-xs leading-tight text-dim hover:bg-raised hover:text-ink aria-[current]:border-accent aria-[current]:bg-raised aria-[current]:text-ink sm:h-9 sm:justify-start sm:border-t-0 sm:border-l-2 sm:pr-4 sm:pl-3.5 sm:text-sm"
            >
              {name}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
