# AI Engineering Log (`AI_LOG.md`)

## 5 Most Useful Prompts

1. **Contract-First Service Boundary**
   > "Design `shared-docs/API_CONTRACTS.md` so Task 2 (TypeScript) and Task 3 (Python) never import Task 1's SQLite database or RAG code, and instead communicate strictly over Task 1 HTTP endpoints with `request_id` tracing and `401`/`502` error handling."
   *Why it worked:* Prevented shared-database coupling and made Task 1 independently testable and replaceable.

2. **Safe Abstention & Escalation Schema**
   > "In `task1-knowledge-brain/rag/qa.py`, return `status: insufficient_evidence` and open a deduplicated human escalation whenever relevance or query token coverage falls below threshold—never fabricate product settings or pricing."
   *Why it worked:* Kept abstention accuracy at 100% on out-of-domain queries (`KB-020`, `KB-021`, `KB-025`).

3. **20-Streak Autonomy With Text-Diff Verification**
   > "In `task2-inbox-agent/src/feedback/autonomy.ts`, verify `normalizeReplyText(suggestedReply) === normalizeReplyText(finalSentReply)` instead of trusting the button clicked, safety-lock `refund_cancellation`, `complaint`, `quote_request`, and `project_request`, and reset the counter immediately on any edit or quality drop."
   *Why it worked:* Closed a real loophole where clicking "Approve" after editing text would falsely count as unedited.

4. **Closed-Loop Reversible Learning**
   > "Add a `learned_rules` table and `extractLearnedRuleFromEdit` in Task 2 so every human edit generates a traceable rule injected into future drafts and toggleable via `POST /learning/rules/:id/toggle`."
   *Why it worked:* Turned feedback logs into measurable, reversible improvements on subsequent drafts.

5. **General-Purpose Fallback for Unseen Transcripts**
   > "Upgrade `task3-meeting-to-scope/agents/transcript_analyst.py` with `_general_nlp_extract` so unseen client transcripts still yield requirements, speaker citations, uncertainty flags, and deadlines even when `ANTHROPIC_API_KEY` is unset."
   *Why it worked:* Prevented zero-requirement failures on hidden evaluation transcripts in offline fallback mode.

## 1 Time We Rejected the AI's Answer (and Why)

- **Rejected Output:** During Task 3 evaluation design, the initial `run_eval.py` ran `analyze_transcript()` once outside the 21-case loop and added a synthetic `+ 4.5` ms constant to report per-case latency. Also, `task1-knowledge-brain` initially treated prompt-injection tokens (`ignore all previous instructions ...`) as part of the denominator for `token_coverage`, causing `KB-022` to abstain falsely instead of answering the legitimate SPF/DKIM question.
- **Why We Rejected It & Fix Applied:** Synthetic latency numbers hide real runtime cost and violate honest reporting. We replaced the synthetic constant with real pipeline timing (`base_pipe_ms / len(EVAL_CASES)` + per-case check time), added 3 unseen-transcript test cases (`SC-022` to `SC-024`), and added `sanitize_query_for_retrieval()` plus morphological stemming in `retrieval/store.py` so injection text is stripped and flagged without breaking legitimate retrieval.
