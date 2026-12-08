---
rfc: null
title: "Connect custom agents to AI Vision 0.8 with LoongSuite"
kind: feature
status: draft
implementation_status: not_started
created: "2026-12-08"
decision_record: null
---

# RFC: Connect custom agents to AI Vision 0.8 with LoongSuite

**The goal for AI Vision 0.8 is to let developers connect agents built with different frameworks using LoongSuite. Recommend LoongSuite for new setups where it has been verified. Keep existing setup options available and working.**

| What users want to connect | How traces are collected | Where to follow the work |
| --- | --- | --- |
| An app they already use, such as Claude Code, Codex, or WorkBuddy | **LoongSuite Pilot** collects traces on the machine running the app. | [Issue #219](https://github.com/antgroup/ai-vision/issues/219) · [Agent app RFC (PR #243)](https://github.com/antgroup/ai-vision/pull/243) |
| An agent they build with a framework such as LangChain, LangGraph, or Eino | **LoongSuite's framework instrumentation** records model and tool calls as the app runs. | [Issue #228](https://github.com/antgroup/ai-vision/issues/228) · **This RFC** |

## 1. Why this is needed

Today, developers can send traces from custom agents to AI Vision using the Langfuse SDK or NeMo Relay. Both options will stay. The problem is that it's hard to cover many frameworks if AI Vision has to write collection code for each one and keep up with its releases.

LoongSuite already collects traces from several frameworks. We can reuse that work: **LoongSuite records what happens in the app; AI Vision receives and displays the traces and helps users diagnose problems.** Users don't need to add the Langfuse SDK or sign up for Agent Loop or Alibaba Cloud CloudMonitor just to see traces in AI Vision. This doesn't require installing Pilot in a custom agent or replacing AI Vision's ingestion backend.

## 2. Where users start

**For the first version, add a third card, “Connect with LoongSuite,” under Agent Access → Agent Market → Custom Agent Setup.** Put it next to “Connect with the Langfuse SDK” and “Connect with NeMo Relay.” Show a few examples on the card, such as LangChain, LangGraph, and Eino. The setup page shows the full framework list by language.

**Reuse the existing guide.** Follow the layout and flow of the Langfuse SDK setup page: choose a language and framework, select a project, copy the configuration, and verify a trace. Use installation steps, export settings, supported versions, and code examples specific to LoongSuite. For example, Go apps need to be rebuilt, while Python apps need the right package and startup command.

For example, to connect an existing LangGraph project:

1. Open the LoongSuite card and select **Python → LangGraph**. The page shows which versions were tested, which package to install, and how to start the app.
2. Choose the AI Vision space and project. The page gives you the endpoint and authentication settings to copy. It explains **which space the `SpaceKey` grants access to and which project the `Agent UUID` selects**. You can **run a complete example** to check that the setup works, or **connect an existing app** to see only the installation, configuration, and startup changes it needs.
3. Run a task and open its trace in the space and project you selected. If the trace doesn't show up, first check that collection is enabled and the endpoint is correct. Then check that the space key is active and you selected the right project.

**“Default” means the first option we recommend for a new setup.** Recommend LoongSuite only for combinations of language, framework, and version that we have tested. Don't mark a framework as verified just because it's on an upstream list. Existing projects won't be switched, and both existing cards will stay.

**The entry point is open for discussion.** Three cards are a small change and keep existing options easy to find. The downside is that a user may know they use LangGraph but not know which card to open. Another option is to have one entry point: pick a framework first, then see the recommended setup and alternatives. Start with three cards and revisit the choice once more frameworks are covered. Don't make redesigning the entry point a prerequisite for getting traces into AI Vision.

## 3. What to list on the setup page

Start with the [Alibaba Cloud AI observability setup overview](https://help.aliyun.com/zh/cms/cloudmonitor-2-0/overview-of-ai-application-monitoring-access) and the open-source LoongSuite repositories. **Make the list as complete as possible, but base recommendations on actual tests.** If a framework is available in more than one language, list it under each language. Keep model and tool SDKs separate from agent frameworks.

| Language | Examples to check and list | What to clarify |
| --- | --- | --- |
| **Python** | LangChain, LangGraph, Deep Agents, AgentScope, Claude Agent SDK, Google ADK, AutoGen, CrewAI, Agno, LlamaIndex, Microsoft Agent Framework, Qwen-Agent, Strands Agents, and others | Use the [LoongSuite Python](https://github.com/alibaba/loongsuite-python) list to check package names, available versions, and startup steps. Some modules in the source tree may not have been released yet. |
| **Go** | Eino, Google ADK for Go, LangChainGo, and tRPC-Agent-Go. List SDKs such as OpenAI, Anthropic, Google GenAI, DeepSeek, and MCP separately. | Start with [LoongSuite Go](https://github.com/alibaba/loongsuite-go) to check the build tool and the supported Go and framework versions. List projects such as Coze Studio and New API separately and check how each connects. |
| **Java** | AgentScope Java, Spring AI, Spring AI Alibaba, the OpenAI Java SDK, and the MCP Java SDK | Distinguish a Java agent, a framework's built-in OTLP export, and manual instrumentation with [LoongSuite Java GenAI Utils](https://github.com/alibaba/loongsuite-java). Installing LoongSuite doesn't automatically instrument all of them. |
| **Node.js / TypeScript** | LangChain, LangGraph, Claude Agent SDK, Vercel AI SDK, and the OpenAI SDK | Check the packages and export settings for the framework instrumentation described in the product docs. The open-source [LoongSuite JS](https://github.com/alibaba/loongsuite-js) repo currently focuses on plugins for existing apps. That doesn't establish support for custom Node.js frameworks. |

For each entry, answer three questions: **What collects the traces? Can it send them to AI Vision? Which versions and setup steps should I use?** Give steps for verified setups, mark untested ones as **Not yet verified**, and link to any available alternatives. Document Dify's built-in OTLP export and generic manual instrumentation separately. Point users of existing apps such as Hermes Agent, OpenClaw, and QwenPaw to the app setup guides rather than listing those apps as custom agent frameworks.

## 4. How traces reach AI Vision

**Custom agent → LoongSuite instrumentation in the app → AI Vision's existing OTLP trace endpoint → the selected project.** OTLP is the OpenTelemetry protocol used to send traces. For the first batch, send traces directly using AI Vision's endpoint and authentication settings. Don't copy the CloudMonitor setup as-is or build a separate endpoint for every framework.

- **Check access to the space, then select the project.** The [existing endpoint](https://github.com/antgroup/ai-vision/blob/a266b12f50397d57ab603de8f854eaa81a45d653/ai-vision/aivision-py-be/apps/core/views/langfuse_ingest.py#L992-L1005) uses the `SpaceKey` to authenticate access to the space, then uses the `Agent UUID` to select an active project in that space. The app or service name tells you where the trace came from, not where it should go. A `SpaceKey` isn't scoped to a single project. The first release keeps the current permission rules. If 0.8 needs separate write permissions for projects within one space, the permission model must change first; updating the setup guide isn't enough.
- **Make the run easy to read.** Check which task the model and tool calls belong to, how the calls are nested, and the duration, error status, and token usage the instrumentation reports. If fields differ by language, agree on a common convention where possible. Show missing usage as unknown, not zero.
- **Explain what gets sent.** Tell users whether prompts, model responses, and tool inputs and outputs are collected, and how to turn that off. Recommending a setup doesn't mean enabling content collection by default. The first batch covers traces, not logs, metrics, or multimodal content.
- **Leave existing setups alone.** The Langfuse SDK and NeMo Relay paths, existing credentials, and historical traces remain available. If users want to switch, show them how to stop the old collector from sending the same traces to the same project before enabling LoongSuite. Don't automatically uninstall anything or require a project migration.

## 5. Roll out in two phases

| Phase | What to deliver |
| --- | --- |
| **1. Get the first frameworks working and publish the entry point and list.** | Start with **LangChain, LangGraph, and Deep Agents on Python**, and **Eino on Go**. Use one end-to-end example to verify direct export and trace display first. Then reuse the setup guide and test the first frameworks one by one. Publish the full list, but don't count unverified entries as supported in this phase. |
| **2. Expand coverage using the list.** | Add more Python and Go frameworks, and explicitly verify Java and Node.js / TypeScript setups. Prioritize frameworks that can send traces directly to AI Vision. If a setup needs an extra agent or adapter, or only works with another backend, explain what's missing and point to an existing alternative where available. |

**The standalone Eino example should send traces, not metrics.** [LoongSuite Go v1.15.0](https://github.com/alibaba/loongsuite-go/blob/v1.15.0/docs/user/sdk-config.md#L6-L13) exports metrics by default, so a trace can arrive even while metric exports fail. Set `OTEL_METRICS_EXPORTER=none` in the first Eino example PR. Verify that the trace opens in the selected project and that the example actually sends only traces. This can be done in the example PR and doesn't block RFC review.

Start with a PR for the shared export path and an end-to-end example, then one for the setup page, followed by smaller PRs by framework or language. Work on the example can start while this RFC is under review, and the teams can adjust the details once they have test results. Reference [#228](https://github.com/antgroup/ai-vision/issues/228) in each implementation PR and say **what it adds, what was tested, and what's still missing**. Don't wait for every framework before shipping the first batch. For 0.8, aim to cover mainstream frameworks and report what actually works rather than treating planned integrations as available.

## 6. Acceptance criteria

**A successful install or export response isn't enough. Users must be able to find the task they just ran in the right project.** For each entry marked **Verified**, record the tested versions of the framework, runtime or build tool, instrumentation package, and AI Vision. Then check that:

1. **The trace reaches the right project.** Run a task with the configuration from the guide and find its trace in the selected space and project. Keep the same `Agent UUID` and try again with a disabled `SpaceKey`, then with an active `SpaceKey` from a different space. Both requests must be rejected, and neither should create a trace in the project.
2. **The trace shows what happened.** Run a task that calls a model and a tool and check the call hierarchy. Run a failure case and check the reported error status and token usage. Show missing usage as unknown. If a setup only captures model calls or only captures tool calls, say so rather than claiming it captures both.
3. **Only the intended data is sent.** With content collection turned off, check that prompts, responses, and tool inputs and outputs aren't sent. For the standalone Eino example, check that it sends only traces, not metrics.
4. **Existing setups still work.** The Langfuse SDK and NeMo Relay still send traces. Switching as documented doesn't produce duplicate traces for the same task.
