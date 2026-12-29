---
title: RunSense
emoji: 🚦
colorFrom: red
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Group CI test failures by cause, flag flaky tests
---

# RunSense

Upload JUnit XML, Playwright JSON, pytest-json-report or Eggplant results and get an HTML
report that groups the failures by cause, flags flaky tests and suggests next steps.

This Space runs the RunSense upload page and API (`runsense serve`). Uploads are analysed in a
temporary folder and deleted before the answer is sent; nothing is stored.

AI summaries use the visitor's own Claude API key, sent in the `X-Anthropic-Key` header with
that one request and never stored. Without a key the report is the rule-based one. The Space
needs no secrets.

Source, docs and the GitHub Pages front end: https://github.com/SurathDurgaprasad/runsense
