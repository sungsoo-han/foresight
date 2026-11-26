import type { ReactNode } from "react";
import { linkLabels, sourceClick } from "../links";

/** A link to a cited source. Keeps a real href (copyable, accessible) but opens through openSource: its own window in
 *  the Mac app, a new tab on the website. The small arrow marks it as leaving the page. */
export function SourceLink({ href, children, title, className = "", plain }: { href: string; children: ReactNode; title?: string; className?: string; plain?: boolean }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" title={title} className={`src-link ${className}`} onClick={sourceClick(href, title)}>
      {children}
      {!plain && (
        // the word joiner keeps the arrow on the same line as the last word
        <>{"\u2060"}<svg className="src-link-arrow" width="9" height="9" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth={1.3} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M3 7 7.5 2.5" /><path d="M4 2.5h3.5V6" />
        </svg></>
      )}
    </a>
  );
}

/** Source links for one stance, named by publisher ("Wikipedia", "Senate.gov 2"). */
export function StanceLinks({ links }: { links: string[] }) {
  const labels = linkLabels(links);
  return <>{links.map((u, i) => <SourceLink key={i} href={u} className="small sans">{labels[i]}</SourceLink>)}</>;
}
