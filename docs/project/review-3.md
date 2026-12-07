# CheeseKeeper IDP — Review 3

**Final execution and analysis paper presentation**  
BACSE291, Innovative Design Project · VIT Vellore  
**Guide:** AGILANDEESWARI L  
**Review date:** [Confirm with guide] · [Project plan](plan.md)

## Goal

**Execute the final signer demonstration and display the measured comparison.** Explain what the analysis paper found about which requests each authorization layer signs, what it supports, and what it costs on the same ESP32.

## Work completed

| Item | Gist of work completed | Evidence or pending item |
|---|---|---|
| Prototype | [State which models were verified on the DevKit.] | [Source revision, board, and build identifiers] |
| Experiments | [Summarize workloads, repetitions, and any test or transport limitations.] | [Frozen corpus, raw run IDs, and measurement procedure] |
| Main findings | [State the measured differences in signing behavior, support, latency, stack, RAM, and flash.] | [Outcome table, plot, and resource table] |
| Analysis paper and handover | [Summarize the conclusions, limitations, and state of the editable draft.] | [Draft, demo runbook, and reproduction instructions] |

## Demonstration and final results

1. Submit one permitted test payment in the simulated club treasury and show the verified signature.
2. Submit the same valid-format, out-of-policy transfer under Models 0 and 1. Show and explain the two decisions.
3. Demonstrate a permitted bounded ERC-20 approval under Model 2 and a request above its allowance limit. Show the verified signature or refusal for each request as appropriate.
4. Display the final decision table, latency figure, and memory, flash, and component cost results. Identify the exact board and builds, then explain the limits of the findings.

Keep saved physical-board output available for the same cases if the live setup fails. Identify any model or measurement still pending. If Model 2 missed the hardware window, present the verified Model 0–1 and fee comparison and label Model 2 pending.

## Handover and next direction

Provide the editable paper, firmware revision, frozen corpus, raw logs, figures, and reproduction instructions. Record the guide’s feedback, assign final manuscript revisions, and decide whether replication on the S3 is needed before submission.

**Guide feedback and actions:** [Revision, owner, and agreed completion date.]
