---
name: design-principles
description: Use when shaping architecture, APIs, storage, generators, or frontend evidence UX so changes stay coherent with Central Dogma.
---

# Design principles

**Grounding is the contract.** Answers cite real sources; the viewer must be able to open them. Do not invent supporting text, weaken citation linkage, or hide empty-citation failures.

**Two modalities, one question.** Text and figures are first-class. Context assembly may span sections and papers, but never pretend papers are comparable when they are not.

**Swappable guts, stable edges.** Stores, embedders, and generators stay behind clear interfaces. Demo/hashing backends exist so agents can verify without ML or cloud.

**Fail closed on trust and cost.** Caps, refusals, and missing-evidence paths are features. Prefer explicit errors over silent degradation when search, citations, or backends fail.

**Three deploy stories stay distinct.** Local/demo, Fly demo-store, AWS Bedrock/Lambda, and the free Vercel site are not interchangeable; do not conflate their configs or assume credentials exist.
