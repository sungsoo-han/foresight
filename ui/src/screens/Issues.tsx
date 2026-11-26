import { useState } from "react";
import { api } from "../api";
import type { IssueResponse } from "../types";
import { rangeTxt } from "../format";
import { useApi } from "../useApi";
import { Bone, BoneLines, LoadProblem, Skeleton } from "../components/Skeleton";
import { StanceLinks } from "../components/SourceLink";
import { useSwapped } from "../motion";

const CONF = { stated_plan: "Stated plan", voting_record: "Voting record", inferred: "Inferred", reported: "Reported" } as const;

/** The list of issues from the last answer that had one: the pills stay on screen (and usable) even when one issue
 *  fails to load, so there is always a way to pick another. */
let knownIssues: IssueResponse["issues"] = [];

export function IssuesScreen({ issue, onIssue, onOpen, version }: { issue: string; onIssue: (i: string) => void; onOpen: (id: string) => void; version?: string }) {
  // Picking another issue keeps the current rows on screen until the new ones arrive, then swaps them.
  const res = useApi<IssueResponse>(`issue:${issue}`, () => api.issue(issue), { version, keep: true });
  const [party, setParty] = useState<"all" | "D" | "R">("all");
  const data = res.data ?? res.previous;
  const swapped = useSwapped(data ? `${data.issue_id}:${party}` : null);
  if (data?.issues.length) knownIssues = data.issues;
  const issues = knownIssues;
  if (!data && !issues.length) {
    return (
      <div className="page">
        <div className="kicker">Issues</div>
        <h1 className="headline page-headline">Where they stand <span className="tail">issue by issue.</span></h1>
        {res.error ? <LoadProblem what="the issues" detail={res.error} onRetry={res.reload} /> : <IssuesSkeleton />}
      </div>
    );
  }
  // The headline and pills follow the click at once; the rows follow when they have loaded.
  const label = issues.find((i) => i.id === issue)?.label ?? data?.issue_label ?? "this issue";
  const rows = (data?.rows ?? []).filter((r) => party === "all" || r.party === party);
  return (
    <div className="page">
      <div className="kicker">Issues</div>
      <h1 className="headline page-headline">Where they stand on <span className="tail">{label.replace(/\b([A-Z][a-z])/g, (m) => m.toLowerCase())}.</span></h1>
      <div className="pill-row" role="group" aria-label="Issue">
        {issues.map((i) => <button key={i.id} className="pill" aria-pressed={i.id === issue} onClick={() => onIssue(i.id)}>{i.label}</button>)}
      </div>
      <div className="pill-row" role="group" aria-label="Party">
        <span className="sans small muted">Show</span>
        {([["all", "Everyone"], ["D", "Democrats"], ["R", "Republicans"]] as const).map(([k, l]) => (
          <button key={k} className="pill" aria-pressed={party === k} onClick={() => setParty(k)}>{l}</button>
        ))}
      </div>
      {res.error && <LoadProblem what="this issue" detail={`${res.error} You can try again, or pick another issue above.`} onRetry={res.reload} />}
      {!data && !res.error && <IssuesSkeleton rowsOnly />}
      {data && <div key={`${data.issue_id}:${party}`} className={`${swapped ? "swap-in" : ""}${res.data ? "" : " is-leaving"}`} aria-busy={!res.data}>
        {rows.length === 0 && <p className="muted empty-note">No candidates to show for this choice yet.</p>}
        {(party === "all" ? (["D", "R"] as const) : [party]).map((pk) => {
          const group = rows.filter((r) => r.party === pk);
          if (!group.length) return null;
          return (
            <section key={pk} className={`issue-group party-${pk}`} aria-label={pk === "D" ? "Democrats" : "Republicans"}>
              <h2 className={`party-heading party-${pk} issue-group-head`}><span className="party-dot" aria-hidden />{pk === "D" ? "Democrats" : "Republicans"}</h2>
              <div className="issue-rows">
                {group.map((r) => (
                  <div key={r.id} className="issue-row">
                    <button className="issue-who" onClick={() => onOpen(r.id)}>
                      <span className="issue-name">{r.name}</span>
                      <span className="sans small muted"><span className={`party-dot party-${r.party}`} aria-hidden />{r.party_name}</span>
                      {r.signals && <span className="issue-signals sans small muted">{r.signals}</span>}
                    </button>
                    <div className="issue-stance">
                      <div>{r.stance?.stance ?? "No clear public position yet."}</div>
                      {r.stance && r.stance.plan.length > 0 && <ul className="plan">{r.stance.plan.map((p, i) => <li key={i}>{p}</li>)}</ul>}
                      {r.stance && r.stance.links.length > 0 && (
                        <div className="stance-meta left">
                          <span className="tag">{CONF[r.stance.confidence]}</span>
                          <StanceLinks links={r.stance.links} />
                        </div>
                      )}
                    </div>
                    <span className="issue-chance num" title="Chance to become president">{rangeTxt(r.p_pres)}</span>
                  </div>
                ))}
              </div>
            </section>
          );
        })}
      </div>}
      <p className="footnote page-foot">Each party's eight leading candidates, sorted by chance to win. Stances are quoted word for word from
        Wikipedia and link to the passage. Tags say what the quote describes: "Voting record" (a vote, bill or law), "Stated plan" (something
        they said they'd do) or "Reported" (their position as the article describes it). The line under each name shows the numbers behind their
        chance: primary polls, nomination markets and, for members of Congress, their voting record (Voteview).</p>
    </div>
  );
}

function IssuesSkeleton({ rowsOnly }: { rowsOnly?: boolean }) {
  return (
    <Skeleton label="Loading the issues">
      {!rowsOnly && <span className="pill-row">{[110, 90, 96, 76, 120, 60, 104, 108].map((w, i) => <Bone key={i} w={w} h={30} style={{ borderRadius: 999 }} />)}</span>}
      <span className="skel-rows" style={{ marginTop: 40 }}>
        {Array.from({ length: 4 }, (_, i) => (
          <span key={i} className="skel-row" style={{ alignItems: "flex-start", padding: "18px 4px" }}>
            <span className="bone-lines" style={{ gap: 8, width: 220 }}><Bone w="70%" h={18} /><Bone w="40%" h={10} /></span>
            <span style={{ flex: 1 }}><BoneLines n={3} last={`${70 - i * 10}%`} /></span>
            <Bone w={70} h={16} />
          </span>
        ))}
      </span>
    </Skeleton>
  );
}
