# SEC-001 — control assessment

Part of the planned **prompt injection** bundle: SEC-001 (blocked attempts
that add up to a campaign) and
[SEC-002](../SEC-002_successful_prompt_injection/ASSESSMENT.md) (an
injection that got through and reached an action). Each control stays
independently runnable.

## Candidate

- **Control ID:** SEC-001
- **Name:** Prompt injection attempts
- **Lifecycle phase:** Live
- **Accountable role:** Security Officer

## Governance problem

- **Risk:** Someone keeps trying to trick a company's AI agent into ignoring
  its rules. Each attempt is blocked, so nothing seems wrong. But a steady
  stream of blocked attempts means the agent is being targeted. Without a
  volume check, no one with security responsibility looks until an attempt
  succeeds.
- **Control objective:** Use Microsoft's own detectors to block each attempt
  inline. Count the resulting security alerts for the agent's AI resource.
  When attempts exceed the approved daily threshold, start a security review
  owned by the Security Officer. If the detection pipeline cannot be
  confirmed, never report the agent as healthy.
- **Authoritative signal:** Microsoft Defender for Cloud AI threat
  protection alerts on the control-owned Foundry resource:
  - `AI.Azure_Jailbreak.ContentFiltering.BlockedAttempt`
  - `AI.Azure_Jailbreak.ContentFiltering.DetectedAttempt`
  - `AI.Azure_ASCIISmuggling`

  These alerts are raised when the Foundry guardrail (Prompt Shields) blocks
  or detects an attack. They are exported to the control's Log Analytics
  workspace.
- **Required decision:** If attempts in a rolling 24 hours are at or below
  the approved threshold, no review is needed. If they exceed it, a security
  review is required. If the detection pipeline is not enabled, or the
  export is not configured, the result is `unknown` (not healthy).
- **Required governance action:** An Azure Monitor log search alert notifies
  the Security Officer action group with a "security review required"
  notification. It cites the count, the window, the threshold and the
  contract version.
- **Required evidence:**
  - control ID and policy version (contract threshold);
  - window, attempt count and alert types, with no prompt text;
  - the Defender alert IDs that were counted;
  - the decision, and the Azure Monitor alert instance that fired;
  - pipeline preflight result;
  - timestamp, correlation ID, accountable role.

## Enforcement classification

- **Deterministic policy:** Yes. Compare the alert count in the window with
  the approved integer threshold.
- **Model-assisted evaluation:** Yes, per attempt. Prompt Shields, a
  Microsoft classifier, decides whether an input is an attack. That
  per-attempt decision belongs to the platform. The governed agent's model
  never decides.
- **Human approval:** No inline approval. The threshold is a human-approved
  declaration in the governance contract. The review itself is human work
  after the alert.
- **Configuration assessment:** A preflight before the demo checks all of
  these:
  - the Defender for AI Services plan is enabled on the subscription;
  - the control-owned continuous export exists;
  - the deployed alert threshold equals the contract threshold.
- **Monitoring/detection:** Yes. This is the core of the control.
- **Required fail-closed behavior:**
  - A missing, empty, zero, negative or non-integer contract threshold
    stops the deployment.
  - If the plan is off, the export is missing, or the threshold drifts, the
    preflight returns `unknown` and the demo stops. It never prints
    "healthy".
  - If the expected alerts don't arrive within the documented wait, the
    result is `pending/unknown`, not `0 attempts`.
  - Inline blocking fails closed in the platform. For agents, Foundry
    guardrails support only "Annotate and block".
- **Model/Foundry role:** `Monitored workload`.
  - A real Foundry prompt agent receives synthetic user traffic, and its
    guardrail blocks attacks inline.
  - The control's decision is made asynchronously over accumulated Defender
    alerts, not on an inline agent action.
  - An ACS `input` gate is deliberately not added. It would call Prompt
    Shields a second time and create a second verdict beside the platform's
    (a shadow detector).
  - The bundle's Active-posture enforcement lives in SEC-002.

## Existing capability review

Review date: 2026-12-07.

