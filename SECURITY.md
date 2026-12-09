# Security

## Reporting a vulnerability

Please report security problems privately through GitHub: on the repository's **Security** tab,
choose **Report a vulnerability**. Don't open a public issue for a security problem.

Include what you found, how to reproduce it, and which version and package (Python, Node,
WebAssembly) it affects. Expect an acknowledgement within a week. Once a fix is released, the
advisory is published with credit to you, unless you'd rather not be named.

## Scope

postalite parses untrusted text, so these count as vulnerabilities:

- a crash, panic, hang or unbounded memory use on some input;
- a way for input to affect anything outside the returned result;
- a published package that differs from the tagged source.

Wrong parses are bugs, not vulnerabilities: please open a normal issue for them.

## Supported versions

Only the latest release gets security fixes until 1.0.
