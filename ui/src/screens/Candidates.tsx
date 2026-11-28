import { useEffect, useState } from "react";
import { api, READ_ONLY } from "../api";
import type { CandidateBasic, Forecast, Profile } from "../types";
import { longDate, partyColor, partySingular, pct, rangeTxt, share } from "../format";
import { linkLabels } from "../links";
import { useApi } from "../useApi";
import { Flash, useSwapped } from "../motion";
import { Portrait } from "../components/Portrait";
import { Sparkline } from "../components/Sparkline";
import { Cite } from "../components/Cite";
import { SourceLink } from "../components/SourceLink";
import { EvidenceList, StanceScale } from "../components/Evidence";
import { Bone, BoneLines, LoadProblem, Skeleton } from "../components/Skeleton";

interface Props {
  forecast: Forecast | null; id: string | null; onOpen: (id: string | null) => void;
  onCompass: (id: string) => void; onIssue: (issue: string) => void;
  onChanged?: () => void; readOnly?: boolean;
}

export function CandidatesScreen({ forecast, id, onOpen, onCompass, onIssue, onChanged, readOnly = READ_ONLY }: Props) {
  const version = forecast?.created_at;
  const roster = useApi<CandidateBasic[]>("candidates", () => api.candidates(), { version });
  // Switching between profiles keeps the one on screen until the next has arrived, then swaps them.
  const prof = useApi<Profile>(id ? `candidate:${id}` : null, () => api.candidate(id!), { version, keep: true });
  const list = roster.data ?? [];
  const profile = prof.data ?? prof.previous;
  // A profile still being built fills itself in: look again every 15 s until it's there.
  const { reload: reloadProf } = prof;
  useEffect(() => {
    if (!prof.data || prof.data.profile_written) return;
    const t = window.setTimeout(reloadProf, 15000);
    return () => window.clearTimeout(t);
  }, [prof.data, reloadProf]);
  const swapped = useSwapped(profile?.basic.id ?? null);     // chip clicks slide the next profile in

  const majorParties: { key: string; label: string }[] = [{ key: "D", label: "Democrats" }, { key: "R", label: "Republicans" }];
  const switcherParties: { key: string; label: string }[] = [
    ...majorParties,
    { key: "I", label: "Ind. / 3rd Party" },
  ];
  const byParty = (p: string) => list.filter((c) => c.party === p);     // everyone stays listed; out-of-race last
  const indList = byParty("I");
  const hasInd = indList.length > 0;
  const visibleParties = hasInd ? [...majorParties, { key: "I", label: "Independent / Third Party" }] : majorParties;

  const renderCard = (c: CandidateBasic) => (
    <li key={c.id}>
      <button className="cand-card" onClick={() => onOpen(c.id)}>
        <Portrait id={c.id} name={c.name} size={44} photoUrl={c.photo_url} />
        <span className="cand-card-text">
          <span className="cand-name">{c.name}{c.provisional && <span className="tag">New</span>}
            {(c.status === "declined" || c.status === "withdrawn") && <span className="tag">{c.status}</span>}</span>
          <span className="cand-sub">{c.role}</span>
        </span>
        <span className="cand-card-chance num">{c.p_pres ? rangeTxt(c.p_pres) : "n/a"}{c.rank && <span className="muted small sans"> · #{c.rank}</span>}</span>
      </button>
    </li>
  );

  if (!id) {
    return (
      <div className={`page candidates-page${hasInd ? " has-ind" : ""}`}>
        <div className="kicker">Candidates</div>
        <h1 className="headline page-headline">Every contender we track, <span className="tail">grouped by party and chance to win.</span></h1>
        {roster.error && <LoadProblem what="the candidates" detail={roster.error} onRetry={roster.reload} />}
        {roster.loading && <IndexSkeleton />}
        {roster.data && roster.data.length === 0 && <p className="muted empty-note">No candidates yet. They will appear here after the first refresh.</p>}
        {list.length > 0 && (
          <div className={`party-columns${hasInd ? " has-ind" : ""}`}>
            {visibleParties.map((p) => (
              <section key={p.key} className={`party-section${p.key === "I" ? " party-section-ind" : ""}`} aria-labelledby={`sec-${p.key}`}>
                <h2 id={`sec-${p.key}`} className={`party-heading party-${p.key}`}><span className="party-dot" aria-hidden />{p.label}</h2>
                {byParty(p.key).length === 0 && <p className="muted small empty-note">No candidates tracked in this party yet.</p>}
                <ul className="cand-cards">{byParty(p.key).map(renderCard)}</ul>
              </section>
            ))}
          </div>
        )}
        {list.length > 0 && <p className="footnote page-foot">Each range shows a candidate's likely chance of winning the presidency. Candidates who have declined to run
          or withdrawn stay listed here with their past numbers, and return automatically if they re-enter the race.</p>}
      </div>
    );
  }

  const handlePartyChanged = () => {
    roster.reload();
    prof.reload();
    onChanged?.();
  };
  const handleRemoved = () => {
    onOpen(null);
    roster.reload();
    onChanged?.();
  };

  return (
    <div className="page profile">
      <nav className="switcher" aria-label="Switch candidate">
        <button className="linkbtn switcher-back sans small" onClick={() => onOpen(null)}>← All candidates</button>
        {switcherParties.map((p) => {
          // Each party's leaders in order of chance (the list arrives sorted), same count per party so the rows
          // balance; people who are out of the race only appear if you're viewing them.
          const PER_PARTY = 8;
          const inRace = list.filter((c) => c.party === p.key && c.status !== "declined" && c.status !== "withdrawn");
          const chips = inRace.slice(0, PER_PARTY);
          const current = list.find((c) => c.id === id && c.party === p.key);
          if (current && !chips.some((c) => c.id === current.id)) chips.push(current);
          if (!chips.length) return null;
          return (
            <div key={p.key} className={`switcher-row party-${p.key}`} role="group" aria-label={p.label}>
              <span className="switcher-label"><span className="party-dot" aria-hidden />{p.label}</span>
              <span className="switcher-chips">
                {chips.map((c) => (
                  <button key={c.id} className="chip" aria-pressed={c.id === id} onClick={() => onOpen(c.id)}>{c.short}</button>
                ))}
              </span>
            </div>
          );
        })}
      </nav>
      {prof.loading && !profile && <ProfileSkeleton />}
      {prof.error && <LoadProblem what="this profile" detail={prof.error} onRetry={prof.reload} />}
      {profile && !prof.error && (
        <div key={profile.basic.id} className={`${swapped ? "swap-in" : "fade-in"}${prof.data ? "" : " is-leaving"}`} aria-busy={!prof.data}>
          <ProfileView p={profile} onCompass={onCompass} onIssue={onIssue} onPartyChanged={handlePartyChanged} onRemoved={handleRemoved} readOnly={readOnly} />
        </div>
      )}
    </div>
  );
}

function ProfileView({ p, onCompass, onIssue, onPartyChanged, onRemoved, readOnly }: {
  p: Profile; onCompass: (id: string) => void; onIssue: (issue: string) => void;
  onPartyChanged: () => void; onRemoved: () => void; readOnly: boolean;
}) {
  const b = p.basic;
  const srcs = p.sources;
  const s = p.stats;
  const [editingParty, setEditingParty] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [savingParty, setSavingParty] = useState(false);
  const [partyErr, setPartyErr] = useState<string | null>(null);
  const changeParty = async (next: "D" | "R" | "I") => {
    if (next === b.party) { setEditingParty(false); return; }
    setSavingParty(true); setPartyErr(null);
    try {
      await api.setCandidateParty(b.id, next);
      setEditingParty(false);
      onPartyChanged();
    } catch (e) {
      setPartyErr(String((e as Error).message ?? e));
    } finally {
      setSavingParty(false);
    }
  };
  const remove = async () => {
    setSavingParty(true); setPartyErr(null);
    try {
      await api.removeCandidate(b.id);
      onRemoved();
    } catch (e) {
      setPartyErr(String((e as Error).message ?? e));
      setSavingParty(false);
    }
  };
  return (
    <article className="profile-body">
      <header className="profile-head">
        <Portrait id={b.id} name={b.name} size={120} photoUrl={b.photo_url} />
        <div className="profile-id">
          <div className="profile-party-row">
            <div className="label" style={{ color: partyColor(b.party) }}>{b.party_name}{b.provisional && " · New in the markets"}</div>
            {!readOnly && !editingParty && !confirmRemove && (
              <>
                <button className="linkbtn sans small muted" onClick={() => setEditingParty(true)}>Change party</button>
                {b.from_market && (
                  <button className="linkbtn sans small muted" onClick={() => setConfirmRemove(true)}>Remove</button>
                )}
              </>
            )}
            {!readOnly && editingParty && (
              <span className="party-edit" role="group" aria-label="Change party">
                {(["D", "R", "I"] as const).map((pk) => {
                  const lockedInd = pk === "I" && b.party !== "I" && b.status !== "declared" && b.status !== "nominee";
                  return (
                    <button key={pk} className="chip" aria-pressed={b.party === pk} disabled={savingParty || lockedInd}
                      title={lockedInd ? "Independent / third-party is only available once this candidate has officially declared." : undefined}
                      onClick={() => changeParty(pk)}>
                      {partySingular(pk)}
                    </button>
                  );
                })}
                <button className="linkbtn sans small muted" disabled={savingParty} onClick={() => { setEditingParty(false); setPartyErr(null); }}>Cancel</button>
              </span>
            )}
            {!readOnly && confirmRemove && (
              <span className="party-edit" role="group" aria-label="Confirm removal">
                <span className="sans small muted">Remove from forecast?</span>
                <button className="chip" disabled={savingParty} onClick={remove}>Remove</button>
                <button className="linkbtn sans small muted" disabled={savingParty} onClick={() => { setConfirmRemove(false); setPartyErr(null); }}>Cancel</button>
              </span>
            )}
          </div>
          {partyErr && <div className="small sans" style={{ color: "var(--down)" }} role="alert">{partyErr}</div>}
          <h1 className="profile-name">{b.name}</h1>
          <div className="muted sans">{b.role}{b.status !== "potential" && <> · <span className="tag">{b.status}</span></>}</div>
        </div>
        <div className="profile-range">
          <div className="profile-range-num num"><Flash>{b.p_pres ? rangeTxt(b.p_pres) : "n/a"}</Flash></div>
          <div className="muted sans small">likely chance to win the presidency{b.rank ? ` · #${b.rank} of 10` : ""}</div>
        </div>
      </header>

      <div className="profile-grid">
        <div className="profile-left">
          <p className="verdict">{p.verdict}</p>
          {p.profile_written ? (
            <div className="bio">
              <p><Cite text={p.intro} sources={srcs} /> <Cite text={p.record} sources={srcs} /></p>
              {p.path_to_win && <p><span className="label">Path to win </span><Cite text={p.path_to_win} sources={srcs} /></p>}
              {p.biggest_weakness && <p><span className="label">Biggest weakness </span><Cite text={p.biggest_weakness} sources={srcs} /></p>}
            </div>
          ) : (
            <div className="bio">
              <p>{p.wiki_extract ?? "This profile is still being put together."}</p>
              <p className="muted small sans">{p.wiki_url && <>From <SourceLink href={p.wiki_url}>Wikipedia</SourceLink>. </>}The full profile is assembled from Wikipedia and Wikidata on the next refresh.</p>
            </div>
          )}
          {p.data_points && p.data_points.length > 0 && (
            <section className="data-points" aria-labelledby="data-h">
              <h2 id="data-h" className="label">In the data</h2>
              <ul>
                {p.data_points.map((d, i) => (
                  <li key={i} className={`dp dp-${d.kind}`}>
                    <span className="dp-label sans small">{d.label}</span>
                    <span className="dp-text">{d.text}{" "}
                      {d.url ? <SourceLink className="small sans" href={d.url}>{d.source}</SourceLink> : <span className="small sans muted">{d.source}</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <div className="why">
            <div>
              <div className="label up">Why they could win</div>
              {p.why_win.length === 0 && <p className="muted small">No standout strengths in the data yet.</p>}
              <ul className="bullets plus">{p.why_win.map((x, i) => <li key={i} title={x.input_id ? `From: ${x.input_id}` : undefined}>{x.text}</li>)}</ul>
            </div>
            <div>
              <div className="label down">Why they could lose</div>
              {p.why_lose.length === 0 && <p className="muted small">No clear weak spots in the data yet.</p>}
              <ul className="bullets minus">{p.why_lose.map((x, i) => <li key={i} title={x.input_id ? `From: ${x.input_id}` : undefined}>{x.text}</li>)}</ul>
            </div>
          </div>
        </div>
        <div className="profile-right">
          {p.beliefs.length > 0 && (
            <section className="panel side-panel">
              <h2 className="side-title">What they believe</h2>
              <ul className="beliefs">{p.beliefs.map((x, i) => <li key={i}>{x}</li>)}</ul>
            </section>
          )}
          <div className="stats">
            {b.party !== "I" && <Stat label="Chance to win the nomination" value={pct(s.p_nom)} />}
            {b.party !== "I" && <Stat label="Party's chance if nominated" value={pct(s.p_party_if_nom)} />}
            {b.party !== "I" && <Stat label="Primary poll average" value={share(s.poll_avg)} />}
            {b.party !== "I" && <Stat label="Nomination market" value={pct(s.market_nom)} />}
            {b.party === "I" && <Stat label="Ind. / 3rd party odds" value={pct(s.p_party_if_nom)} />}
            <Stat label="Presidency markets" value={pct(s.market_pres)} />
            <Stat label="Major endorsements" value={s.endorsements != null ? String(s.endorsements) : "n/a"} />
          </div>
          <div className="trend">
            <div className="label">30-day trend</div>
            <Sparkline values={p.history.map((h) => h.p_pres_median ?? 0)} width={260} height={40} color="var(--ink-2)" label="Chance to win" />
            <div className="label" style={{ marginTop: 8 }}>{p.buzz_source === "gdelt" ? "News coverage (GDELT)" : "Wikipedia pageviews"}</div>
            <Sparkline values={p.buzz} width={260} height={28} label={p.buzz_source === "gdelt" ? "News volume" : "Daily Wikipedia views"} />
          </div>
          {p.compass?.x != null && <button className="btn" onClick={() => onCompass(b.id)}>See {b.short} on the compass</button>}
        </div>
      </div>

      <section className="stances" aria-labelledby="stands-h">
        <h2 id="stands-h" className="section-title">Where {b.short} stands</h2>
        {p.stances.some((st) => st.no_record) && (
          <p className="muted small sans stance-note">No congressional voting record. These positions come from quoted statements and their record in other offices.</p>
        )}
        <ul className="stance-list">
          {p.stances.filter((st) => st.shown).map((st) => (
            <li key={st.issue_id} className="stance-row">
              <button className="linkbtn stance-issue sans" onClick={() => onIssue(st.issue_id)}>{st.issue_label}</button>
              <div className="stance-text">
                <EvidenceList stance={st} />
                {st.plan.length > 0 && <span className="muted small"> {st.plan.join(" · ")}</span>}
              </div>
              <StanceScale stance={st} compact />
            </li>
          ))}
        </ul>
      </section>

      {p.endorsements.length > 0 && (
        <section className="endorsements">
          <h2 className="section-title">Endorsements</h2>
          <ul className="endorse-list">
            {p.endorsements.map((e, i) => (
              <li key={i}><span>{e.endorser}</span> <span className="muted small sans">{e.endorser_type}{e.points ? ` · ${e.points} pts` : ""}</span>
                {e.source_url && <> <SourceLink className="small sans" href={e.source_url}>{linkLabels([e.source_url])[0]}</SourceLink></>}</li>
            ))}
          </ul>
        </section>
      )}

      <footer className="footnote profile-foot">
        {p.origin === "automated" && <><span className="tag">Automated</span> Put together by fixed rules, with no AI: roll-call votes from Voteview, bills from Congress.gov records, and word-for-word quotes from Wikipedia and official websites. Every item links to its source. </>}
        {p.origin === "reviewed" && <><span className="tag">Reviewed</span> </>}
        {p.draft && <span className="tag warn">Draft</span>}{" "}
        {srcs.length > 0 && <>Sources: {srcs.map((x, i) => <span key={i}>{i ? " · " : ""}<SourceLink href={x.url} title={x.label} plain>{i + 1}. {x.label}</SourceLink></span>)}. </>}
        {p.last_reviewed && <>Last reviewed {longDate(p.last_reviewed)}.</>} The win and lose points above update from the latest data on every refresh.
      </footer>
    </article>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return <div className="stat"><span className="sans small muted">{label}</span><span className="stat-value num"><Flash>{value}</Flash></span></div>;
}

function IndexSkeleton() {
  return (
    <Skeleton className="party-columns" label="Loading the candidates">
      {[0, 1].map((col) => (
        <span key={col} className="skel-rows">
          <Bone w={150} h={22} style={{ marginBottom: 18 }} />
          {Array.from({ length: 6 }, (_, i) => (
            <span key={i} className="skel-row">
              <Bone w={44} h={53} style={{ borderRadius: 4 }} />
              <span className="bone-lines" style={{ gap: 8, flex: 1 }}><Bone w={`${55 - (i % 3) * 9}%`} h={16} /><Bone w="38%" h={10} /></span>
              <Bone w={64} h={14} />
            </span>
          ))}
        </span>
      ))}
    </Skeleton>
  );
}

function ProfileSkeleton() {
  return (
    <Skeleton label="Loading the profile">
      <span className="profile-head">
        <Bone w={120} h={144} style={{ borderRadius: 4 }} />
        <span className="bone-lines" style={{ gap: 12, flex: 1 }}><Bone w={90} h={10} /><Bone w="52%" h={44} /><Bone w="34%" h={12} /></span>
        <Bone w={190} h={44} />
      </span>
      <span className="profile-grid">
        <span className="bone-lines" style={{ gap: 28 }}>
          <BoneLines n={2} h={22} gap={12} last="45%" />
          <BoneLines n={5} />
          <BoneLines n={3} />
        </span>
        <span className="bone-lines" style={{ gap: 18 }}><Bone h={170} style={{ borderRadius: 6 }} /><Bone h={210} style={{ borderRadius: 6 }} /></span>
      </span>
    </Skeleton>
  );
}
