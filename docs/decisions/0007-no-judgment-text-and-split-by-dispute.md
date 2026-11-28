# 0007. No judgment text in the repo; split by dispute

Status: accepted

## Decision
The repo contains code, labels, citations, URLs and statute/rule text only. A test fails if any shipped data file contains a non-statute passage. Judgments are returned by the researcher
only as extracts of at most 1,200 characters with attribution. Judgments are not redacted or altered; the project does not profile or rank judges (the reviewer rejects such statements).
Evaluation cases are split by dispute (first-instance, appeal and follow-up judgments together) and the TEST disputes are removed from the eval index.

## Consequences
Anyone can run the pipeline and the public evals; the full-index numbers need the local corpus (the Courts Service robots.txt disallows bulk crawling, so the corpus is not redistributed).
