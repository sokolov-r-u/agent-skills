---
name: debugging
description: Diagnose a failing test, broken build, or unexpected application behavior when the cause is unclear. Use the evidence to guide a focused fix when implementation is in scope.
---

# Debugging

1. Establish what should happen and capture what actually happens. Reproduce the discrepancy with the narrowest reliable check. For intermittent failures, record the conditions and gather observations from failed and successful runs.
2. Follow the failing case through the relevant boundaries. Find the first place the inputs, output, or state diverge from the expected contract. Use a known-good case as a comparison when it can narrow the cause.
3. State one plausible cause and predict what you would observe if it were true. Check that prediction with a focused experiment. Use the result to narrow the investigation before changing more variables. If the evidence runs out, report the remaining uncertainty and what observation would resolve it.
4. When a fix is in scope, capture the defect in a focused regression check, fix the confirmed cause, and repeat the original reproduction and relevant project checks. Report the evidence that confirms the fix and any conditions still unverified.

Example: A monthly report omits its final day's entries. Compare the request dates, normalized boundaries, and stored timestamps for one missing entry. If the end date is first excluded during normalization, capture that case at the affected boundary, fix the conversion, and rerun the report.
