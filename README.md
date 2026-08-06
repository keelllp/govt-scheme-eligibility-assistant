# Government Scheme Eligibility Assistant

A conversational assistant that helps people find Indian government schemes they are
eligible for. The user describes their situation in Hindi or English; the assistant asks
a small number of targeted follow-up questions, then returns the schemes they qualify
for — with the reason for each, the documents required, and a link to the official
application portal.

> **Informational only.** This is an educational project. It does not make official
> eligibility determinations. Always verify on the relevant government portal.

## Status

Design phase. See [`docs/superpowers/specs/`](docs/superpowers/specs/) for the design
document.

## Approach

Retrieval alone cannot decide eligibility — criteria like *"cultivable land up to 2
hectares"* are numeric thresholds that language models routinely get wrong. Instead,
scheme criteria are extracted offline into a typed rule schema and evaluated by a
deterministic Python engine. Language models handle what they are good at:
understanding the user's description, reasoning over clauses that do not fit a schema,
and phrasing the answer.

This keeps eligibility decisions explainable and testable, and keeps runtime token usage
low enough to run on a free API tier.
