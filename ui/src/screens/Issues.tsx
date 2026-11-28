import { useEffect, useState } from "react";
import { api } from "../api";
import type { IssueResponse } from "../types";
import { PARTY_ORDER, partyGroupLabel, rangeTxt } from "../format";
import { useApi } from "../useApi";
import { Bone, BoneLines, LoadProblem, Skeleton } from "../components/Skeleton";
import { EvidenceList, StanceScale, evidenceTally } from "../components/Evidence";
import { useSwapped } from "../motion";

/** The list of issues from the last answer that had one: the pills stay on screen (and usable) even when one issue
 *  fails to load, so there is always a way to pick another. */
let knownIssues: IssueResponse["issues"] = [];

export function IssuesScreen({ issue, onIssue, onOpen, version }: { issue: string; onIssue: (i: string) => void; onOpen: (id: string) => void; version?: string }) {
  // Picking another issue keeps the current rows on screen until the new ones arrive, then swaps them.
  const res = useApi<IssueResponse>(`issue:${issue}`, () => api.issue(issue), { version, keep: true });
  const [party, setParty] = useState<"all" | "D" | "R" | "I">("all");
  const data = res.data ?? res.previous;
  const hasInd = (data?.rows ?? []).some((r) => r.party === "I");
  const activeParty = party === "I" && !hasInd ? "all" : party;
  const swapped = useSwapped(data ? `${data.issue_id}:${activeParty}` : null);
  if (data?.issues.length) knownIssues = data.issues;
  // An issue's pill shows for a party only when at least three of that party's tracked candidates have a scored
  // position and they differ. With "Everyone" it shows if either party passes. Until anything passes (a fresh
  // install still building profiles), every issue stays listed so the page is never empty.
  const passes = (i: IssueResponse["issues"][number]) => (activeParty === "all" ? (i.parties?.length ?? 0) > 0 : i.parties?.includes(activeParty));
  const admitted = knownIssues.filter(passes);
  const issues = admitted.length ? admitted : knownIssues;
  // An old issue id in a saved link (the list was renamed) follows the id the engine answered with. An issue that
  // is hidden for this party moves to the first one that shows.
  const renamed = data && data.issue_id !== issue && !knownIssues.some((i) => i.id === issue) ? data.issue_id : null;
  const target = !knownIssues.length ? null : renamed ?? (issues.some((i) => i.id === issue) ? null : issues[0]?.id ?? null);
  useEffect(() => { if (target && target !== issue) onIssue(target); }, [target, issue, onIssue]);
  useEffect(() => { if (party === "I" && data && !hasInd) setParty("all"); }, [party, data, hasInd]);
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
  const current = knownIssues.find((i) => i.id === issue);
  const label = current?.inline ?? current?.label ?? data?.issue_label ?? "this issue";
  const rows = (data?.rows ?? []).filter((r) => activeParty === "all" || r.party === activeParty);
  const partyPills: readonly (readonly ["all" | "D" | "R" | "I", string])[] = hasInd
    ? [["all", "Everyone"], ["D", "Democrats"], ["R", "Republicans"], ["I", "Independent / Third Party"]]
    : [["all", "Everyone"], ["D", "Democrats"], ["R", "Republicans"]];
  return (
    <div className="page">
      <div className="kicker">Issues</div>
      <h1 className="headline page-headline">Where they stand on <span className="tail">{label}.</span></h1>
      <div className="pill-row" role="group" aria-label="Issue">
        {issues.map((i) => <button key={i.id} className="pill" aria-pressed={i.id === issue} title={i.tooltip || undefined} onClick={() => onIssue(i.id)}>{i.label}</button>)}
      </div>
      <div className="pill-row" role="group" aria-label="Party">
        <span className="sans small muted">Show</span>
        {partyPills.map(([k, l]) => (
          <button key={k} className="pill" aria-pressed={activeParty === k} onClick={() => setParty(k)}>{l}</button>
        ))}
      </div>
      {res.error && <LoadProblem what="this issue" detail={`${res.error} You can try again, or pick another issue above.`} onRetry={res.reload} />}
      {!data && !res.error && <IssuesSkeleton rowsOnly />}
      {data && <div key={`${data.issue_id}:${activeParty}`} className={`${swapped ? "swap-in" : ""}${res.data ? "" : " is-leaving"}`} aria-busy={!res.data}>
        {rows.length === 0 && <p className="muted empty-note">No candidates to show for this filter yet.</p>}
        {(activeParty === "all" ? PARTY_ORDER : [activeParty]).map((pk) => {
          const group = rows.filter((r) => r.party === pk);
          if (!group.length) return null;
          return (
            <section key={pk} className={`issue-group party-${pk}`} aria-label={partyGroupLabel(pk)}>
              <h2 className={`party-heading party-${pk} issue-group-head`}><span className="party-dot" aria-hidden />{partyGroupLabel(pk)}</h2>
              <div className="issue-rows">
                {group.map((r) => (
                  <div key={r.id} className="issue-row">
                    <button className="issue-who" onClick={() => onOpen(r.id)}>
                      <span className="issue-name">{r.name}</span>
                      <span className="sans small muted"><span className={`party-dot party-${r.party}`} aria-hidden />{r.party_name}</span>
                      {r.signals && <span className="issue-signals sans small muted">{r.signals}</span>}
                    </button>
                    <div className="issue-stance">
                      {r.stance ? <>
                        <StanceScale stance={r.stance} />
                        <EvidenceList stance={r.stance} />
                        {r.stance.plan.length > 0 && <ul className="plan">{r.stance.plan.map((p, i) => <li key={i}>{p}</li>)}</ul>}
                        {(r.stance.no_record || evidenceTally(r.stance.counts)) && (
                          <div className="evidence-foot sans small muted">
                            {[r.stance.no_record ? "No congressional voting record" : "", evidenceTally(r.stance.counts) && `Found: ${evidenceTally(r.stance.counts)}`].filter(Boolean).join(" · ")}
                          </div>
                        )}
                      </> : <div className="muted">No clear public position yet.</div>}
                    </div>
                    <span className="issue-chance num" title="Chance to become president">{rangeTxt(r.p_pres)}</span>
                  </div>
                ))}
              </div>
            </section>
          );
        })}
      </div>}
      <p className="footnote page-foot">Shows each party's top eight candidates, ordered by chance to win, with up to three pieces of evidence
        each. Tags say where the evidence comes from: "Voting record" is a roll-call vote from Voteview, "Sponsored bill" and "Cosponsored
        bill" come from Congress.gov bill records, "Stated plan" is quoted from the candidate's official website, and "Reported" is quoted
        from Wikipedia. Every item links to its source. The small scale shows where a candidate sits between the two ends of the issue:
        votes decide it when they exist, then sponsored bills, then quoted statements. An issue is listed for a party only when at least
        three of its candidates have a scored position and they differ. Under each name are the candidate's primary poll average,
        nomination market price, and, for members of Congress, their Voteview voting record.</p>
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
