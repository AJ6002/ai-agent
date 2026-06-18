## ADDED Requirements

### Requirement: Response Type Router
The system SHALL implement a top-level `ResponseRenderer` component that dynamically mounts different UI structures based on the `response_type` of the `AssistantResponse`.

#### Scenario: Backend sends a clarification
- **WHEN** the `responsePayload.response_type` equals `clarification`
- **THEN** the router mounts the `<ClarificationCard>` component and passes the `widgets` array as props.

#### Scenario: Backend sends an answer
- **WHEN** the `responsePayload.response_type` equals `answer`
- **THEN** the router mounts the standard text markdown renderer and any associated citations.

#### Scenario: Backend sends an error
- **WHEN** the `responsePayload.response_type` equals `error`
- **THEN** the router mounts an `<ErrorBanner>` component with the provided error message.
