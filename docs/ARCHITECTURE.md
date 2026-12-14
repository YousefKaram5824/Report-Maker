# HMIS JRXML Studio architecture

**Status:** architecture baseline and staged design proposal  
**Applies to:** the restored `hmis_jrxml_studio_5.py` tree in this workspace  
**Runtime:** Python standard library by default; Java/Jasper, JDBC, and model services are optional integrations

This document maps the system that exists today and defines a low-risk direction for future changes. It does not claim that the proposed package structure has been implemented. This workspace is the restored Version 5 tree; it is not the unavailable `hmis_jrxml_studio_5_1.py` source.

## System boundary and components

The architecture is local-first. Users work through the browser editor or command line. Both use report-building and transformation capabilities; the browser adapter adds HTTP policy checks and per-instance application services. Persistent project information and RAG memory live under the configured local work directory. Java/Jasper and model endpoints are optional boundaries, not runtime requirements for offline report authoring.

![Current component architecture](architecture.png)

The diagram is generated from [the Mermaid source](architecture.mmd). It represents logical responsibilities, not a claim that every box is already an independent Python package.

| Area | Current implementation | Responsibility |
|---|---|---|
| Entry point and compatibility surface | `hmis_jrxml_studio_5.py` | CLI, public/import façade, report generation and parsing functions, HTTP server and endpoint dispatch. Some application and domain logic still resides here. |
| Browser adapter | `hmis_jrxml_studio/web_ui.py` | Inline HTML, CSS, and JavaScript for the local report editor and its API calls. |
| Shared report modules | `authoring.py`, `config_defaults.py`, `fragments.py`, `archetypes.py`, `jasper_compat.py`, `spec_rules.py`, `params_dict.py` | Defaults and reusable report-authoring, JRXML compatibility, rule, and parameter-dictionary logic. |
| Natural-language planning | `rag/` | Catalog indexing, term normalization, retrieval, plan generation, editing, orchestration, optional model/embedding client, and user-confirmed mapping memory. |
| Local application services | `projects.py`, `queue.py`, `glossary.py` | Project state and version persistence, serialized report work, and glossary operations. |
| Security and runtime adapters | `security.py`, `runtime_detection.py`, `java_helpers.py` | Request policy primitives, Java/Jasper discovery, and controlled helper-process integration. |
| Local data | `studio_data/` and configured work directory | Project records, mapping memory, optional embedding cache, generated samples, audit log, and other configured outputs. |
| Optional external runtimes | Java/JasperReports, allowlisted JDBC driver, OpenAI-compatible endpoint | Compilation/preview, explicitly requested database operations, and opt-in model-assisted planning or embeddings. |

The current implementation uses Python's standard library for its web server, JSON handling, filesystem access, and core offline processing. The application is not a multi-user hosted service or a distributed system.

## Main request flows

### Browser report generation

1. The browser sends a JSON request to the local HTTP server.
2. The handler applies request-origin/host checks, token authentication when configured, read-only policy, heavy-route throttling, JSON content-type validation, and the body-size limit before dispatch.
3. The route dispatcher selects the report, RAG, audit/repair, SQL, runtime, project, or preview operation.
4. The selected workflow calls report and RAG modules. The handler returns a JSON response to the browser.
5. Project state, user-edited plans, or other supported artifacts are written to the configured local data directory only when the workflow requires persistence and read-only mode allows it.

The exact route and response contracts remain defined by the current entry point. This architecture proposal does not change endpoints, response keys, CLI flags, or the `build_jrxml` output contract.

### Natural-language request to JRXML

```mermaid
sequenceDiagram
  actor User
  participant UI as Browser UI or CLI
  participant Adapter as HTTP/CLI adapter
  participant RAG as Offline RAG workflow
  participant Catalog as Catalog and schema metadata
  participant Plan as Plan and validation
  participant Review as User review/edit
  participant Builder as JRXML builder
  participant Memory as Local mapping memory

  User->>UI: Describe requested report
  UI->>Adapter: Request + optional configuration/schema
  Adapter->>RAG: Validate and dispatch
  RAG->>Catalog: Normalize terms and retrieve candidate fields
  Catalog-->>RAG: Ranked metadata only
  RAG->>Plan: Build and validate report plan
  opt Model assistance explicitly enabled
    RAG->>RAG: Send permitted request/schema metadata to configured endpoint
  end
  Plan-->>UI: Proposed plan / configuration
  UI-->>User: Show fields, grouping, filters, and choices
  User->>UI: Accept or edit plan
  UI->>Adapter: Generate using reviewed plan
  Adapter->>Builder: Build JRXML from configuration
  Builder-->>UI: JRXML and audit result
  opt User edited mapping and generation succeeded
    Adapter->>Memory: Store normalized terms and catalog identifiers
  end
```

The flow is advisory: SQL drafting produces text for review. The application must not execute generated SQL automatically. Database operations are separate, explicit workflows and remain behind the configured runtime, driver, and network eligibility gates.

## Security and privacy boundaries

The HTTP handler is the web trust boundary. For write requests, the current path checks origin/host policy, authentication, read-only mode, rate limits, JSON content type, body size, UTF-8 decoding, and JSON structure before route dispatch. Database routes have additional bind-address and HTTPS/explicit-LAN constraints. Keep the same protections on any added endpoint and preserve the generic client-error behavior.

