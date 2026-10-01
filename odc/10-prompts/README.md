# Prompt Execution Order

Run prompts sequentially:

`phase-00` -> `phase-01a` -> `phase-01b` -> `phase-01c` -> `phase-01d` -> `phase-01e` -> `phase-02` -> `phase-03` -> `phase-04` -> `phase-05` -> `phase-06` -> `phase-07` -> `phase-08` -> `phase-09` -> `phase-10` -> `phase-11` -> `phase-12`.

Do not start the next prompt until the current phase meets its acceptance criteria.
