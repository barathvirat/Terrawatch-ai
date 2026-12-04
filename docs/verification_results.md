# Verification results (Villianur, Google Earth check)

**Date:** 4 December 2026
**Checked by:** Barath
**Method:** Candidates flagged by TerraWatch AI were opened in the app and checked by hand in Google Earth Pro / web using the historical imagery slider (before period vs latest imagery). Each candidate was marked **Accept** (real change: vegetation or open land turned into cleared, plotted or built land), **Reject** (no real change, for example crop cycle, harvest, shadow) or **Unsure**. The highest-priority candidates were checked first, so the sample is not random.

## Result (taken from `/api/verify/summary` before the server reset)

```json
{
  "high":   {"accept": 5,  "reject": 4, "unsure": 1},
  "medium": {"accept": 11, "reject": 2, "unsure": 1}
}
```

| Confidence | Checked | Real | Not real | Unsure | Precision (real / decided) |
|---|---|---|---|---|---|
| High (both methods agree) | 10 | 5 | 4 | 1 | 5 / 9 = 56% |
| To verify (one method) | 14 | 11 | 2 | 1 | 11 / 13 = 85% |
| **All** | **24** | **16** | **6** | **2** | **16 / 22 = 73%** |

## Reading the result

- About 73% of the candidates with a clear decision were real land change.
- "To verify" candidates were real more often than "high confidence" ones in this sample. The tiers show how a candidate was found (one method or both), not a proven ranking of accuracy.
- This measures precision only. It does not measure how many real changes the tool missed.
- Sample size is small (24) and not random, so these numbers are a first estimate, not a final accuracy figure.

## Note on the records

The per-candidate records were saved on the free Render server, whose disk resets on every redeploy. The server records were lost after the deployment on 4 December 2026; the counts above were saved before that. Future checks should be exported from `/api/verify/export` straight after finishing.