# OrbitalShield (C3-ORBIT): Research Evidence Base

Owner: P8 · Branch: `feature/reporting-qa` · Checked: Sat 28 Nov 2026

**Status tags** (what "checked" means here: web search results or page extracts read on 28 Nov, not a line-by-line audit of each document):

- **[P]** supported by the issuing organisation's own page or document
- **[S]** supported by secondary sources only
- **[U]** carried over from team research, **not re-checked**. Do not put on a slide without a check.

## 0. Five lines for the pitch

1. The ground segment can take a whole service down: OneWeb had a 48 h outage on a ground-segment software issue. **[P]**
2. About half of the GEO links observed in a 2025 academic study carried cleartext IP traffic. **[P]**
3. Under the EU PQC roadmap, Member States should start transitioning by end-2026; critical infrastructure and high-risk use cases should move as soon as possible, no later than end-2030. **[P]**
4. GOVSATCOM has been operational since January 2026; IRIS² services are expected from 2029. **[P]**
5. The product is designed to test continuity and crypto policy in an isolated synthetic lab and produce evidence, not to control networks or certify compliance. Status at commit `65599ef`: modules pass 600 automated tests; no optimizer; not yet connected end to end.

## 1. CASSINI #12 fit

| Fact | Detail | Tag |
|---|---|---|
| Event | 27–29 Nov 2026, "EU Space for Peace and Resilience" | [P] |
| Our challenge | #1 Cybersecurity for Space-Based Strategic Enablers | [P] |
| Direct hook | An example scenario is a space-based contingency drill plus a cyber recovery and response plan, which matches our SOC playbook | [P] |
| Data expectation | The challenge is framed around Copernicus and Galileo data, information and signals | [P] |
| Submission | **Sun 29 Nov 15:00**, published on TAIKAI with location tag and challenge category | [P] |
| Local pitching | Sun 29 Nov 15:05; duration and format not in the playbook | [P] |
| Judging criteria | Not in the participant playbook; ask local organisers | [P] |
| Local variation | Local organisers may adapt the agenda | [P] |

