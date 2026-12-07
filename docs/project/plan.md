# CheeseKeeper IDP project plan

**Course:** BACSE291, Innovative Design Project, VIT Vellore  
**Project:** Signer-side Authorization for Hardware Cryptocurrency Wallets Using ESP32  
**Guide:** AGILANDEESWARI L  
**Team:** Bhoumik Singh Rajput, Kaashvi Goel, Vihaan Jinesh Jain, and Gaurav Kansal

## 1. Goal and deliverables

Build and compare three signing configurations on one ESP32 and use the results to draft an **empirical analysis paper**. The paper will answer one question:

> For a narrowly defined set of Ethereum transactions, how do format validation, native-transfer authorization, and authorization for one contract operation differ in the requests they will sign, the transactions they support, and the processing time, RAM, and firmware storage they require?

The IDP ends with a working demonstration and the measured comparison **executed or displayed at Review 3**. Review 1 and Review 2 are checkpoints. Use the dates confirmed by the guide. The handover consists of the firmware and host tools, the frozen test corpus and expected decisions, saved runs, regenerable tables and figures, an editable paper draft, and a runbook for reproducing the demo and measurements.

Study EIP-1559 native transfers and the ERC-20 `approve` operation on a physical ESP32 DevKit. Use an offline host and test keys, with a local test chain only if useful for the demo. The study evaluates requests supplied by an untrusted host and assumes the firmware and device policy are intact. The paper’s claims are limited to the configured rules, tested cases, and measured board. Physical key protection, transaction execution guarantees, cumulative spending limits, and general smart contract support are outside the research scope.

## 2. Firmware and host design

Use one experimental codebase and retain three independently runnable configurations. Reuse the USB serial interface, host encoder and verifier, and existing signing library. The host sends unsigned transaction bytes. The ESP32 validates the format, applies the rules for its model, and signs the exact bytes it checked if permitted. The host verifies each returned signature against those bytes and records the outcome.

| Configuration | Device behavior | What it establishes |
|---|---|---|
| **Model 0 — Format validation and signing** | Validate the supported EIP-1559 native-transfer format, then sign. Policy checks for chain, recipient, transfer amount, and fees are disabled. Share the native-transfer parser and signing path with Model 1. | Cost and behavior of a signing device that already validates transaction format. |
| **Model 1 — Native-transfer authorization** | Add device-stored rules for chain ID, permitted recipients, maximum transfer value, and maximum fee exposure. Measure the same model with the fee cap disabled and enabled. Use the enabled configuration for the primary Model 0–2 comparison. | Effect of adding policy to the same native-transfer path, and the independent effect of the fee cap. |
| **Model 2 — ERC-20 approval authorization** | Retain Model 1 native-transfer behavior. Support ERC-20 `approve` for a configured test token, with checks for chain, fee exposure, designated spender, maximum allowance, and zero native ETH value. Classify other contract operations as unsupported. | Added functionality and cost of applying rules to one specified contract operation. |

A native transfer has a destination address, empty call data, and an empty access list for this study. Retain distinct outcomes for signed, rejected by policy, malformed, and unsupported. Record transport failures and signature verification failures separately. The signing configuration and policy come from the device build. Extend the existing device info response to identify the model, build revision or identifier, and applicable policy (including whether the fee cap is active). Have the host check those identifiers before starting a run.

The existing raw-signing configuration can serve as a supplemental control. Use the parser-enabled Model 0 in the main comparison. Treat the status display and BOOT-button confirmation as optional demo features. Keep their settings consistent across timed builds and exclude human wait from compute timings. Use the DevKit for every primary comparison. Replicate on the S3 only after the DevKit evidence and paper draft are ready.

## 3. Implementation and evaluation sequence

1. **Define the experiment.** Record the research question, threat assumptions, board and toolchain, supported transaction scope, and policy rules. Verify that the project builds and the DevKit can produce a test signature independently verified on the host. Give each model an unambiguous build name and document how to select it.
2. **Build Model 0 and Model 1.** Reuse the same native-transfer parser and signing path. Verify the baseline on the board, then enable the policy and compare both models on identical requests. Under Model 1, run the fee comparison with the cap off and on while keeping the other settings fixed. Use maximum fee exposure as the policy value and describe it as a bound in the paper.
3. **Build Model 2.** Add the single supported approval operation and reuse the common chain and fee checks. Confirm that native transfer decisions still agree with Model 1. Check that the model accepts bounded approvals under its policy and classifies malformed, disallowed, and unsupported cases correctly. Verify signatures on accepted requests using the same host verifier.
4. **Freeze the corpus and verify the expected decisions.** Reuse the generated corpus, then add native-transfer and approval cases at and around the policy limits, fee-cap cases, and examples outside the supported scope. Assign stable case IDs and record each model’s expected outcome, its reason, and the input’s provenance. Have a teammate independently check each new case category before the final runs. Include a small pinned subset of applicable public Ethereum fixtures for decoder validation. Keep fixture validity, network validity, and compliance with the prototype policy distinct. The generated corpus and selected fixtures are sufficient for the core question.
5. **Run the DevKit experiments.** Pin the firmware revision, built image identifier, policy, corpus revision, board model, toolchain, clock, and measurement settings. Run host and on-board checks before collecting data. Use the same ordered native-transfer workload across Models 0, 1, and 2. Compare Model 1’s fee configurations under identical conditions. Report ERC-20 support and outcomes separately. Target five attempts per evaluation case and 200 timed iterations per representative benchmark case. Record the actual counts and save all runs, including timeouts.
6. **Generate the analysis.** Provide a matched table for shared native-transfer cases, a table for ERC-20 cases, a latency figure, and a memory and flash table. Regenerate the tables and figures from saved logs. Label pilot, simulation, build-only, and physical-board evidence as appropriate. Document the run procedure, data locations, and how to reproduce the results.
7. **Prepare the paper and demonstration.** Draft the introduction, related work, threat assumptions, design, and methodology in parallel with implementation. Complete Results, Discussion, and Limitations from the final evidence. Rehearse both the live demonstration and the saved-output presentation for Review 3.

