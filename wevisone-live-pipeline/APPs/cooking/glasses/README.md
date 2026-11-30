# 灶边 · native HUD

Separate application `iris.personal.cookingcopilot`, Host 2, SDK Node 24.13.0 / npm 11.6.2.
The service is fixed to `http://127.0.0.1:18776`; the HUD uses the bundled green PNG layers under `src/assets/` and calls the local service, which coordinates model requests. No remote texture download is needed. This project lives at `APPs/cooking/glasses`; run the validation commands below from this directory.

Native Client keyboard submissions go through `@irisview/osx/os/input.takeTextInput()`.
Enter cooking instructions normally. Local controls: `/录音`, `/停止录音`, `/取消录音`.
Client navigation left/right selects recording or layout; activate starts/finishes capture or switches layout;
back cancels capture. A pending proposal replaces these navigation options with confirm/cancel.
These are Client navigation controls; the green Mono display's footer is not a pair of mouse buttons.
Activation binds to the last Presented action set and rejects a newer revision until it is visible.
A recipe preview offers a return to the current meal before completing or undoing a step.
A proposal is never applied automatically. Text/voice decisions bind the captured proposal ID and kitchen revision.
Model requests allow 90 seconds; processing and failure remain visible. Recipe questions show a preview without starting a meal. The Client owns microphone consent. Importing the app and reconnecting never start capture.

Audio is validated contiguous 16 kHz mono signed little-endian PCM and limited to 30 seconds.
The revision and request ID are bound when capture is requested; another command or meal update
can make transcription stale, and the server rejects it. Cancellation is drained through the SDK end event.
ASR readiness is separate from microphone capture availability, and failures remain visible.

`POST /displayed` is sent only after a real native `Presented` fence, with captured revision/request ID.
Pending or failed fences and initial states without a command ID produce no receipt.
Receipts retry transport failures and never substitute connection readiness for presentation.
`POST /ready` reports actual Presented fences independently of command receipts,
including an initial state with no command ID, and retries temporary transport/service failures.
Subsequent Presented frames renew readiness at most every two seconds with a process session ID;
the heartbeat never advances from a timer alone without a new Presented fence.
Thin separators use native text strokes: one-pixel green Boards failed the SDK's native
program-projection stage during real simulator verification.

Validation: `node --check src/index.js`, `node --check src/format.js`, `node --test tests/*.test.js`.
Native build, simulator screenshots, and live microphone validation are separate integration checks.
