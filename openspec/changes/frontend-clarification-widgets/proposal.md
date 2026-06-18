## Why

The backend pipeline has been upgraded to a conversational "Clarification Manager" pattern (Phase 3.5). Instead of throwing errors when user queries are underspecified, the backend now pauses execution and returns a structured `widgets` payload. The frontend (UI-FE) must be updated to render these widgets dynamically inline with the chat, capture user selections, and resume the execution flow seamlessly to match the premium UX of tools like ChatGPT or Copilot.

## What Changes

- Add `ResponseRenderer` utility to parse `response_type` and mount the correct UI container.
- Build `ClarificationCard` to act as a chat bubble wrapper for incoming clarification forms.
- Create native React UI widget components (`AssetSelector`, `TimeRangeSelector`, `Dropdown`, etc.) matching the frozen backend JSON schema.
- Wire the UI forms to the Zustand `pendingClarificationId` state.
- Lock historical messages using `isClarificationResolved` to prevent state corruption when a user scrolls up.

## Capabilities

### New Capabilities
- `clarification-widgets`: Interactive UI components that render in the chat feed to resolve ambiguities inline.
- `response-routing`: The ability to dynamically render different message types (answers, visualizations, clarifications).

### Modified Capabilities
- (None existing capabilities in this context yet)

## Impact

- Impacts `src/api/assistantApi.ts` and `src/store/index.ts` (already structurally updated).
- Introduces a new `features/clarification` directory in the frontend project.
- Will require integrating Radix/shadcn-like UI primitives (if not already present) for elements like Date Pickers and Selects.
