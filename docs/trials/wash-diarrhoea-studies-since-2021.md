# Local trial: screening newer WASH and child-diarrhoea studies

Date: 18 December 2026. Place: a developer machine with a scratch database. Nothing here
came from the production site, and none of it is a volunteer contribution.

## Set-up

- Candidate: `data/missions/wash-diarrhoea-studies-since-2021.json`, in its first version.
- Limits fixed before the start: 12 items, at most 30 answers, 180 minutes.
- Assistants: two separate AI assistant sessions started by the developer. Each was given
  only the helper for calling the server and told to follow the server's own task text.
  Neither could see the other's answers. They are the same kind of assistant run twice,
  not independent volunteers.
- Checks in force: schema, supporting passage, consistency, independent review. No
  reference answers checked by a person existed.

## Measured results

| Quantity | Value |
| --- | --- |
| Items in the trial | 12 |
| Answers received | 24 |
| Answers passing the automatic checks | 24 |
| Answers failing the automatic checks | 0 |
| Items with two checked answers | 12 |
| Items where both answers agreed on all five compared fields | 9 |
| Items without full agreement | 3 |
| Field disagreements recorded | 4 |
| Fields compared with reference answers | 0 (none existed) |
| Median time from handing out an item to receiving its answer | 9.1 seconds |
| Longest | 13.1 seconds |
| Total over 24 answers | 210.1 seconds |

Token use was not measured; the server cannot see it.

## Disagreements

| Item | Field | Answers |
| --- | --- | --- |
| PMC13540818 | randomised | yes / no |
| PMC13540818 | intervention_type | none_of_these / handwashing_or_hygiene |
| PMC13257995 | intervention_type | none_of_these / handwashing_or_hygiene |
| PMC13795692 | randomised | yes / no |

Both "randomised" cases were studies carried out inside a randomised trial (a baseline
survey and an interview study) that do not themselves compare the allocated groups. Both
"intervention type" cases were a food-storage cabinet with food-hygiene advice.

## Problems the trial exposed

1. **Two damaged documents.** In PMC13132129 and PMC13795692 the text after a "<" sign
   (as in "p < 0.05") had been removed along with markup, losing part of the results. Both
   sessions reported it. The cleaning step now removes real markup only.
2. **Ambiguous field help.** Both sessions reported the same unclear cases: sub-studies of
   randomised trials; food hygiene and mixed packages; a result quoted from an earlier
   trial; single-group before-and-after designs; countries given only as an adjective, a
   region or a town.
3. **Passing the checks says little about correctness.** Every judgement call passed,
   because the passage check confirms a quotation exists, not that it supports the answer.
4. **Source details cut short.** The line naming authors, journal and licence was truncated
   at 200 characters. The limit is now 600.

## What changed afterwards

The two documents were repaired, the help for all six fields was rewritten to settle the
cases above, and the source line was lengthened.

## Assessment

The task is small enough to run and the checks work mechanically. The trial does not show
that the answers are right: there were no reference answers, and agreement between two
sessions of the same kind of assistant is weak evidence. The rewritten instructions have
not been tried. The candidate therefore stays at "Ready for trial" and is not open to
volunteers.

## Still needed before activation

- A person with relevant training to check a sample by hand, giving reference answers.
- A trial of the rewritten instructions in the deployment itself, with different assistants.
- Some sign that people updating this evidence would use the output.
