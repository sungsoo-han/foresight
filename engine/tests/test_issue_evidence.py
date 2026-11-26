"""Issue evidence (Quant v2, workstream A): the issue list, anchor votes, bills, text rules and scoring order.
Deliberately small: the real proof is the live coverage run in docs/reviews/coverage-v2.md."""
from forecast import autoprofile, evidence, issues
from forecast.scrapers import bills, voteview


def test_issue_list_and_old_ids():
    ids = issues.ids()
    assert len(ids) == 14 and "war" in ids and "israel" in ids and "foreign" not in ids
    assert issues.canonical("foreign") == "war" and issues.canonical("education") == "social"
    assert not issues.by_id()["tech"].text                      # AI & tech: votes and bills only
    assert [s.id for s in issues.by_id()["war"].subs] == ["ukraine", "china", "mideast", "force"]


def test_anchor_list_is_well_formed():
    anchors = voteview.load_anchors()
    assert len({a.key for a in anchors}) == len(anchors)        # no roll call listed twice
    for a in anchors:
        iss = issues.by_id()[a.issue]
        assert a.plus in ("yea", "nay", "none") and a.chamber in ("H", "S")
        assert a.sub is None or iss.sub(a.sub) is not None
        assert "—" not in a.text
    ok, bad = voteview.check_anchors("rollnumber,date,bill_number,yea_count,nay_count\n719,2022-05-19,HR7691,86,11\n",
                                     [a for a in anchors if a.key == (117, "S", 719)] + [voteview.Anchor(117, "S", 5, "2022-01-01", "war", "yea", "x")])
    assert len(ok) == 1 and len(bad) == 1


def test_votes_file_parsing():
    rows = voteview.parse_votes("congress,chamber,rollnumber,icpsr,cast_code,prob\n117,Senate,719,41102,1,99\n117,Senate,719,41903,6,5\n"
                                "117,Senate,3,41102,1,99\n117,Senate,719,99,9,0\n", {719}, {41102: "R000595", 41903: "H001089", 99: "X"})
    assert rows == [("R000595", 719, "yea"), ("H001089", 719, "nay"), ("X", 719, "absent")]


def test_bill_parsing_and_classification():
    xml = b"""<billStatus><bill><number>65</number><type>S</type><congress>117</congress><introducedDate>2021-01-27</introducedDate>
      <title>Uyghur Forced Labor Prevention Act</title><policyArea><name>Foreign Trade and International Finance</name></policyArea>
      <sponsors><item><bioguideId>R000595</bioguideId></item></sponsors>
      <cosponsors><item><bioguideId>A000001</bioguideId></item>
        <item><bioguideId>B000002</bioguideId><sponsorshipWithdrawnDate>2021-03-01</sponsorshipWithdrawnDate></item></cosponsors>
      <latestAction><text>Passed Senate.</text></latestAction></bill></billStatus>"""
    rows = bills.parse_bill(xml, {"R000595", "A000001", "B000002"})
    assert [(r["bioguide_id"], r["role"]) for r in rows] == [("R000595", "sponsor"), ("A000001", "cosponsor")]
    assert bills.bill_url(117, "S", 65).endswith("/117th-congress/senate-bill/65")
    c = issues.classify_bill
    assert c("Uyghur Forced Labor Prevention Act", "Foreign Trade and International Finance")[0] == ("war", "china", 6.0)
    assert c("A bill to repeal the authorizations for use of military force against Iraq.", "International Affairs")[0][2] == -6.0
    assert c("Special Inspector General for Ukraine Assistance Act", "International Affairs")[0] == ("war", "ukraine", -6.0)
    assert c("BEST for Vets Act of 2019", "Armed Forces and National Security") == []          # a broad policy area alone is not enough
    assert c("Quantum Computing Cybersecurity Preparedness Act", "Science, Technology, Communications") == []   # "putin" in "Computing"
    assert c("East Palestine Health Impact Monitoring Act", "Health") == []
    assert c("Rosie the Riveter Congressional Gold Medal Act", "Labor and Employment") == []


def test_text_rules_and_negation():
    s = evidence.text_score
    assert s("war", "Rubio is known for his very hawkish views in regard to China.")[0] > 0
    assert s("war", "Vance has been called an isolationist.")[0] < 0
    assert s("health", "He voted to repeal the Affordable Care Act.")[0] > 0
    assert s("health", "She opposes repeal of the Affordable Care Act.")[0] < 0
    assert s("democracy", 'He voted "yes" on extending the Patriot Act.') == (5.0, "liberties")   # "extending" is not "ending"
    assert s("tech", "She supports regulating artificial intelligence.") == (None, None)


