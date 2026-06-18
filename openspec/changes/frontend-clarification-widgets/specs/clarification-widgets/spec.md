## ADDED Requirements

### Requirement: Render Compound Clarification Form
The system SHALL render all widgets provided in the backend `clarification` response inside a single UI container (`ClarificationCard`).

#### Scenario: Backend returns multiple widgets
- **WHEN** the backend returns an array of 3 widgets (e.g., AssetSelector, TimeRangeSelector, TagSelector)
- **THEN** the ClarificationCard mounts all 3 components vertically inside the chat message.

### Requirement: Local Form State Management
The ClarificationCard SHALL maintain a local state object binding each widget's `target_parameter` to its user-selected value.

#### Scenario: User selects an asset
- **WHEN** a user clicks an option in the AssetSelector widget
- **THEN** the local state object is updated with `{ "asset_ids": ["COMP-001"] }` without immediately sending to the backend.

### Requirement: Clarification Submission
The system SHALL provide a "Submit" button inside the ClarificationCard that dispatches the `clarification_id` and the accumulated local state to the API.

#### Scenario: User completes the form
- **WHEN** the user clicks Submit
- **THEN** the system calls `sendChatMessage` with the collected answers and flags the widget as resolved in the Zustand store.

### Requirement: Read-Only Historic State
The system SHALL disable all interactive widgets inside a ClarificationCard if the message's `isClarificationResolved` flag is true.

#### Scenario: User scrolls up to past clarification
- **WHEN** the user views a previously submitted ClarificationCard
- **THEN** the selected options are visually highlighted but the inputs are `disabled=true` and cannot be modified.