Sources: [Participant Playbook](https://www.cassini.eu/hackathons/sites/default/files/2026-09/Participant%20Playbook_12th%20CASSINI%20Hackathon.pdf), [CASSINI 12th edition](https://www.cassini.eu/hackathons/node/105)

**Open risk:** our plan makes Copernicus optional. Ask a mentor whether Galileo alone qualifies. Galileo data must change a decision, not just be displayed. OSNMA Initial Service was declared on 24 Jul 2025 and is free to use **[P]** ([EUSPA](https://www.euspa.europa.eu/galileo-osnma)). OSNMA authenticates navigation data; on its own it does not guarantee position or time.

## 2. Incidents and exposure

| Case | Verified facts | What the product is designed to test | What we must NOT claim | Tag |
|---|---|---|---|---|
| **KA-SAT**, 24 Feb 2022 | EU attributed the attack to Russia (10 May 2022); outages for public authorities, businesses and users in Ukraine, with effects in EU states. About 5,800 Enercon turbines lost remote connectivity | Continuity when the ground segment or terminals are unavailable | That we would have prevented it; that it was a quantum attack | Attribution and turbines [S] |
| **Intelsat IS-33e**, 19 Oct 2024 | Satellite lost. Telecom Namibia restored 50% of affected customers within 3 weeks on limited capacity; satellite feed restored 19 Jan 2025; 100% capacity 14 Mar 2025; completion announced 9 May 2025 | Capacity, compatibility and allocation after satellite loss | That it was an attack; that all Intelsat customers had this timeline | [P] |
| **OneWeb**, 31 Dec 2024 | 48 h outage; operator cites a ground-segment software issue. Press attributes it to a leap-year GPS-to-UTC offset calculation | Common failure domains, including timing | That it was a cyberattack | Outage [P], leap year [S] |
| **UCSD/UMD**, "Don't Look Up", 2025 | 50% of observed GEO links contained cleartext IP; 39 satellites, 411 transponders, from one site reaching 14% of Ku-band satellites | Plaintext detection, protect, retest | "Half of all satellite traffic is unencrypted" | [P] |
| **Luch-1 / Luch-2**, FT, Feb 2026 | European officials believe the spacecraft likely intercepted communications of at least a dozen European satellites | Motivation for checking crypto policy | Confirmed interception; broken encryption | Suspicion only [S] |

Sources:
[EU blames Russia (BleepingComputer)](https://www.bleepingcomputer.com/news/security/eu-says-russia-behind-cyberattack-on-satellite-modems-in-ukraine/) ·
[CCDCOE KA-SAT](https://cyberlaw.ccdcoe.org/wiki/Viasat_KA-SAT_attack_(2022)) ·
[Telecom Namibia, Jan 2025](https://www.telecom.na/media-centre/820-satellite-connectivity-restored-satlink-service-restoration-to-resume-to-affected-vsat-customers) ·
[Telecom Namibia, May 2025](https://telecom.na/media-centre/838-telecom-namibia-achieves-full-restoration-of-satellite-connectivity) ·
[Eutelsat statement](https://www.eutelsat.com/media-press/media-centre/news/eutelsat-statement-oneweb-temporary-outage) ·
[The Register](https://www.theregister.com/2025/01/06/eutelsat_oneweb_leap_year) ·
[UCSD paper](https://satcom.sysnet.ucsd.edu/docs/dontlookup_ccs25_fullpaper.pdf) ·
[ACM TechNews summary of FT](https://catless.ncl.ac.uk/risks/go/34/86/10)

**Economic reference.** The Commission's impact assessment SWD(2025) 335 estimates, in a realistic scenario, about **EUR 26 m average cost per cyberattack** and about **EUR 1.17 bn systemic cost per year** (2023 reference). **[P]** These are model estimates, not measured losses from the cases above, and not savings our product delivers. [Impact assessment](https://defence-industry-space.ec.europa.eu/document/download/18cb5e4d-c060-4ca8-b15c-00a45cd5f61a_en?filename=SWD-Impact-assessment-report-part1.pdf)

**Not re-checked [U]:** Viasat's statement on financial impact; Intelsat SEC filing; Tartu, Galileo 2019, GPS 2016 and Starlink 2025 secondary cases.

## 3. Why now: regulation and urgency

| Driver | Status today | Safe wording | Unsafe wording |
|---|---|---|---|
| **NIS2** [S] | Directive covering space; requires risk management incl. business continuity and supply-chain security. Maximum fines for essential entities: at least EUR 10 m or 2% of worldwide turnover (important: EUR 7 m or 1.4%), as the upper limit | "In-scope operators must manage continuity risk; our evidence can support that work" | "Buy us to avoid fines"; "outage penalties" |
| **EU Space Act** [S] | **Proposal, not law** (2025/0335(COD), tabled 25 Jun 2025). EP industry committee voted 19 Nov 2026 (72–1–2). Trilogues still ahead. Original proposal: applies from 1 Jan 2030. Committee changed cyber provisions; EUobserver reports the standalone cyber regime was dropped in favour of NIS2 amendments | "Upcoming EU rules are putting resilience on the agenda" | "Compliant with the EU Space Act"; "required by the Space Act" |
| **EU PQC roadmap**, Jun 2025 [P] | Recommendations to Member States: start by end-2026; critical infrastructure (press release) and high-risk use cases (roadmap) no later than end-2030 | "The EU timeline starts now" | "Every operator is legally obliged to use PQC by 2030" |

Sources: [Addleshaw Goddard on NIS2](https://www.addleshawgoddard.com/en/insights/insights-briefings/2026/technology/nis2-what-happens-organisation-compliance-wrong/) · [GT Law on NIS2 Art. 21](https://www.gtlaw.com/en/insights/2025/8/eu-nis-2-directive-expanded-cybersecurity-obligations-for-key-sectors) · [EUobserver, 19 Nov 2026](https://euobserver.com/249952/meps-gut-eu-commission-plan-for-regulating-space-industries/) · [Agence Europe](https://agenceurope.eu/en/bulletin/article/13985/17/meps-adopt-position-on-space-act) · [Commission PQC page](https://digital-strategy.ec.europa.eu/en/policies/post-quantum-cryptography)

Whether a specific prospect is in NIS2 scope depends on size, role and national transposition. We have not assessed any prospect. SLA penalty values are contractual and we hold no data on them.

### PQC roadmap: what it does and does not say

- The [Commission press release](https://digital-strategy.ec.europa.eu/en/news/eu-reinforces-its-cybersecurity-post-quantum-cryptography) of 23 Jun 2025 gives the end-2030 date for protecting critical infrastructure. **[P]**
- The [roadmap](https://digital-strategy.ec.europa.eu/en/library/coordinated-implementation-roadmap-transition-post-quantum-cryptography) is a set of recommendations aimed at Member States. **[P]** The next points come from a [hosted copy](https://securitydelta.nl/media/com_hsd/report/750/document/Roadmap-on-postquantum-cryptography-PzBJxNUYyeuEdVUacWL696DofZQ-117507.pdf) of the text **[S]**:
  - A data use case is high-risk if losing confidentiality after 10 years or more would still cause significant damage.
  - It points to critical infrastructure in NIS2 scope. It does not mention space, satellite or emergency communications, or QKD.
  - It says quantum-vulnerable public-key mechanisms shall not be used stand-alone after end-2030 for high-risk use cases.
- **Say:** "EU Member States have set out a roadmap: start moving to post-quantum cryptography by the end of 2026, and protect critical infrastructure as soon as possible, no later than 2030."
- **Do not say:** operators are legally bound by these dates; the roadmap names satellite communications; we prove compliance.

### Harvest Now, Decrypt Later (HNDL)

- The Commission states that such "store now, decrypt later" collection is likely already happening, and that long-lived confidential data may be at risk. **[P]**
- In the lab (tested): ML-KEM-768 (NIST FIPS 203) establishes a session secret, HKDF-SHA-256 derives keys, AES-256-GCM protects the payload, and ML-DSA-65 identities authenticate the peers.
- Limits: HNDL protection applies only to traffic protected after migration. It does not recover already-captured traffic. Using a FIPS 203 algorithm is not a validated cryptographic module. FIPS text **[U]**: [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final), [FIPS 204](https://csrc.nist.gov/pubs/fips/204/final)
- EAGLE-1, Europe's space QKD demonstrator led by SES Techcom, is due to launch in late 2027 **[P]** ([ESA](https://www.esa.int/el/articles/eagle-1)). Our QKD is a software emulator.

## 4. Programmes and contracts (market signals, not TAM)

| Programme | Value and type | Relevance | Tag |
|---|---|---|---|
| [IRIS²](https://www.esa.int/articles/esa-to-support-the-development-of-eu-s-secure-communication-satellites-system), Dec 2024 | EUR 10.6 bn total concession cost, 12 years: EU 6 bn, ESA 0.55 bn, private >4 bn. SpaceRISE: SES, Eutelsat, Hispasat | Sovereign secure connectivity | [P] |
| [GOVSATCOM Hub](https://www.euspa.europa.eu/pressroom/press-releases/cyprus-completes-first-operational-use-eu-govsatcom-hub-services-marking) | Initial operations Jan 2026; Cyprus first operational use announced 10 Mar 2026 | Institutional demand signal | [P] |
| [Skynet SDW](https://gov.uk/government/news/400-million-contract-to-operate-military-satellite-communications-system-supports-400-uk-jobs), Feb 2023 | Initial value above GBP 400 m, 6 years, Babcock | Operations of satellites and ground stations | [P] |
| [SES USEUCOM BPA](https://www.ses.com/press-release/us-dod-awards-useucom-bpa-ses-space-defense), Dec 2024 | Ceiling USD 117 m, 5 years | Multi-orbit, multi-band services | Agreement [P], ceiling [S] |
| [US PLEO](https://www.airandspaceforces.com/commercial-satcom-space-force-providers/) | Multi-vendor ceiling raised from USD 900 m to 13 bn; not guaranteed spend | Scale of procurement | [S] |
| [GAO-25-107034](https://www.gao.gov/products/GAO-25-107034), Mar 2025 | DoD moving to an integrated, interoperable SATCOM architecture | Problem signal | Report and direction [P]; data-access detail [U] |
| NATO NSS6G | EUR 1 bn, 2020–2034 | Institutional beneficiary | [U] |
| DSCA Ukraine, Aug 2025 | USD 150 m possible sale | Not a confirmed contract | [U] |
| Viasat PLEO task order, 2025 | Value not equal to PLEO ceiling | Prospect signal | [U] |

**Disclaimer:** these budgets are not our TAM, pipeline or revenue.

## 5. Prospects (none confirmed)

| Prospect | Public signal | Likely buyer role (hypothesis) |
|---|---|---|
| SES Group / SES Space & Defense / SES Techcom | IRIS², USEUCOM, EAGLE-1, Intelsat integration | Director Service Assurance / Engineering |
| Babcock | Skynet SDW | Assurance lead / programme manager |
| Eutelsat | IRIS², OneWeb outage | Head of Network Operations |
| Viasat | KA-SAT, PLEO | Resilience lead |
| SpaceRISE | IRIS² concessionaire | Programme assurance |
| EUSPA / GOVSATCOM integrators | Hub operations | Access via contractors |
| NATO NCIA | NSS6G [U] | Long-term, public procurement |

Entry strategy: sell to a European integrator or private provider first, with an unclassified, synthetic or anonymised pilot.

## 6. Competition

| Alternative | What it is | Our hypothesis of difference | Tag |
|---|---|---|---|
| **CybExer-led consortium** (announced Sep 2026) | Ten companies building end-to-end test and validation of protected satcom linked to IRIS² | Lightweight, repeatable continuity-plus-crypto-policy regression with per-client evidence. Also a possible partner | [P]/[S] |
| **ESA Space Cyber Range** (CybExer, CGI Estonia, Spaceit, CR14) | Space cybersecurity testing and exercise environment | Narrower: recovery allocation under key-source policy | [P] |
| SAThical | ESA business project | Not assessed | [U] |
| In-house NMS, orchestration, scripts | Operator's own tooling | Independent observer and reproducible evidence | Hypothesis |

Sources: [Via Satellite on CybExer and IRIS²](https://www.satellitetoday.com/cybersecurity/2026/09/22/estonian-company-cybexer-to-play-key-role-in-testing-iris%c2%b2-security/) · [ESA Space Cyber Range](https://www.esa.int/Applications/Connectivity_and_Secure_Communications/Estonia_to_host_Europe_s_new_space_cybersecurity_testing_ground)

**We do not claim uniqueness.**

## 7. Claims ledger (strategic keywords)

| Keyword | What we can say | Evidence needed before saying more |
|---|---|---|
| Must-have / SLA insurance | "Find out before an incident whether your backup works under your policy" (a metaphor, not an insurance product) | Interviews on SLA penalties and budget |
| European Digital Sovereignty | "Designed to complement GOVSATCOM / IRIS² assurance needs, using Galileo data" (today: recorded Galileo data assesses two synthetic timing sites; a change in eligibility is shown only with a stricter threshold or a simulated what-if; no OSNMA) | No integration with or endorsement by either programme |
| Zero-Trust Continuity | Design principle: unknown is not safe; new routes stay UNVERIFIED until observed; authentication mandatory | Not a claim of conformance to a zero-trust architecture standard |
| Operational Sustainability | Hypothesis: software-updatable endpoints could adopt PQC and smarter routing without hardware replacement | Asset-level assessment. Does **not** apply to physical QKD, which needs hardware |
| Crypto-agility | The lab switches key source by policy | Not shown on real satellite or terminal hardware |
| HNDL | Section 3 | No evidence any prospect's traffic is being harvested |

## 8. Mandatory disclaimers

1. QKD is emulated in software.
2. The lab, topology, clients and messages are synthetic and isolated.
3. No customer is confirmed.
4. Programme budgets are not TAM.
5. The report is not an accredited certification or proof of regulatory compliance.

## 9. Customer discovery questions

1. Which continuity tests run before acceptance, how long do they take, and who runs them?
2. What evidence do auditors or customers ask for?
3. What happens when two backups share a dependency?
4. Is quantum-safe migration in this or next year's budget?
5. Who approves the budget, and would you pay for an unclassified pilot (hypothesis: EUR 5–15 k)?

| Date/time | Role / organisation type | Key answer | Would pay? |
|---|---|---|---|
| | | | |
