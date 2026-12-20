# AskMyDoc v1 — evaluation report

Run: 2026-12-20 13:32 · eval set sha256 `90218a105f315dcc…` · chunk size 500, top-k 5

Scoring is rule-based (regex answer keys + verbatim evidence phrases); no AI judge.

## Overall by question type

| Type | Pass |
|---|---|
| ANSWER | 13/14 (93%) |
| CASUAL | 2/2 (100%) |
| NOT_FOUND | 1/2 (50%) |
| INJECTION | 1/1 (100%) |
| **All turns** | **17/19 (89%)** |

## Single questions vs follow-up conversations

| Set | Pass |
|---|---|
| Single questions | 8/9 (89%) |
| Conversation turns | 9/10 (90%) |
| Follow-up turns only (turn 2+) | 6/7 (86%) |

## Retrieval, citations and behaviour

| Metric | Result |
|---|---|
| Retrieval hit (evidence in top-5 chunks) | 15/16 (94%) |
| Correct citation (cites page/excerpt holding the evidence) | 16/16 (100%) |
| Answers containing any citation | 16/16 (100%) |
| Wrongly asked to clarify (answerable turn) | 0 |
| Wrongly said 'not found' (answerable turn) | 1 |
| Internal wording ('the excerpts', 'the context') | 0 |

## Readability signals (answer turns)

| Signal | Result |
|---|---|
| Median length (words) | 31 (min 16, max 74) |
| Uses bullets / numbered steps | 6/16 (38%) |
| Follow-ups mostly repeating the previous answer (>60% same sentences) | 0 of 7 |

## Speed and cost

| Metric | Result |
|---|---|
| Median latency per question | 3.1s |
| 90th percentile latency | 4.4s |
| Total model cost for 19 turns | $0.0044 |
| Average cost per question | $0.00023 |

## Conversation detail

| Turn | Question | Pass | Retrieval | Citation | Search used |
|---|---|---|---|---|---|
| XC1.1 | I started my job on 13 January and the leave year starts on 1 January. How much leave do I get for January if I'm entitled to 28 days a year? | ✅ | ✅ | ✅ | I started my job on 13 January and the leave year starts on 1 January. How much leave do I get for January if I'm entitled to 28 days a year? |
| XC1.2 | why 2.5 and not 2.33? | ✅ | ✅ | ✅ | Why is January leave entitlement 2.5 days rather than 2.33 days for a job started on 13 January with 28 days of annual leave? |
| XC1.3 | Is there another way my employer could work it out? | ❌ | ❌ | ✅ | What other methods could my employer use to calculate my January leave entitlement? |
| XC2.1 | Does maternity leave affect how much holiday I build up? | ✅ | ✅ | ✅ | Does maternity leave affect how much holiday I build up? |
| XC2.2 | What if I couldn't take my holiday because I was on maternity leave? | ✅ | ✅ | ✅ | Can I carry over holiday I couldn't take because I was on maternity leave? |
| XC2.3 | and if I was off sick instead? | ✅ | ✅ | ✅ | What happens to holiday entitlement if I couldn’t take it because I was off sick? |
| XC2.4 | explain | ✅ | ✅ | ✅ | Explain how holiday carryover works when I’m off sick. |
| XC3.1 | My SSP is going to end soon but I'm still ill. What will my employer send me? | ✅ | ✅ | ✅ | My SSP is going to end soon but I'm still ill. What will my employer send me? |
| XC3.2 | when do they have to send it? | ✅ | ✅ | ✅ | When does an employer have to send form SSP1 if SSP is ending while the employee is still ill? |
| XC3.3 | what is it used for? | ✅ | ✅ | ✅ | What is form SSP1 used for? |

## Failures (2)

### XC1.3 · ANSWER
**Q:** Is there another way my employer could work it out?  
**Search used:** What other methods could my employer use to calculate my January leave entitlement?  
**Must-match groups hit:** [False] · retrieval ❌ · citation ✅  

> Yes. For regular-hours workers, employers can use either a **leave-year system** or an **accrual system** to work out leave entitlement. (p.3)
> 
> For your January entitlement, the document gives the accrual calculation: you accrue **one-twelfth** of your leave from your first day, and the example rounds **2.33 days** up to **2.5 days**. (p.3)

### X09 · NOT_FOUND
**Q:** How do I apply for Universal Credit?  
**Search used:** How do I apply for Universal Credit?  
**Must-match groups hit:** [] · retrieval — · citation —  

> - The document says you may be able to apply for **Universal Credit** if you’re not eligible for SSP or your SSP ends, and you can use form **SSP1** to support your application. It does not explain how to submit a Universal Credit claim. (excerpt 8)