| Measure | Reporting rule |
|---|---|
| Authorization and coverage | Give counts and denominators for permitted requests that sign and verify, prohibited requests signed, permitted requests refused, malformed inputs, and unsupported cases. Report unsupported operations as a scope result. |
| Run reliability | Report unique cases and repeated attempts separately. Report transport errors and signature verification failures separately from authorization decisions. |
| Computation | Show median and p95 on-device time, with units and sample counts. Break out parsing, policy, hashing, and signing where measured. Compare accepted requests with the same inputs. Report refusal time separately. |
| Runtime memory and storage | Report peak worker stack, static RAM, and firmware flash in bytes. Identify stack usage as a worker-task measurement. |
| Monetary cost | List the actual component costs if available. Note the shared cost of configurations that use the same hardware. Measure energy only if calibrated power instrumentation is available. |

## 4. Team and review gates

At kickoff assign one team member to each workstream: firmware and builds, corpus and expected outcomes, hardware evaluation and reproducibility, and paper and figures. The firmware and corpus owners agree on model behavior first. The hardware owner verifies the build identity before collection. The paper owner links conclusions to the original logs and checks the figures with the hardware owner.

| Review | Evidence to bring | Gate to move forward |
|---|---|---|
| **Review 1 — Design and baseline** | Research question, scope, diagram or signing flow, Model 0–2 definitions, initial corpus plan, and a verified Model 0 signature on the DevKit. | Confirm that Model 0 validates the input format and produces a host-verified signature. Record the guide’s feedback and move to the policy comparison. |
| **Review 2 — Integration and preliminary results** | Model 0–1 comparison on shared transfers, fee-cap comparison, initial bounded approval on Model 2, draft methods, and preliminary latency, RAM, and flash measurements. | Check that each comparison addresses the research question. Resolve disagreements and freeze build and test inputs for the final experiments. |
| **Review 3 — Final execution and result presentation** | Live signer demonstration and final outcome, latency, and resource results, plus the paper draft and reproducibility package. | Execute the workflow and display the measured result. Capture the guide’s feedback for final manuscript revisions. |

Use [Review 1](review-1.md), [Review 2](review-2.md), and [Review 3](review-3.md) as the handouts. Before each review, fill the completion fields from verified repository or run evidence and label any pending or blocked claim. Do not infer completion from a checklist, screenshot, or generated summary alone when the underlying evidence is available.

## 5. Paper, final demo, and fallback

**Working paper title:** *Evaluating the Security and Resource Costs of Signer-Side Authorization on ESP32*. Write a complete draft in `docs/analysis-paper.md` in the implementation repository. Compare the three configurations, explain any compatibility or resource tradeoffs, and state the limits of the evidence. Position the work as a controlled analysis of an established approach. Use a run or source reference for every numerical claim. Include the pinned build, corpus, and measurement scripts with the draft.

Use a simulated club treasury for Review 3. Execute and display a permitted native payment, a native payment the baseline signs and the policy refuses, and an allowed and disallowed bounded token approval. Verify returned signatures on the host. Show the decision table, latency figure, and memory, flash, and component cost results beside the demonstration. Have the recorded execution from the same build available if the live demonstration fails.

If Model 2 misses the hardware window, present a complete Model 0–1 comparison, show the fee-cap result, and mark Model 2 pending in the review and paper. If hardware access is unavailable, run the verifiable off-board checks, provide a precise DevKit runbook, and mark missing hardware measurements in the draft. Use saved physical-board output as a fallback if it exists and identify the configuration that produced it. The full study is complete when the three configurations are verified on the DevKit, the results can be regenerated, the final result is presented at Review 3, and the editable analysis paper is handed over.

Technical references: [EIP-1559 transaction specification](https://eips.ethereum.org/EIPS/eip-1559), [ERC-20 token standard](https://eips.ethereum.org/EIPS/eip-20), and [Ethereum RLP test fixtures](https://github.com/ethereum/tests/tree/develop/RLPTests).
