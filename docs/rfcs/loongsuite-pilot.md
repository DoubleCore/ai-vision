---
rfc: null
title: "Connect existing AI coding agents to AI Vision 0.8 with LoongSuite Pilot"
kind: feature
status: draft
implementation_status: not_started
created: "2026-12-07"
decision_record: null
---

# RFC: Connect existing AI coding agents to AI Vision 0.8 with LoongSuite Pilot

**AI Vision 0.8 will integrate LoongSuite to connect mainstream AI coding agents and frameworks. For new setups, recommend LoongSuite where it has been verified. Keep existing setup options working.** This RFC covers using Pilot to connect existing agent apps.

| What we're connecting | Tracking issue | RFC |
| --- | --- | --- |
| **Existing AI coding agents.** If you already use Claude Code, Codex, WorkBuddy, or a similar app, use **LoongSuite Pilot** to collect traces on the machine where it runs. No changes to your application code are needed. | [#219](https://github.com/antgroup/ai-vision/issues/219) | **This RFC** |
| **Agents you build yourself.** If you build an agent with LangChain, LangGraph, Eino, or another framework, use **LoongSuite's framework instrumentation** to collect traces from the app. | [#228](https://github.com/antgroup/ai-vision/issues/228) | [Custom agent RFC (PR #244)](https://github.com/antgroup/ai-vision/pull/244) |

## 1. Why this is needed

Today, setting up trace collection in AI Vision usually means installing or configuring something different for each agent app. That also means more collection code for AI Vision to maintain. Pilot already collects traces from apps such as WorkBuddy, so we don't need to build those integrations again.

**Pilot collects traces on the machine running the agent. AI Vision receives, stores, displays, and helps diagnose those traces.** Pilot sends traces using the OpenTelemetry Protocol (OTLP). Users don't need to set up Agent Loop, Alibaba Cloud CloudMonitor, or Langfuse to send traces to AI Vision, and AI Vision doesn't need a new ingestion backend.

## 2. How users connect an app

**Keep one card per app in the Agent Market. Don't add a separate Pilot card.** Users can look for the app they already use without knowing what Pilot is.

For example, to connect Claude Code:

1. Go to **Agent Access → Agent Market → Agent App Setup → Claude Code** and open the setup guide.
2. The guide asks **“Where does the agent run?”** Choose macOS, Linux, native Windows (the agent runs as a Windows process), or WSL2 (the agent runs inside a Linux distribution on Windows). Don't infer the answer from the device opening the guide. Recommend **Connect with LoongSuite Pilot** only when the app, version, and runtime environment have been verified together. Keep the existing setup option available.
3. Choose the AI Vision space and project. The guide provides the endpoint, authentication settings, and setup steps. Install or configure Pilot where Claude Code runs, and enable collection only for the selected app. If Pilot is already installed, first check which apps it collects from and where it sends their traces. If it can't be reused safely, don't overwrite the configuration or rerun the installer.
4. Run a task that calls a model and a tool, then find its trace in the selected AI Vision project. The guide explains what to check if no trace shows up and how to stop collection.

**Default means the first option we recommend for a new setup.** It doesn't mean installing a plugin without asking, changing an existing setup, or removing an existing option. Don't recommend Pilot by default where it isn't supported or hasn't been tested. Kimi CLI, for example, keeps its existing setup.

## 3. How Pilot sends traces to AI Vision

**Agent app → Pilot on the same machine → AI Vision's OTLP trace endpoint → the selected space and project**

- **Use the existing endpoint.** Pilot lets users set an OTLP trace endpoint and request headers, and AI Vision already accepts OTLP traces. Start by checking that the two work together with the chosen versions, wire format, authentication, and project routing. Don't build a separate backend interface for each app or copy the setup for another backend as-is.
- **Put traces in the right place.** The existing endpoint uses the `SpaceKey` to authenticate access to the space, then the `Agent UUID` to select an active project in that space. The guide provides the authentication settings that use both values. The app name identifies the source; it doesn't determine the destination project. This RFC doesn't introduce separate write credentials for each project within a space.
- **Show what Pilot actually collected.** Keep the relationships between sessions, turns, model calls, and tool calls, together with the timings, errors, and token usage Pilot reports. If token usage is missing, show it as unknown, not zero. Logs, metrics, and multimodal uploads are outside the first trace rollout.
- **Keep message content out of the first trace.** By default, send model and tool call structure and any timings, status, and token usage Pilot actually collects. Don't send prompts, model replies, or tool inputs and outputs. In Pilot v1.22.0, both the per-app and generic OTLP settings enable content collection by default. The guide must explain how to turn it off for the selected app before collection starts. Verify what the first trace actually sends; hiding content in AI Vision is not enough. Don't recommend a setup by default if it can't do this without changing other apps' settings.

| Proposal | Tradeoff |
| --- | --- |
| **Add Pilot as an option on each applicable app card.** | Users still start with their app. AI Vision can reuse Pilot while keeping the existing options. The guide needs to explain which operating systems, versions, and setup options apply. |

## 4. What happens to existing users

- **Existing setups keep working.** Nothing in this change removes existing plugins or other app-specific setup options. It doesn't move or rewrite existing credentials, projects, or traces. Users who keep their current setup don't need to do anything. The Langfuse SDK and NeMo Relay paths for custom agents also stay in place.
- **Reuse Pilot only when it's safe.** If Cursor already sends traces to project A and a user wants to connect Claude Code to project B, don't just add B: Pilot v1.22.0 sends the same batch to all configured backends. Rerunning the Windows installer with only Claude Code selected can also turn off Cursor collection. Start with one app and one export destination. Reuse an instance that already collects other apps or sends to other destinations only if routing has been verified. Otherwise, leave its settings alone and offer the existing app-specific setup, if available. Before expanding shared use, test that each of two projects receives traces only from its intended app and that turning off collection for one app doesn't affect the other.
- **Avoid collecting the same run twice.** Use one collection method per app and runtime when sending to the same project. Otherwise, users may see duplicate traces or double-counted tokens. When switching, follow the guide to stop the old collector for that app before enabling Pilot. Don't uninstall it automatically or change settings for other apps on the same machine.
- **Give users a way back.** Users can stop Pilot collection for an app and return to its existing setup, if one is available. If a version or platform has a problem, AI Vision can stop recommending Pilot for that combination without disconnecting existing users or other apps.

## 5. Rollout in three phases

| Order | What to deliver |
| --- | --- |
| **1. On macOS and Linux, start with apps both projects already support.** | Claude Code, Codex, OpenCode, OpenClaw, Pi, Hermes Agent, and DeepSeek Harness. Get the shared guide and trace export working first, then test each app and platform combination. Leave Kimi CLI on its existing setup. |
| **2. On macOS and Linux, add the other apps Pilot supports.** | Start with apps such as Antigravity, WorkBuddy, and Cursor. Use [Pilot's macOS and Linux support list](https://help.aliyun.com/zh/cms/cloudmonitor-2-0/ai-application-access-ai-coding-agent/#h3-macos-li-01) to add app cards and record what was tested. Reuse the same guide and endpoint. |
| **3. Ship native Windows and WSL2 support.** | Document and test the two environments separately. Start with WorkBuddy Desktop on native Windows. Test WSL2 by distribution and app. Windows doesn't block the first two phases, and initial coverage doesn't have to match macOS and Linux. |

**Shipping Windows last doesn't mean testing it last.** Some Windows users have already reported setup problems. We can test native Windows with the Pilot team while macOS and Linux work moves ahead. A passing WSL2 test doesn't count as native Windows support, and WSL2 isn't a requirement for users who run their agents directly on Windows.

### Native Windows: start with WorkBuddy Desktop

The first proposed test is **Windows 11 x64 + WorkBuddy Desktop 5.3.5.0 + Pilot v1.22.0**. The [Pilot v1.22.0 Windows support list](https://github.com/alibaba/loongsuite-pilot/blob/v1.22.0/README.zh-CN.md#L89-L103) records a test of the installed WorkBuddy app. It doesn't establish that the setup works with AI Vision. Codex appears in the [Alibaba Cloud Windows support list](https://help.aliyun.com/zh/cms/cloudmonitor-2-0/ai-application-access-ai-coding-agent/#h3-windows-01), but Pilot v1.22.0 doesn't explicitly list it for Windows. Leave native Windows Codex marked as not yet verified and don't recommend it by default.

1. Use the same Windows account that runs WorkBuddy and follow the [released PowerShell installation guide](https://github.com/alibaba/loongsuite-pilot/blob/v1.22.0/docs/zh-CN/installation.md#L25-L37). Enable WorkBuddy and configure generic OTLP/HTTP in the user's Pilot configuration under `%USERPROFILE%\.loongsuite-pilot`. Save the full AI Vision endpoint ending in `/api/public/otel/v1/traces` and the authorization header from the guide in that configuration, not just in the current PowerShell session. This lets the current user's logon task read them after PowerShell closes.
2. Sign out of Windows and sign back in with the same account. From WorkBuddy Desktop, run an identifiable task that calls a model and a tool. Open its trace in the selected AI Vision space and project, and check the call hierarchy and reported usage. Run a failure case and check its status. Record the Windows version and architecture, WorkBuddy version, Pilot version, and AI Vision version.
3. Disable Pilot collection for WorkBuddy only and run another task. Check that it sends no new WorkBuddy trace through Pilot and that any other apps already connected safely keep working.

### WSL2: set up Pilot in the Linux distribution running the agent

If the agent runs in WSL2, install the Linux build of Pilot in the **same distribution, under the same Linux user**. Don't use the Windows instance of Pilot to collect for it. Restart the distribution, run a fresh task inside it, and verify that the trace reaches the selected project. Record the distribution and app version separately. If both native Windows and WSL2 collection are active on one machine, run a task in each and check that each trace appears only once, in its intended project.

## 6. How to verify a setup

**A successful install or export response isn't enough. Users need to find the trace from the task they just ran.** For each combination we plan to recommend by default, record the tested app version, runtime environment, Pilot version, and AI Vision version. Then check:

1. **It reaches the right project.** Follow the guide and find the trace in the right space, project, and app. A disabled `SpaceKey` must be rejected, and a `SpaceKey` from another space must not be able to write to this project using its `Agent UUID`.
2. **The calls make sense.** Run a task with model and tool calls, then run a failure case. Check the order and hierarchy of the calls, the reported status, and token usage. Show missing data as unknown, not as a successful call or zero usage.
3. **The first trace has no message content.** Use identifiable test prompts, replies, and tool inputs and outputs, then inspect the first trace Pilot actually sends. The model and tool calls should still be present, without the test content. If reusing an existing Pilot instance, check that the other apps' content settings haven't changed.
4. **Users can stop or switch back.** After disabling collection for the selected app, new runs from that app no longer send traces through Pilot. Other apps are unaffected. The old setup still works, and switching as documented doesn't duplicate traces from the same task.

Split the implementation into focused pull requests: **first the shared trace path and a test example, then the market guide and first apps, then more apps and platforms in batches.** Both teams can test export and native Windows before the RFC is finalized, then adjust the details together. Link each implementation PR to [#219](https://github.com/antgroup/ai-vision/issues/219) and say what it delivers, what was tested, and what's still missing. Framework PRs go under [#228](https://github.com/antgroup/ai-vision/issues/228).

References: [AI Vision app setup](https://aivision.mintlify.site/zh-CN/integrations/agents) · [Pilot's OTLP trace output and multi-backend behavior](https://github.com/alibaba/loongsuite-pilot/blob/v1.22.0/docs/zh-CN/trace-output.md) · [Pilot app settings](https://github.com/alibaba/loongsuite-pilot/blob/v1.22.0/docs/zh-CN/agents.md)