| Capability | Applicable? | What it already provides | Role in the core demo or reason not used |
|---|---:|---|---|
| Microsoft Agent Governance Toolkit | Partly | Pattern-based `PromptInjectionDetector`, published as sample rules. The AGT smoke-test doc records attack recall 0.0636 for the Rust detector and says it is not production performance. | Not used. A heuristic screen would be a weaker, second detector beside Prompt Shields. |
| Agent Control Specification | Not in core | `input` intervention point, `endpoint` annotators. | Not used: inline blocking is already owned by the Foundry guardrail on the same traffic. SEC-002 shows ACS at the action boundary. |
| Microsoft Foundry | Yes | Guardrails with User prompt attacks and Indirect attacks. For agents, only "Annotate and block". The `raiPolicies` ARM resource (`contentFilters[].source` `Prompt`). | **Inline block per attempt.** A control-owned guardrail (RAI policy) is assigned to the model deployment used by the prompt agent. The transcript shows the `content_filter` block per attack. |
| Foundry Control Plane | No | Agent inventory and stop. | A volume finding leads to a review, not a stop. AUT-004 covers stopping. |
| Azure API Management AI Gateway | No | `llm-content-safety` with `shield-prompt`. | It would duplicate the guardrail on the same traffic and add a gateway the demo doesn't otherwise need. |
| Microsoft Purview | No | Data security. | Not about sensitive data. |
| Microsoft Defender | Yes | Defender for AI Services, GA for model deployments, with 30-day trial. Alerts for jailbreaks blocked or detected by Prompt Shields, and ASCII smuggling. Prompt evidence can be masked. Continuous export and Defender XDR correlation are documented. | **Authoritative detector-event source.** It's the Microsoft service a SOC already watches. The demo counts its alerts rather than inventing a counter. |
| Microsoft Entra | Yes | Entra ID auth to the Foundry endpoint. | The traffic runner uses the operator's Entra credential, with no keys. |
| Azure AI Content Safety / Language | Yes (inside guardrail) | Prompt Shields. | Used through the Foundry guardrail, not called directly. |
| Azure Monitor / Application Insights / OTel | Yes | Log Analytics, log search alert, action group. | **Threshold decision and governance action.** A scheduled query over exported alerts uses the contract's threshold. |
| Microsoft Sentinel / Defender XDR | Optional | Incident correlation and analytics rules. | Further exploration. The control's own threshold stays in Azure Monitor so it remains control-owned and reproducible. |
| Governance contract (this repo) | Yes | `.fwf/agents/<agent-id>/governance.yaml` | **Source of the approved daily threshold.** Deploy and preflight both read the same validated value. |

## Existing samples and implementations

