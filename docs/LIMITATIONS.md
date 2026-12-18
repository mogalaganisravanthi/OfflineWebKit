# Limitations

- Snapshots are best-effort, not a guarantee of 100% offline compatibility.
- Only same-origin HTML pages are crawled. There are strict page, depth, resource, byte and time limits.
- Only supported public assets are fetched; unsupported response types and resources disallowed by robots.txt are skipped.
- Scripts are downloaded for reference but are disabled in copied HTML. Login, search, forms, APIs, dynamically generated content, streaming and service-worker behavior may not work.
- CSS and HTML references are rewritten only when the referenced resource was safely collected. Uncollected remote resource references are removed or neutralized.
- The scan route is synchronous and the background queue is process-local. Restarting the backend interrupts in-progress jobs and marks them failed.
- Site policy and robots.txt can change after a snapshot. Users are responsible for permission, copyright and terms-of-service compliance.
- DNS rebinding cannot be completely prevented by a pre-request DNS check alone. Production deployments need controlled network egress.
