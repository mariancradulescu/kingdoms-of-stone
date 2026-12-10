# Architecture decision gates

No final engine selection yet. Compare Godot and other justified client options, independent server implementations and existing legally reusable candidates. Select from measured Android export, rendering, memory, input, network latency, dedicated server compatibility, licenses, maintainability, cost, testability and deployment results. Prior research cited OpenM2 as a candidate; no dependency is approved merely by citation.

Provisional boundaries: client handles presentation, touch controls and prediction; server owns position validation, combat, cooldowns, inventory, rewards and transactions; persistent storage owns durable identities and atomic state changes. Never trust client-provided currency, loot, damage or authority. Authentication, rate limits, replay protection, privacy, moderation, auditability and abuse prevention need threat modeling before deployment. Use deterministic rule tests, integration tests, reconnect tests, simulated latency, load tests and actual Android device tests.

The initial Python model is a disposable executable specification, not a decision to ship a Python server. Numbers are illustrative, not copied from the reference or validated balancing data.