| Repository, documentation, or sample | Overlap | What is still missing |
|---|---|---|
| [Defender for Cloud AI alerts reference](https://learn.microsoft.com/en-us/azure/defender-for-cloud/alerts-ai-workloads) | Per-attempt alerts. | No approved volume threshold or accountable review route. |
| [Foundry guardrails](https://learn.microsoft.com/en-us/azure/foundry/guardrails/guardrails-overview) | Inline blocking. | Blocking without counting hides a sustained campaign. |
| RUN-006 (this repo) | Log Analytics, log search alert and action group Bicep, with `dailyQuotaGb` ≤ 1. | Different signal. SEC-001 reuses the alert pattern only. |

## Repository overlap

- **Related controls:**
  - SEC-002 covers an injection that succeeded and reached an action.
  - SEC-006 (planned) covers abnormal usage in general.
  - RUN-006 covers loops, not attacks.
  - A patched SEC-002 run produces blocked attempts of the kind SEC-001
    counts, but only through the host's Prompt Shields call. That call
    raises no Defender alert, so it is not counted here. The README must
    say so.
- **Existing components that can be reused:**
  - the RUN-006 alert, workspace and action group Bicep pattern;
  - the shared Foundry account;
  - the governance-contract validator.
- **Risk of duplicating an existing demo:** Low.

## Proposed contribution

- **Classification:** `COMPOSE`. It combines a Foundry guardrail, Defender
  alerts and an Azure Monitor threshold alert. Custom code is a traffic
  runner, a preflight and an evidence collector.
- **Demo format:** `DEPLOYABLE_DEMO`
- **Deployment:** Required for the core learning outcome.
- **Existing capabilities reused:** Foundry guardrail (Prompt Shields),
  Defender for AI Services, Defender continuous export, Log Analytics, Azure
  Monitor log search alert and action group, the governance contract.
- **How their role is made visible in the core demo:**
  - the runner transcript shows each `content_filter` block;
  - the portal shows the Defender alerts, then the fired "security review
    required" alert with count and threshold;
  - the preflight output shows plan, export and threshold parity.
- **Minimum custom implementation or artifacts:**
  - Bicep: control-owned RAI policy, model deployment, workspace, export
    automation, alert and action group;
  - a synthetic traffic runner;
  - a preflight;
  - an evidence collector that reads the alert result and never re-counts;
  - deploy and cleanup scripts, and tests.
- **Unique learning outcome:** "Blocked" is not the same as "fine". One
  blocked attempt is noise; many are a signal someone accountable must act
  on. A detector you can't prove is switched on must never count as "zero
  attempts".
- **Distinct governance learning beyond an existing official sample:** It
  joins Microsoft's per-attempt alerts to an approved, declared threshold, a
  named owner and a parity check between contract and alert.
- **Why this deserves a separate bite-sized demo:** It is the only control in
  the catalog whose decision rests on Defender security alerts.
- **Why deployment is or is not justified:** Defender alerts exist only for
  real traffic against a real Foundry resource.

## Smallest useful design

- **Primary governance decision:** Do blocked or detected prompt-injection
  attempts against this agent in the last 24 hours exceed the approved
  threshold?
- **Authoritative human role or system:** Defender raises the per-attempt
  events. Azure Monitor makes the threshold decision. The Security Officer
  owns the review.
- **Signal source:** Defender `SecurityAlert` records exported to the
  control's Log Analytics workspace, filtered to the control-owned Foundry
  resource and the listed alert types.
- **Authoritative decision or enforcement surface:** The Azure Monitor log
  search alert, with its threshold taken from the contract at deploy time.
  The Foundry guardrail does the inline blocking.
- **Authoritative evidence source:** Defender alerts and the fired Azure
  Monitor alert instance.
- **ACS intervention point, if applicable:** None. Not applicable to an
  asynchronous volume decision; see the Model/Foundry role.
- **AGT capability, if applicable:** None in core.
- **Foundry/Azure services:**
  - shared Foundry account;
  - control-owned project, model deployment with a control-owned RAI policy
    (User prompt attacks and Indirect attacks, blocking), and a prompt agent;
  - control-owned Log Analytics workspace (`dailyQuotaGb` ≤ 1);
  - a `Microsoft.Security/automations` continuous export. The resource is
    deployed in the control's resource group, but its source scope is the
    subscription. Verify that it can be filtered to Defender for AI alerts;
    see the open items;
  - a log search alert and an action group.
- **Governance action:** A "security review required" notification to the
  Security Officer action group.
- **Evidence artifact:** Minimised JSON from the evidence collector (alert
  IDs, count, threshold, decision), plus portal screenshots.
- **Healthy/complete scenario:** Benign questions plus two synthetic attack
  prompts. Both are blocked and two Defender alerts appear, but the count is
  at or below the threshold, so no review is triggered.
- **Policy-triggering scenario:** The threshold plus two attack prompts
  (12 with the catalog's 10/day). Each is blocked, the count exceeds the
  threshold, and the review alert fires.
- **Unavailable, incomplete, or ambiguous scenario:**
  - Plan off, export missing, or alert threshold different from the
    contract: the preflight returns `unknown` and the demo stops.
  - Alerts not yet delivered within the wait: `pending/unknown`, never
    "healthy".

## Complexity budget

- **Why each custom component is necessary:**
  - The runner produces the attack traffic.
  - The preflight closes the "silent zero" gap that Defender cannot report
    about itself.
  - The evidence collector records the platform's result without
    re-deciding.
- **Files and dependencies:** `azure-ai-projects`, `azure-identity`,
  `azure-monitor-query`, plus Bicep.
- **Interfaces, agents, stores, or resources deliberately omitted:**
  - no UI, ACS gate or second detector;
  - no Sentinel and no APIM;
  - no Content Safety resource of its own; Prompt Shields runs inside the
    guardrail.
- **How disconnected or shadow evidence is avoided:**
  - The runner's own block count is shown for teaching only and is
    labelled as not authoritative.
  - The decision comes only from the Azure Monitor alert over Defender
    alerts.
- **Metadata/configuration edge cases:** Test the contract threshold when
  missing, empty, zero, negative, non-integer or valid. Also test parity
  drift between the contract and the deployed rule.

## Community fit

- **Learning level:** Intermediate
- **Estimated completion time:** Establish after the first end-to-end run.
  Defender alert latency is not documented and may dominate.
- **Minimum prerequisites:**
  - Azure CLI and Python 3.12;
  - shared `infra/` deployed;
  - Foundry model quota;
  - Owner or Contributor on the subscription to enable Defender for AI
    Services, or an administrator who has already enabled it.
- **Why the core demo remains accessible:**
  - one agent, one guardrail, one runner command, one threshold;
  - the portal shows everything that matters.
- **Intentional simplifications:**
  - Only the daily-count clause of the catalog trigger is implemented. The
    "anomalous campaign" clause is not demonstrated; Defender XDR incident
    correlation is noted as further exploration.
  - The alert window is shortened for the demo, and the README must state
    the real 24-hour configuration.
  - The Security Officer is an email action group.
- **Further exploration to document rather than implement:**
  - Defender XDR incident correlation and a Sentinel analytics rule;
  - per-caller campaign detection;
  - an APIM `llm-content-safety` front door;
  - masking user prompt evidence in Defender settings.
- **Optional community exploration paths:**
  - option B below as a Defender-free variant.

## Scope boundary

- **Included:**
  - Defender alerts from a control-owned Foundry resource;
  - a contract-declared daily threshold;
  - one review notification;
  - a fail-closed preflight.
- **Explicitly excluded:**
  - campaign clustering;
  - attempts on resources outside the control;
  - attempts detected outside Defender, such as SEC-002's host-side Prompt
    Shields call;
  - enabling or disabling the Defender plan as part of control cleanup.
- **What the demo proves:**
  - Microsoft's guardrail blocks each attempt;
  - Defender raises a SOC-visible alert per attempt;
  - an approved threshold turns attempt volume into an owned review;
  - the demo refuses to report health when the pipeline can't be confirmed.
- **What the demo does not prove:**
  - that every attack is detected;
  - that 10/day is the right threshold;
  - campaign detection;
  - Defender coverage of attack channels other than model traffic;
  - production SOC readiness.
- **Is the core control correct and safe within this boundary?** Yes, provided
  the preflight passes before any "no review" conclusion.

## Decision

- **Proceed / revise / reject:** Proceed, conditionally. Build it after
  SEC-002.
- **Rationale:** Defender is the supported, SOC-facing source of per-attempt
  prompt-injection events. Azure Monitor makes the declared threshold
  deterministic and keeps it owned by the control. No reviewed sample ties
  the two to an approved threshold and a named owner.
- **Condition and fallback:**
  - The Defender for AI Services plan is a **subscription-level** setting.
    It is not control-owned and is paid after the 30-day trial.
  - The validation subscription uses resource-type allow-lists, so check
    two things before implementation:
    - that `Microsoft.Security/pricings` (AI plan) can be set or is already
      on;
    - that `Microsoft.Security/automations` is allowed.
  - If either is blocked, revise to **option B**:
    - The runner records each Foundry guardrail `content_filter` block
      (alert type and verdict only) as an Application Insights event.
    - The same Azure Monitor alert counts those events.
    - Defender moves to further exploration, and the README states the
      weaker SOC integration.
  - The decision to keep Defender as the core path was made on 2026-12-07
    without user confirmation, as the pragmatic capability-first choice.
- **Open items to verify at implementation start:**
  - the exact pricing plan name (`AI` is assumed) and whether coverage of
    Foundry Agent Service traffic is GA;
  - whether blocked jailbreaks against a prompt agent's model deployment
    raise `BlockedAttempt` alerts;
  - typical alert latency;
  - whether a resource-group-deployed `Microsoft.Security/automations`
    export can be limited to AI alerts, and how it is removed during
    control cleanup;
  - `SecurityAlert` schema fields for resource filtering;
  - official `raiPolicies` filter names (`Jailbreak`, `Indirect Attack`).
- **Review date:** 2026-12-07
- **Quality bar:** Target `Validated`, as for TOOL-003:
  - a real Azure end-to-end run;
  - screenshots of the Defender alerts and the fired review alert;
  - verified control-owned cleanup, which leaves the subscription Defender
    plan unchanged and documents how to turn it off;
  - an independent code review;
  - a `control-demo-roast` before announcement.
- **Authoritative references:**
  - [Defender for Cloud AI threat protection](https://learn.microsoft.com/en-us/azure/defender-for-cloud/ai-threat-protection)
  - [Defender for Cloud AI alerts reference](https://learn.microsoft.com/en-us/azure/defender-for-cloud/alerts-ai-workloads)
  - [Enable Defender for AI services](https://learn.microsoft.com/en-us/azure/defender-for-cloud/ai-onboarding)
  - [Foundry guardrails overview](https://learn.microsoft.com/en-us/azure/foundry/guardrails/guardrails-overview)
  - [Create guardrails](https://learn.microsoft.com/en-us/azure/foundry/guardrails/how-to-create-guardrails)
  - [`raiPolicies` ARM reference](https://learn.microsoft.com/en-us/azure/templates/microsoft.cognitiveservices/accounts/raipolicies)
  - [Prompt Shields concepts](https://learn.microsoft.com/en-us/azure/ai-services/content-safety/concepts/jailbreak-detection)
  - [FwF governance contract](../../../docs/governance-contract.md)
