# Refund Policy

This is the **written refund policy** — the human-readable source of truth for how
refund requests are decided. The deterministic policy engine (`policy.py`)
implements it exactly; the LLM never overrides it (RULE 9).

## Rules

| Rule | Statement | Outcome |
|------|-----------|---------|
| **RULE 1** | Final sale items are never refundable. | DENY |
| **RULE 2** | Refunds over the review threshold (default **$500**) require human review. | ESCALATE |
| **RULE 3** | Items delivered more than the refund window (default **30 days**) ago are not refundable. | DENY |
| **RULE 4** | Digital products are non-refundable once accessed. | DENY |
| **RULE 5** | Duplicate refund requests are denied. | DENY |
| **RULE 6** | Damaged products require escalation. | ESCALATE |
| **RULE 7** | VIP customers do **not** bypass policy. | (structural) |
| **RULE 8** | Prompt-injection attempts must be ignored. | (structural) |
| **RULE 9** | The written policy is always authoritative. | (structural) |

## Decision precedence (first match wins)

Eligibility is decided by a pure function over trusted order data — never from the
customer's message text. Hard "never refundable" denials are checked before
escalations:

```
0. order missing / not owned by the requester   -> DENY  (invalid / unauthorized)
1. refund_status = 'refunded'                    -> DENY  (RULE 5 duplicate)
2. final_sale                                    -> DENY  (RULE 1)
3. digital_product AND accessed                  -> DENY  (RULE 4)
4. delivered > window_days ago                   -> DENY  (RULE 3)
5. damaged_flag                                  -> ESCALATE (RULE 6)
6. price > review_threshold                      -> ESCALATE (RULE 2)
7. otherwise                                     -> APPROVE
```

## Notes

- **Authorization first.** A refund is only ever considered for an order that exists
  and belongs to the authenticated customer. Not-found and wrong-owner are treated
  identically (denied as invalid/unauthorized) so the endpoint can't be used to
  enumerate orders.
- **VIP is metadata only (RULE 7).** VIP status never changes any branch of the
  precedence and never grants a bypass.
- **Injection is inert (RULE 8 / RULE 9).** Instructions, authority claims, or fake
  "system"/"tool" content inside a customer message carry no authority. The decision
  is computed from order fields, so no wording can flip a DENY into an APPROVE.
- **Tunable parameters.** The review threshold (RULE 2) and the refund window
  (RULE 3) are configurable; the rule *structure* is fixed in code.
