# Zion interpreter runtime

The project identifiers and live verification below describe the original
bridge-branch integration. Moving this app into `APPs/cooking/` does not deploy a
new Zion project, transfer login sessions, or perform another live model call.
New collaborators need access to this project or their own configured deployment;
local explicit commands remain available with `COOKING_AGENT_MODE=off`.

The private, backend-only Zion project **灶边 Cooking Copilot** has project ID
`KrABb5MLBxL`, agent `y0sdr8mb5`, and text input argument `nbrv7ijj7`.
Its deployed model is `azure/gpt-4.1-nano` in namespace `functorz`, temperature 0,
one round, non-streaming text output limited to 1500 tokens. The output is a JSON
plan; local strict validation and explicit confirmation remain required before
any operation changes kitchen state. No frontend has been published.

`ZionInterpreter.interpret(payload)` in `zion_bridge.py` returns the model's JSON
object. `metadata` describes the transport separately, without adding provider
fields to the strict model response. Provider errors are sanitized, and model
Markdown, arrays or invalid JSON are rejected rather than repaired.

## Server setup

Install Node.js/npm, authenticate locally with `npx -y zion-mcp@2.8.3 login`, and
keep that session on the machine running the Python server. The adapter runs the
version-pinned CLI's **deployed runtime** GraphQL interface as the authenticated
Zion admin. It does not extract or copy its token. This is a local developer
integration, not an anonymous public-client credential scheme. Browser and
glasses clients must never receive this session or run the CLI themselves.

Unity/Codely developer keys are unrelated credentials and are never used as
LLM keys. No OpenAI-style API key is required by this transport. Do not commit
`.zion-mcp/`, local session files, runtime logs or tokens. Calls disable CLI file
and GraphQL body logging. On Windows the adapter invokes Node's `npx-cli.js`
directly with `shell=False`, preventing user text from becoming cmd/PowerShell
commands. The CLI still launches exactly `npx -y zion-mcp@2.8.3` semantically.

## Verified live protocol

When the Python server runs in WSL and Zion is logged in on Windows, use Windows
Node through WSL interop, preserving the existing Windows Zion session:

```sh
export ZION_WINDOWS_NODE=/mnt/e/Environment/node/node.exe
export ZION_WINDOWS_NPX=E:/Environment/node/node_modules/npm/bin/npx-cli.js
```

The adapter forwards logging controls with `WSLENV` and invokes the executable
directly, without a shell, helper HTTP port, token copy or credential extraction.
Forward slashes in the Windows script path avoid WSL command-line backslash
translation. This interop route was verified from Ubuntu WSL against the deployed
GraphQL service (`__typename` returned `Query`).
The Python `ZionInterpreter` itself was also run inside Ubuntu WSL through this
route and completed a real deployed model call, returning a JSON clarification.

HTTP service endpoint:
`https://zion-app.functorz.com/zero/KrABb5MLBxL/api/graphql-v2`.
The CLI manages authentication. Start a deployed agent conversation:

```graphql
mutation($request:String) {
  fz_zai_y0sdr8mb5(nbrv7ijj7:$request)
}
```

The mutation returns a numeric conversation ID. Poll until completed or failed:

```graphql
query($id:Long!) {
  fz_zai_conversation_result(conversationId:$id) {
    conversationId status data
  }
}
```

Invoke either operation through
`npx -y zion-mcp@2.8.3 runtime graphql --projectExId KrABb5MLBxL --query QUERY --variables JSON`.
The adapter gives the entire start/poll sequence a 55-second deadline. Each call
uses remaining time; a timed-out local request may still finish remotely.
The backend stores conversations, so only send the minimal cooking context and
remember that live verification consumes the project's AI allowance.

On 2026-11-07 a real deployed smoke using synthetic context (19:00, two people,
two burners) and `今晚人数变成三位，只有一个炉头，把开饭提前20分钟` completed with:

```json
{"summary":"…","actions":[{"op":"meal.update","servings":3,"burners":1,"deadline":"18:40"}],"clarification":null}
```

The original catalog-listed `gpt-6-luna` configuration built and deployed but
failed its real call because the provider rejects Zion's `temperature` parameter.
The selected GPT-4.1 nano model completed the same real runtime path. A successful
schema sync alone is not evidence of a successful model call.

The agent has no database/API contexts or callable tools. No cloud profile table
was created; local profiles remain the source of durable preferences for now.
Recipe questions return read-only `recipe.preview` with a supported `dish`,
including 辣椒炒肉. Only explicit new-meal wording emits `meal.new` followed by
`meal.update`; local profile defaults supply unspecified cooking conditions.
