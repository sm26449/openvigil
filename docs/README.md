# OpenVigil documentation

New here? Start with [Getting started](getting-started.md).

## Use it

| Document | What is in it |
|---|---|
| [Getting started](getting-started.md) | from an empty machine to the first camera, first detection, first message |
| [Manual](en/manual.md) · [în română](ro/manual.md) | how to use everything, screen by screen |
| [Cameras](cameras.md) | models in daily use, what works on each, what to look for |
| [What's new in 2.2.0](en/whats-new-2.2.0.md) · [în română](ro/noutati-2.2.0.md) | the map, triage and Telegram setup, with screenshots |
| [Changelog](../CHANGELOG.md) | every version |

## Run it

| Document | What is in it |
|---|---|
| [Operations](operations.md) | logs, updates, disks, backups and restore, moving to another machine, ports, uninstall |
| [Known issues](known-issues.md) | false alarms, misses and failures: how to recognise each and what to do |
| [Alerts](alerts.md) | routing system alerts through an external service |
| [Migrating to PostgreSQL](postgres-migration.md) | the plan behind the move from 1.x to 2.0.0 |
| [Security](../SECURITY.md) | reporting a vulnerability, what is protected and what is up to you |

## Connect it

| Document | What is in it |
|---|---|
| [Node-RED](node-red.md) | webhooks and MQTT, with an [example flow](node-red-example.json) |
| [Assistants (MCP)](mcp.md) | the MCP server and the language model settings |
| [Grafana dashboard](grafana/openvigil.json) | ready-made, for the Prometheus metrics described in [Operations](operations.md) |

## Understand the AI

| Document | What is in it |
|---|---|
| [The AI service](nvr-ai.md) | models, video memory, how the service runs |
| [Semantic search](semantic-search.md) | searching by description |
| [Teaching the search](semantic-feedback.md) | marking results right or wrong |
| [Analysis rules](analysis-rules.md) | from what the camera sees to who gets told; the first rule is a person falling |
| [Tracking benchmark](tracking-benchmark.md) | measuring tracking on your own clips |

## Work on the code

| Document | What is in it |
|---|---|
| [Contributing](../CONTRIBUTING.md) | how to run it locally, code rules, pull requests |
| [AGENTS.md](../AGENTS.md) | the short map for coding agents, with a Romanian–English glossary |
| [Design notes](en/design-notes.md) · [în română](ro/jurnal-decizii.md) | how each part works inside and why; written while it was built |
| [Module map](module.md) | every module and its role; generated from the code, so the descriptions are in Romanian |
| [web ↔ ai contract](ai-contract.md) | the internal API of the AI service |
| [Translations](i18n.md) | how the interface is translated, how to add a language |
| [Tests](../tests/README.md) | the interface test suites |
