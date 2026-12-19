# ADR 0001: Local single-token bridge

The bridge is a single-machine Python standard-library service. One token represents a trusted device and grants all capabilities, matching the remote-control scope. Constant-time comparison, rate limiting, loopback-only pairing, and HTTPS tunneling reduce exposure. Fine-grained multi-user namespaces remain future work.

The server uses bounded worker threads instead of asyncio because DSH RPC, file APIs, Windows controls, and SSE are blocking operations. DSH RPC concurrency is capped at two and each method has a circuit breaker.
