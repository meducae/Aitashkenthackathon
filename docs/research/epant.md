# Reference audit: Hellenic Competition Commission (directive 09 §3)

By the review session from official sources. Each decision is marked [V] verified against epant.gr by a second
independent fetch, [R] one research pass over an official PDF, or [I] our inference. Figures marked [R] are not cited
until someone reads the PDF.

---

# §3 epant (Hellenic Competition Commission): principles for authority workflows and prioritisation, as decisions

Verification levels:
- **[V]**: I checked the quote against the official page (second, independent fetch).
- **[R]**: one research pass read the official document. My PDF re-check failed (no PDF tool on this machine), so treat it as unverified until someone reads the PDF.
- **[I]**: our inference.

## Sources (official)
- S1: HCC press release, 13 Apr 2021, "Presentation of the HCC Data Analytics and Economic Intelligence Platform". https://www.epant.gr/en/information/press-releases/item/1373-press-release-presentation-of-the-hcc-data-analytics-and-economic-intelligence-platform.html
- S3: "Computational Competition Law and Economics: An Inception Report", HCC, May 2021. https://www.epant.gr/files/2021/computational/computational_inception_report.pdf
- S4: HCC Decision 696/2019 on case prioritisation (https://epant.gr/files/2019/apofaseis/696_2019.pdf), amended by Decision 844/2024 (https://www.epant.gr/files/2024/apofaseis/844_2024.pdf).
- S6 and S7: consumer-goods market mapping press releases, 10 Feb 2023 and 27 Dec 2023.
- S8: HCC Strategic Plan 2026–2029.

## What the platform is
- **[V] Real-time prices:** it "can collect and process economic data (eg prices) of thousands of products in various markets in Greece in real time" (S1).
- **[V] Dashboards and screening:** "optimized market monitoring dashboards that directly issue analytics and reports, while at the same time the platform incorporates a screening mechanism in order to ensure that the prioritisation of the HCC's cases is done efficiently and based on their real impact on the economy" (S1).
- **[V] Sources:** okaa.gr (central markets and fisheries), e-katanalotis.gr (supermarkets) and fuelprices.gr (S1).
- **[V] Builders:** HCC staff, an Athens University of Economics and Business (AUEB) expert group and the company Warply.
- **[V] RFIs at scale:** the forensic unit can send "questionnaires (RFIs) to thousands of businesses simultaneously" (S1).

From S3, one research pass [R]:
- The screen ranks products by t-statistic against a counterfactual the user picks (most-correlated products, category average, all products, or a manual set), then tests for a structural break.
- It states that a positive result "is not enough to conclude that there was an infringement" (p. 33), and that "some false positives are inevitable" (p. 36).
- A cartel that spans the whole observed window is invisible to it (p. 31).

## Decisions proposed for our product
1. **Screens order work; they never conclude.** Every signal, case and AI answer keeps the wording "a direction for the analyst, not a finding". Basis: [R] S3 p. 33, matching our existing rule.
2. **Show the counterfactual behind every flag, and let the analyst change it** (control group, category median, chosen comparators). Basis: [R] S3. Gap: our grouping uses a fixed control (method page), so add a visible, switchable control choice to the explanation and signal views.
3. **Expose the sensitivity setting and its false-positive trade-off.** Basis: [R] S3. We already version thresholds; surface the setting and the expected false-positive rate from detector evaluation (§12 synthetic events) next to each detector.
4. **Every analytical view carries a method note, summary statistics and an export.** Basis: [R] S3 (the "About Dashboard" notes). Mostly done; check it as part of directive 08's definition of done.
5. **Rank the investigation queue by a published rule: expected consumer impact ÷ investigative cost.**
   - Impact covers essential-good weight (consumer price index share), geographic scope and type of conduct.
   - Cases nearing a deadline get escalated.
   - Basis: [V] S1 ("prioritisation … based on their real impact on the economy"). The detailed criteria and threshold rest on [R] S4 (Decision 696/2019: score 3 or below closed, a "red alert" doubles the score near the limitation deadline). **Not verified by me**, so don't cite S4's numbers until someone reads the PDF.
   - Using it for alert triage is [I].
6. **Investigate = targeted information requests plus cost and demand data.** "Request cost and demand data" becomes a standard action on a case. Basis: [V] S1 (RFIs at scale) and [R] S3 p. 33.
7. **Name blind spots and label every output descriptive or causal.** Example: a screen cannot see a cartel that spans the whole observed window. Basis: [R] S3 p. 31. Our "yetishmaydi" (missing) and eligibility reasons already follow this; add a whole-window blind-spot note to the screening method pages.
8. **Measure the tool by outcomes:** ex officio investigations opened, and the share of reviewed signals escalated against dismissed. Basis: [R] S8 indicator. The precision metric is [I].

## Not verified
- RRF funding of the platform (the RRF funds the HCC's archive digitisation, not the platform).
- Whether the platform still runs after 2021, and how alerts are routed in practice.
- e-receipts, a "data lake", or a live public-procurement feed (only planned in S3).
- Any official link to PosoKanei.
