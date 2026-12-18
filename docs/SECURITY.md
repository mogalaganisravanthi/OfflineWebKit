# Security

OfflineWebKit makes outbound requests to user-supplied URLs. The service treats all URL and website content as untrusted.

## Implemented safeguards

- HTTP and HTTPS only; rejects URL credentials, custom ports, local names and non-public IP destinations.
- Resolves every host and rejects the target if any returned address is non-global, including private, loopback and link-local ranges.
- Revalidates destinations before every request and redirect hop; redirects are manual and limited to five.
- Requests do not inherit environment proxy settings. Requests have connect/read timeouts and are size-limited while streaming.
- Crawling stays on the starting origin, caps pages at 20, depth at 3, resources at 500, individual files at 8 MiB, total content at 40 MiB, and conversion time at 120 seconds.
- At most two conversions run concurrently; robots rules are checked for pages and assets, and an unavailable robots policy fails closed.
- Archive member paths are checked against absolute and parent-traversal paths. Generated IDs, rather than user-provided filenames, determine export directories.
- Downloaded scripts are never executed by the backend and are disabled in saved HTML. Event handlers, refresh directives, remote embeds, unsafe URL schemes and uncollected remote resource references are removed. SVG script and event-handler content is stripped.

## Important remaining risks

- DNS is checked immediately before a request, but the HTTP client performs its own DNS lookup when opening the connection. A hostile DNS answer can change between those operations (DNS rebinding / time-of-check-to-time-of-use). Deploy behind controlled network egress that blocks private, loopback, link-local and metadata networks, or use an egress proxy that pins validated destinations. Application checks alone are not a production-grade network boundary.
- The in-process task queue and SQLite setup are for a small, single-instance deployment. They do not provide durable distributed scheduling, per-user authentication, rate limiting, or multi-tenant isolation. Do not expose this service publicly without adding those controls.
- Website HTML, CSS, images, fonts and JavaScript are attacker-controlled inputs. The backend does not execute downloaded code. Scripts are retained as inert files, and SVG/HTML active behaviors are reduced, but this is not a general-purpose HTML sanitizer. Keep archives in a controlled location and inspect them before use.
- IP classification and robots policies do not establish ownership, copyright permission, or compliance with site terms. Only save content you are authorized to archive. Authentication, paywalls, CAPTCHAs and other access controls are not bypassed.
- Any production deployment should have independent security review, strict outbound firewall policy, resource monitoring and operational rate limits.