The process boundary is separate from the HTTP boundary. Java helper invocation uses the configured local runtime and controlled input channels. Database access requires an allowlisted driver and an explicitly requested endpoint operation. The application must not turn planning output into an automatic database command.

The model boundary is opt-in. Offline retrieval and deterministic planning are the default. If enabled, the LLM client may send the report request and retrieved schema metadata only under the configured endpoint/remote-allowance rules. Query result rows, sample rows, credentials, and JDBC URLs must never be sent to a model. The mapping memory stores normalized request terms and catalog identifiers rather than complete prompts or report data values.

Read-only mode is an application-wide operational policy: it blocks disk writes, Java execution, and database connections. Any new side effect should use the same policy rather than relying on a UI control.

## Data ownership and persistence

| Data | Owner | Persistence and handling |
|---|---|---|
| Report configuration and generated JRXML | Authoring workflow | Held in request/configuration state; persisted only through project or export features. |
| Project snapshots and versions | `ProjectStore` | Local files under the configured work directory. |
| Mapping memory | `rag/memory.py` | Versioned JSON at `studio_data/rag_memory.json` by default. Contains normalized terms and identifiers; ranking boosts are capped. |
| Embedding cache | Optional RAG embedding path | Local cache under the configured work directory; used only when an embedding model is configured. |
| Catalog and schema metadata | Retrieval/indexing workflow | Supplied from local catalog or schema inputs. Treat metadata as potentially sensitive and include only what the user permits when remote model assistance is enabled. |
| Query results and sample rows | Database/sample-data workflows | Remain within the relevant local operation and response path. Never include them in model calls. |
| Credentials and JDBC URLs | Database adapter | Used only for the database operation. Do not persist in project memory, logs, or model payloads. |
| Audit log | Security/audit subsystem | Local rotating log when enabled; avoid logging secrets, full query results, or request bodies. |

The exact work-directory setting can change the physical location of these artifacts. Treat local files as user data: validate paths, restrict writes to their designated directories, and preserve compatibility for existing persisted formats.

## Runtime and deployment model

The normal deployment is a single local Python process bound to loopback. The browser UI is served by that process. Offline report parsing, retrieval, planning, and JRXML generation do not require an external service. Java/Jasper is needed only for related compilation or rendering operations. JDBC operations are optional and require a supported runtime and configured driver. Remote model use is disabled unless explicitly configured and permitted.

Binding the UI to a network interface changes the trust boundary. Database operations on non-loopback binds require HTTPS or the explicit LAN override described in the usage guide. The LAN override permits sensitive traffic over cleartext HTTP and should be avoided on untrusted networks.

## Target package boundaries

The entry point should remain a stable compatibility façade while new logic moves into small, testable standard-library modules over time. A future layout can evolve toward:

```text
hmis_jrxml_studio/
  domain/          report configuration, JRXML rules, pure transformations
  application/     generation, audit/repair, RAG planning use cases
  adapters/        HTTP handlers and CLI argument-to-use-case mapping
  infrastructure/  file stores, queue, Java/Jasper, JDBC and model clients
  rag/             catalog retrieval, planning, validation and mapping memory
  web_ui.py        browser presentation assets
hmis_jrxml_studio_5.py  compatibility exports and process startup
studio_data/      user-owned local runtime data; never imported as code
```

This is a target boundary map, not a required immediate directory rewrite. Keep package dependencies flowing inward: adapters call application services; application services depend on domain rules and explicit infrastructure interfaces; domain functions do not import HTTP, filesystem stores, Java helpers, or model clients. Inject stores and optional integrations at startup rather than reading process globals from core logic.

## Design constraints

- **Offline first:** deterministic local behavior remains complete for core authoring. Model support stays optional and off by default.
- **Stable compatibility:** preserve existing function signatures, endpoint paths, response keys, CLI flags, and generated JRXML for existing configurations.
- **Explicit side effects:** generation, persistence, Java execution, and database access are distinct operations with visible policy checks.
- **No implicit SQL execution:** generated or edited SQL is reviewable text, never an execution instruction.
- **Minimal data exposure:** model calls receive only permitted request/schema metadata. Sensitive runtime values stay local.
- **Small standard-library modules:** retain the no-new-dependency constraint and keep the script as a façade rather than adding further unrelated features to it.
- **Backward-compatible persistence:** version JSON data, tolerate known prior forms when practical, and write changes atomically where supported.

## Staged evolution

1. **Stabilize contracts.** Record current request/response shapes, public imports, CLI flags, generated-output behavior, and persisted data formats before moving code.
2. **Extract use cases.** Move cohesive report-generation, audit/repair, and RAG workflows into package modules while leaving compatibility wrappers in the entry point.
3. **Isolate adapters.** Reduce HTTP route methods to request validation, use-case invocation, and response mapping. Keep security checks centralized and applied before dispatch.
4. **Define infrastructure seams.** Pass project, glossary, queue, model, and runtime dependencies explicitly. Keep optional integrations replaceable and disabled unless configured.
5. **Validate each change narrowly.** Compare JRXML golden output and API/CLI contracts for each extraction. Preserve offline operation and the existing user-data formats.

No implementation refactor was made as part of this architecture document. The source tree remains the authoritative description of what is currently implemented; the target structure and migration stages are recommendations.