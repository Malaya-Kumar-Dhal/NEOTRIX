# Security status

Uploads have a 20 MB API limit. Remote ingestion permits only HTTP(S), resolves the host before connecting, pins the resolved addresses, rejects non-public addresses, disables redirects, caps the response at 20 MB, and times out after 15 seconds. SQLite queries use parameters for values. FORGE executes a fixed analytical function and does not execute arbitrary generated code. The API binds to loopback in the provided start script.

This is a local workstation baseline. It has no authentication or authorization for public deployment. Do not expose the API on a public interface. Further work is needed on parser resource limits, concurrency, secret handling, and execution isolation.
