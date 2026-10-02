Implement Stage-2 Phase 2.7 — Intelligence Integration.

Connect the agent to Stage-1 intelligence capabilities:
- demand forecasting
- stockout prediction
- reorder recommendations
- safety stock
- slow/dead stock
- anomaly detection
- audit intelligence

The agent should be able to answer:
- "What should I reorder?"
- "Why is this item high risk?"
- "Which stock should be transferred between warehouses?"
- "What unusual activity should I review?"

Rules:
- factual/deterministic outputs must come from the backend intelligence engine;
- label forecast, recommendation and anomaly outputs clearly;
- do not state that an anomaly proves wrongdoing;
- do not fabricate confidence or explanations;
- preserve access control.

Do not start Phase 2.8.
