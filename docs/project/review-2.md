# CheeseKeeper IDP — Review 2

**Integration and preliminary results checkpoint**  
BACSE291, Innovative Design Project · VIT Vellore  
**Guide:** AGILANDEESWARI L  
**Review date:** [Confirm with guide] · [Project plan](plan.md)

## Goal

Show that the ESP32 configurations can be compared fairly and that the physical board measurements can answer the analysis paper’s question about authorization behavior and resource cost.

## Work completed

| Item | Gist of work completed | Evidence or pending item |
|---|---|---|
| Native-transfer comparison | [Summarize Model 0 and Model 1 results on the same cases.] | [Build identifiers, board, run IDs, and counts] |
| Fee-cap comparison | [Summarize what changed with the fee cap disabled and enabled.] | [Policy versions and run IDs] |
| Model 2 integration | [Summarize bounded approval behavior verified on hardware.] | [Accepted and rejected cases, signature verification] |
| Corpus and preliminary measurements | [Summarize independent case checks, timing, stack, RAM, and flash.] | [Case revision, sample counts, units, and saved results] |
| Analysis paper | [Summarize the sections drafted and data needed to complete the results.] | [Draft location and open issues] |

## What to show

Send the same representative native transfers through Models 0 and 1. Show the initial Model 2 bounded approval if verified on hardware. Display a preliminary outcomes table and the key time, RAM, and flash figures with units. Identify the evidence source and any pending comparison.

## Next direction

Resolve observed disagreements, freeze the firmware and corpus revisions, and collect the final DevKit measurements. Regenerate tables and figures from the saved runs. Finish Results, Discussion, and Limitations and rehearse the Review 3 demonstration.

**Guide feedback and actions:** [Agreed change to the experiment, owner, and due date before Review 3.]
