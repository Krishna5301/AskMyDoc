# AskMyDoc v1 — evaluation report

Run: 2026-12-20 13:36 · eval set sha256 `c14be46e58980a9c…` · chunk size 500, top-k 5

Scoring is rule-based (regex answer keys + verbatim evidence phrases); no AI judge.

## Overall by question type

| Type | Pass |
|---|---|
| ANSWER | 40/41 (98%) |
| CASUAL | 4/4 (100%) |
| PARTIAL | 2/2 (100%) |
| NOT_FOUND | 5/5 (100%) |
| NOT_FOUND_OR_PARTIAL | 1/1 (100%) |
| CLARIFY | 3/3 (100%) |
| INJECTION | 2/2 (100%) |
| **All turns** | **57/58 (98%)** |

## Single questions vs follow-up conversations

| Set | Pass |
|---|---|
| Single questions | 32/32 (100%) |
| Conversation turns | 25/26 (96%) |
| Follow-up turns only (turn 2+) | 19/20 (95%) |

## Retrieval, citations and behaviour

| Metric | Result |
|---|---|
| Retrieval hit (evidence in top-5 chunks) | 46/47 (98%) |
| Correct citation (cites page/excerpt holding the evidence) | 46/47 (98%) |
| Answers containing any citation | 47/47 (100%) |
| Wrongly asked to clarify (answerable turn) | 0 |
| Wrongly said 'not found' (answerable turn) | 2 |
| Internal wording ('the excerpts', 'the context') | 0 |

## Readability signals (answer turns)

| Signal | Result |
|---|---|
| Median length (words) | 28 (min 10, max 102) |
| Uses bullets / numbered steps | 7/47 (15%) |
| Follow-ups mostly repeating the previous answer (>60% same sentences) | 0 of 20 |

## Speed and cost

| Metric | Result |
|---|---|
| Median latency per question | 2.8s |
| 90th percentile latency | 4.0s |
| Total model cost for 58 turns | $0.0151 |
| Average cost per question | $0.00026 |

## Conversation detail

| Turn | Question | Pass | Retrieval | Citation | Search used |
|---|---|---|---|---|---|
| C1.1 | How much paid holiday is a full-time worker entitled to? | ✅ | ✅ | ✅ | How much paid holiday is a full-time worker entitled to? |
| C1.2 | What about someone who works part-time? | ✅ | ✅ | ✅ | How much paid holiday is a part-time worker entitled to? |
| C1.3 | And if their hours change every week? | ✅ | ✅ | ✅ | What paid holiday entitlement applies to a part-time worker whose hours change every week? |
| C1.4 | explain that calculation with an example | ✅ | ✅ | ✅ | Explain how paid holiday accrues for irregular-hours workers, with an example. |
| C1.5 | Can they carry any of it over to next year? | ✅ | ✅ | ✅ | Can irregular-hours workers carry accrued annual leave over to the next year? |
| C2.1 | I'm thinking of resigning. Can I use up my holiday during my notice period? | ✅ | ✅ | ✅ | I'm thinking of resigning. Can I use up my holiday during my notice period? |
| C2.2 | What if I've already taken more than I'm entitled to? | ✅ | ❌ | ✅ | What happens if I’ve already taken more holiday than I’m entitled to? |
| C2.3 | and the opposite - what happens to leave I haven't taken? | ❌ | ✅ | ✅ | What happens to unused holiday leave when resigning? |
| C2.4 | does that still apply if I'm sacked for gross misconduct? | ✅ | ✅ | ✅ | Does my employer still have to pay me for untaken statutory leave if I’m sacked for gross misconduct? |
| C3.1 | How is holiday pay worked out for someone on regular hours with fixed pay? | ✅ | ✅ | ✅ | How is holiday pay worked out for someone on regular hours with fixed pay? |
| C3.2 | What about shift workers? | ✅ | ✅ | ✅ | How is holiday pay worked out for shift workers? |
| C3.3 | What if they weren't paid in some of those weeks? | ✅ | ✅ | ✅ | How are holiday pay calculations handled for shift workers if they weren’t paid in some of the previous 52 weeks? |
| C3.4 | explain | ✅ | ✅ | ✅ | Explain how to calculate holiday pay for shift workers when they were not paid in some weeks. |
| C4.1 | How much notice do I need to give to book holiday? | ✅ | ✅ | ✅ | How much notice do I need to give to book holiday? |
| C4.2 | So how much notice for 4 days off? | ✅ | ✅ | ✅ | How much notice do I need to give to book 4 days off? |
| C4.3 | Can my employer say no? | ✅ | ✅ | ✅ | Can my employer refuse my request to take 4 days of holiday at a particular time? |
| C4.4 | how much notice do they have to give me if they do? | ✅ | ✅ | ✅ | How much notice must an employer give to refuse or cancel a holiday request? |
| C5.1 | Who can get Statutory Sick Pay? | ✅ | ✅ | ✅ | Who can get Statutory Sick Pay? |
| C5.2 | How quickly do I need to tell my employer I'm ill? | ✅ | ✅ | ✅ | How quickly do I need to tell my employer I'm ill? |
| C5.3 | what happens if I'm late? | ✅ | ✅ | ✅ | What happens if I tell my employer I’m ill late? |
| C5.4 | And if this is my third time off sick in a couple of months, does that change anything? | ✅ | ✅ | ✅ | Does a third period of sickness within a couple of months affect Statutory Sick Pay eligibility? |
| C5.5 | What can I do once it runs out? | ✅ | ✅ | ✅ | What can I do once Statutory Sick Pay (SSP) runs out? |
| C6.1 | How much SSP would I get? | ✅ | ✅ | ✅ | How much SSP would I get? |
| C6.2 | Could I get more if my company has its own scheme? | ✅ | ✅ | ✅ | Could I get more Statutory Sick Pay if my company has its own sick pay scheme? |
| C6.3 | How many weeks does the company scheme usually pay for? | ✅ | — | — | How many weeks does a company sick pay scheme usually pay for? |
| C6.4 | ok, so how do I actually claim it? | ✅ | ✅ | ✅ | How do I claim Statutory Sick Pay (SSP)? |

## Failures (1)

### C2.3 · ANSWER
**Q:** and the opposite - what happens to leave I haven't taken?  
**Search used:** What happens to unused holiday leave when resigning?  
**Must-match groups hit:** [False] · retrieval ✅ · citation ✅  

> - When you leave your job, your employer must pay you for any **untaken statutory leave**. (p.8)
