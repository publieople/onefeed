# Real official plugin preview: discovery integrity

- Enable all seven canonical official plugins in an isolated, non-demo test state; leave installed user data and release untouched.
- Concurrent discovery from the feed refresher, settings and health checks must not falsely report any duplicate identifier. Truly distinct directories with identical identifiers must still report a duplicate.
- Settings must distinguish loading, failed loading and actually empty installed lists.
- Validate actual public and previously available authenticated read-only feed retrieval; report expired authentication and network failure rather than fabricate entries. Include public RSS and unified local Agent search.
