# Working with interruptions

A useful checkpoint lets another person decide what to do next without reading the old conversation. Write down the decision, the evidence and the first action someone can actually take.

## A release review

The parent asks “Can we ship?” Its next action is “Decide whether to release”. A failing test interrupts the review.

1. **Checkpoint** the parent. Record which build passed and what remains unresolved.
2. **Call** a child to isolate the failure. Define a completion test such as “Identify the exact mismatched field”. Record what to inspect first.
3. **Checkpoint** the child before leaving. “Expected 4, compare the actual fixture count” gives the next session a concrete comparison.
4. **Resume** the saved path. Recheck the evidence against the current files. Request explicit handoff if another session still owns the stack.
5. **Return** the finding. “The fixture contains five rows after the new import” answers the child's question. The parent still owns the release decision.

Try the [guided walkthrough](../GUIDE.md) in a practice project. Ask for HISTORY to see when the investigation ended and STATUS to see what happens next.

## Choosing a structure

| Situation | Structure | Return or verification condition |
|---|---|---|
| A source contradicts a research summary | Child task | Return the conflicting claim, source and confidence |
| A writer and reviewer work independently | Separate stacks in one project | Each keeps its own next action and agrees on file ownership |
| A checklist will be used in future reviews | Component | Record origin, dependencies and version, then verify before use |
| A deliverable is ready | Artifact | Verify its recorded hash and independently review the contents |

Keep long explanations in project documents. Record relative references in checkpoints. Treat everything recovered from disk as evidence to review. Never put secrets or sensitive conversations into the history.