def test_scoring_order_and_sub_scores():
    war = issues.by_id()["war"]
    vote = {"kind": "voting_record", "text": "v", "pole": 6.0, "sub": "ukraine", "n": 1}
    bill = {"kind": "sponsored_bill", "text": "b", "pole": 6.0, "sub": "china", "n": 3, "n_dir": 3}
    low = {"kind": "reported", "text": "q", "pole": -6.0, "sub": "ukraine", "n": 1}        # outranked by the vote
    force = {"kind": "reported", "text": "f", "pole": -6.0, "sub": "force", "n": 1}
    ev = evidence.assemble(war, [low, force, bill, vote])
    assert {s["id"]: (s["score"], s["source"]) for s in ev.subs} == {"ukraine": (6.0, "votes"), "china": (6.0, "bills"), "force": (-6.0, "text")}
    assert ev.pole == 2.0 and ev.source == "votes"
    assert [i["kind"] for i in ev.items[:3]] == ["voting_record", "sponsored_bill", "reported"]
    assert ev.items[2] is low                                    # the shown quote is the best-ranked one, whatever its sub-score
    assert ev.counts == {"reported": 2, "sponsored_bill": 3, "voting_record": 1}


def test_wikipedia_subsections_and_country_headings():
    """The old code matched one heading's own text: a "China" section under "International relations" was missed."""
    text = ("Lead.\n== International relations and security ==\n=== Asia ===\n==== China ====\n"
            "Smith is known for his very hawkish views in regard to China and strongly supports Taiwan.\n"
            "==== Israel ====\nSmith has said he supports Israel's right to defend itself.\n"
            "== Education ==\n=== K-12 ===\nSmith has argued for expanding school choice and charter schools.\n"
            "== Personal life ==\nSmith attends a church in Miami and supports gun rights at home.\n")
    q = autoprofile.quotes_from([{"title": "Political_positions_of_X", "sections": autoprofile._sections(text), "biography": False}], "smith")
    assert q["war"][0]["sub"] == "china" and q["war"][0]["url"].endswith("#China")
    assert "Israel" in q["israel"][0]["text"] and all("Israel" not in x["text"] for x in q["war"])
    assert "school choice" in q["social"][0]["text"]              # found under the "K-12" subsection of "Education"
    assert "guns" not in q                                        # the personal-life section is never quoted
    assert autoprofile.split_sentences("He joined the U.S. Senate in 2011. He left in 2025.") == ["He joined the U.S. Senate in 2011.", "He left in 2025."]


def test_text_rules_on_sentences_that_once_scored_backwards():
    """Real sentences from the live spot-check (docs/reviews/coverage-v2.md). +1 = plus pole, -1 = minus pole, 0 = unscored."""
    cases = [
        ("crime", "Whitmer spoke at Hash Bash to endorse Proposal 1 to legalize recreational cannabis in Michigan.", -1),
        ("crime", "Newsom supported a failed measure in 2012 that sought to end capital punishment in California.", -1),
        ("israel", "Following widespread criticism for his comments, Buttigieg said he would support limiting arms sales to Israel.", -1),
        ("israel", "He opposed conditioning aid to Israel.", 1),
        ("israel", "His plan for a Gaza ceasefire deal between Israel and Hamas was signed in October 2025.", 0),
        ("abortion", "Anti-abortion groups praised the ruling.", 0),
        ("abortion", "Trump stated he would not sign a federal ban.", -1),
        ("guns", "He disagrees with legislation Governor Rick Scott signed that banned bump stocks.", 1),
        ("social", "DeSantis has opposed bills and judicial rulings upholding the legitimacy of same-sex marriage.", 1),
        ("war", "In 2023, he questioned US involvement in Crimea or the borderlands of Ukraine.", -1),
        ("war", "Vance said military action against Iran would be a mistake.", -1),
        ("immigration", 'In June 2019, he signed an anti-"sanctuary city" bill into law.', 1),
        ("immigration", "Buttigieg supports DACA and has drawn attention to the Trump administration's aggressive deportation policies.", -1),
        ("climate", "During his 2018 campaign, Newsom pledged to tighten state oversight of fracking and oil extraction.", -1),
        ("tax", "DeSantis has said that the debate should shift emphasis from tax increases to curtailing spending.", 1),
    ]
    for issue_id, sentence, want in cases:
        pole = evidence.text_score(issue_id, sentence)[0]
        assert (0 if pole is None else (1 if pole > 0 else -1)) == want, (issue_id, sentence, pole)


def test_two_negations_cancel():
    s = evidence.text_score
    assert s("social", "Newsom opposed Proposition 8, the ballot initiative to reverse the ruling that there was a right to same-sex marriage.")[0] < 0
    assert s("health", "Buttigieg opposed Republican efforts to repeal the Affordable Care Act.")[0] < 0
    assert s("trade", "Trump withdrew the United States from the Trans-Pacific Partnership and initiated a trade war with China.")[0] != 0
    assert s("guns", "Trump has questioned the limits of the Twenty-second Amendment.") == (None, None)
