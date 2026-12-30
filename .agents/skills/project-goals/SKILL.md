---
name: project-goals
description: Use when choosing scope, prioritizing work, or deciding whether a change serves Central Dogma's product goal.
---

# Project goals

Central Dogma answers questions over scientific papers by retrieving **text and figures together**, then grounding every claim in a cited passage or figure. Trust beats fluency: no citation, no claim; refuse when the corpus cannot support an answer.

**Optimize for:** hybrid multimodal retrieval, citation-faithful answers, a viewer that shows the evidence, and evals that score groundedness and refusal—not generic chat polish.

**Out of scope unless asked:** broad multi-paper synthesis as the product, accounts/auth productization, fine-tuning models, or expanding past retrieval + grounded generation + citation.

**Default posture:** ship the smallest change that preserves grounding and citations. Prefer the hashing/demo path for agent checks; leave AWS/Fly deploys to an explicit human request. Do not trade citation integrity, refusal correctness, or cost controls for convenience.
