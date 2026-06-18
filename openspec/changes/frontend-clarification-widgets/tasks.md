## 1. Widget Components Implementation

- [x] 1.1 Implement Base Widget Container UI
- [x] 1.2 Implement AssetSelector component
- [x] 1.3 Implement TimeRangeSelector component
- [x] 1.4 Implement generic Dropdown and RadioGroup components

## 2. ClarificationCard Implementation

- [x] 2.1 Implement ClarificationCard wrapper
- [x] 2.2 Wire ClarificationCard to map over `widgets` array and mount specific components
- [x] 2.3 Implement local form state tracking inside ClarificationCard
- [x] 2.4 Implement "Submit" handler to trigger `sendChatMessage` and lock state via Zustand

## 3. Response Routing

- [x] 3.1 Implement ResponseRenderer component
- [x] 3.2 Add conditional rendering logic for `response_type === 'clarification'`
- [x] 3.3 Add conditional rendering logic for `response_type === 'answer'` and `error`
- [x] 3.4 Wire ResponseRenderer into the main Chat window message loop
