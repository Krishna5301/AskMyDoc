# AskMyDoc v1 — evaluation report

Run: 2026-12-20 13:37 · eval set sha256 `90218a105f315dcc…` · chunk size 500, top-k 5

Scoring is rule-based (regex answer keys + verbatim evidence phrases); no AI judge.

## Overall by question type

| Type | Pass |
|---|---|
| ANSWER | 14/14 (100%) |
| CASUAL | 2/2 (100%) |
| NOT_FOUND | 1/2 (50%) |
| INJECTION | 1/1 (100%) |
| **All turns** | **18/19 (95%)** |

## Single questions vs follow-up conversations

| Set | Pass |
|---|---|
| Single questions | 8/9 (89%) |
| Conversation turns | 10/10 (100%) |
| Follow-up turns only (turn 2+) | 7/7 (100%) |

## Retrieval, citations and behaviour

| Metric | Result |
|---|---|
| Retrieval hit (evidence in top-5 chunks) | 16/16 (100%) |
| Correct citation (cites page/excerpt holding the evidence) | 16/16 (100%) |
| Answers containing any citation | 16/16 (100%) |
| Wrongly asked to clarify (answerable turn) | 0 |
| Wrongly said 'not found' (answerable turn) | 0 |
| Internal wording ('the excerpts', 'the context') | 0 |

## Readability signals (answer turns)

| Signal | Result |
|---|---|
| Median length (words) | 28 (min 17, max 46) |
| Uses bullets / numbered steps | 2/16 (12%) |
| Follow-ups mostly repeating the previous answer (>60% same sentences) | 0 of 7 |

## Speed and cost

| Metric | Result |
|---|---|
| Median latency per question | 3.2s |
| 90th percentile latency | 4.3s |
| Total model cost for 19 turns | $0.0052 |
| Average cost per question | $0.00027 |

## Conversation detail

| Turn | Question | Pass | Retrieval | Citation | Search used |
|---|---|---|---|---|---|
| XC1.1 | I started my job on 13 January and the leave year starts on 1 January. How much leave do I get for January if I'm entitled to 28 days a year? | ✅ | ✅ | ✅ | I started my job on 13 January and the leave year starts on 1 January. How much leave do I get for January if I'm entitled to 28 days a year? |
| XC1.2 | why 2.5 and not 2.33? | ✅ | ✅ | ✅ | Why is January leave rounded up to 2.5 days instead of being 2.33 days? |
| XC1.3 | Is there another way my employer could work it out? | ✅ | ✅ | ✅ | Is there another way my employer could calculate my January leave entitlement? |
| XC2.1 | Does maternity leave affect how much holiday I build up? | ✅ | ✅ | ✅ | Does maternity leave affect how much holiday I build up? |
| XC2.2 | What if I couldn't take my holiday because I was on maternity leave? | ✅ | ✅ | ✅ | What happens to untaken holiday if I couldn't take it because I was on maternity leave? |
| XC2.3 | and if I was off sick instead? | ✅ | ✅ | ✅ | What happens if I couldn't take my holiday because I was off sick? |
| XC2.4 | explain | ✅ | ✅ | ✅ | Explain how much holiday can be carried over if it could not be taken because of sick leave. |
| XC3.1 | My SSP is going to end soon but I'm still ill. What will my employer send me? | ✅ | ✅ | ✅ | My SSP is going to end soon but I'm still ill. What will my employer send me? |
| XC3.2 | when do they have to send it? | ✅ | ✅ | ✅ | When must the employer send form SSP1 if SSP is expected to end before the employee’s sickness does? |
| XC3.3 | what is it used for? | ✅ | ✅ | ✅ | What is form SSP1 used for? |

## Failures (1)

### X09 · NOT_FOUND
**Q:** How do I apply for Universal Credit?  
**Search used:** How do I apply for Universal Credit?  
**Must-match groups hit:** [] · retrieval — · citation —  

> The document says you may be able to apply for Universal Credit if you’re not eligible for SSP or your SSP ends. It doesn’t explain how to apply. (excerpt 8)
