## Context

The backend has implemented the Phase 3.5 Clarification Manager, which halts orchestration when query intent parameters are missing or ambiguous. It returns a payload with `response_type: 'clarification'`, a generated `clarification_id`, and a list of `widgets` (e.g., Asset Selector, Time Range Picker).

The frontend must dynamically render these widgets as native React components inline within the chat interface, allow the user to supply the missing information, and submit it back via the API to resume orchestration.

## Goals / Non-Goals

**Goals:**
- Implement `ResponseRenderer.tsx` to handle `clarification` response types.
- Implement `ClarificationCard.tsx` as a container for compound clarification forms.
- Implement strict React components matching the 12 frozen widget schema definitions.
- Wire components to the Zustand store (`pendingClarificationId`) and handle read-only state for historical messages.

**Non-Goals:**
- Do not implement complex new visualizations in this change.
- Do not modify the backend clarification logic.

## Decisions

**Decision 1: Widget Mapping Registry**
- We will use a dictionary/registry pattern in `ResponseRenderer` (or `ClarificationCard`) to map string `widget_type` (e.g., `asset_selector`) to the actual React component (`<AssetSelector />`). This keeps the rendering logic clean and extensible.

**Decision 2: Form State Management**
- The `ClarificationCard` will maintain local React state for the form values (`Record<string, any>`). It will only push data to the global Zustand store / API upon clicking "Submit".

**Decision 3: Read-Only Historical State**
- If a `ChatMessage` in the Zustand store has `isClarificationResolved: true`, the `ClarificationCard` will render the widgets in a disabled, visual-only state to represent what the user historically selected.

**Decision 4: Re-Entry API Call**
- When "Submit" is clicked, the UI will call `sendChatMessage` passing the `clarification_id` and the `answers` dictionary, and the UI will append a hidden or stylized message to the feed to indicate progression.

## Risks / Trade-offs

- **[Risk] Schema Mismatch** -> The UI components MUST strictly adhere to the properties defined in `src/types/widgets.ts`. If the backend sends an unknown property, the UI should gracefully ignore it or render a fallback.
- **[Risk] Stale Clarification IDs** -> If a user attempts to submit a historical widget that isn't locked (due to state loss), the backend will reject it. Mitigation: Backend already handles invalid clarification IDs. Frontend should catch and display toast notification.
