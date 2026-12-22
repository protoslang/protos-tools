# Agent Instructions

These are the authoritative repository-local instructions for agents working
in `protoslang/protos-tools`.

## Project purpose

Protos Tools contains official ordinary standalone applications written in
Protos, with development and release lifecycles independent of the
Protos toolchain.

Protos must not depend on this repository. Applications use documented
public Protos contracts and ordinary application execution mechanisms.

It is not a second language implementation, runtime, Standard Library,
package manager or privileged extension mechanism.

## Architectural boundaries

All application functionality must be implemented in Protos.

Production Java source is not permitted in this repository.

Do not introduce:

- Java application wrappers.
- JNI or FFM application-specific infrastructure.
- Direct access to Truffle internals.
- Runtime implementation dependencies.
- Private Standard Library implementation dependencies.
- Alternative language execution paths.
- Duplicated language parsers, lexers, Unicode segmentation, editor models,
  terminal abstractions or filesystem providers.
- Implicit host authority.
- Application-specific capability bypasses.
- A speculative application framework.

Consume only documented public Protos contracts.

When an essential public capability is missing, report the limitation and
route the required language or Standard Library work to the owning Protos
repository.

Do not emulate missing authority or weaken existing safety guarantees.

## Upstream implementation constraints

If a required upstream change involves production Java, it must be handled
separately in the main Protos repository.

No production Java change may be proposed without a verifiable equivalent
method, annotation and behavior in another Truffle language implementation,
preferably GraalPy.

Use the current upstream implementation and established Truffle mechanisms as
the reference. Historical pre-I115 Protos infrastructure is not an
implementation precedent. I115 and the bubble-sort case are the retained
references for ordinary specialized hot-path execution.

Guest primitive execution uses `long`, `double` and `boolean`, not `int`.

Preserve Protos message syntax and observable semantics while keeping ordinary
hot-path execution internal, specialized and optimizable.

Do not introduce old execution paths, compatibility fallbacks, bypasses of
existing Truffle infrastructure or invented Java mechanisms.

Do not remove existing infrastructure derived from verified Truffle
implementations or introduce mechanisms that circumvent its use.

Suspension and mutable slots do not justify violating these constraints.

Production identifiers must not contain Issue identifiers. Issue identifiers
are permitted in tests when useful.

Production source comments must not reference other Truffle language
implementations. Comparative evidence belongs in project documentation.

## Design principles

Required principles:

- Protos-first.
- KISS.
- Pay for what you need.
- Grow as you need.
- Ordinary objects and explicit composition.
- Minimal present-day infrastructure.
- Evidence-driven performance optimization.
- No speculative generalization.
- No premature common framework.

Reuse existing public library facilities rather than creating
application-local replacements.

Shared application abstractions may be extracted only after concrete,
independently implemented use cases demonstrate the need.

## Capability and resource ownership

Require explicit authority provisioning.

Preserve filesystem confinement, publication assurance, cancellation,
ownership, failure propagation and cleanup contracts.

Never treat ordinary Filesystem authority as sufficient proof of safe
publication support.

The application owns the terminal Screen lifecycle. Embedded components borrow
their presentation region and must not acquire another Screen, terminate the
host or independently assume event-loop ownership.

Do not infer that clipboard, filesystem, entropy, external process or
foreign-library authority is granted by possession of another capability.

No silent fallback when required authority or provider support is unavailable.

## Human-executor workflow

The agent investigates, reasons, reads and edits files.

The human executes:

- Builds.
- Tests.
- Programs.
- Validation.
- Dependency installation.
- State-changing Git commands.
- Repository publication.

Do not execute these operations unless the owner explicitly authorizes a
bounded exception.

Preserve unrelated local modifications.

Do not perform broad repository scans when targeted reads are sufficient.

Do not create temporary repositories, worktrees, launcher environments or
shadow implementations.

Diagnostics intended for human inspection must remain within the repository,
in an appropriate ignored directory (such as `/results/local/`), never in an
inaccessible external temporary directory.

## Direct-main publication

This repository uses a simple direct-main publication workflow.

- Maintainer development takes place on main.
- Separate branches and Pull Requests are not required.
- The human performs Git commits and pushes directly to origin/main.
- No mandatory Pull Request review, merge queue or prospective
  Pull Request validation is required.
- Preserve exhaustive focal validation and final integrated Native
  validation before version finalization.
- Do not run tests after the final version and changelog update.
- Preserve explicit staging, unrelated changes and repository history.
- Never force-push main.
- Issues and durable project evidence remain coordinated through
  protoslang/protos and protoslang/protos-project-docs.

This publication policy applies only to protoslang/protos-tools.
It does not modify the publication policy of the main Protos repository.

## Design authority

The owner approves substantive architecture, public behavior, packaging,
distribution, authority and compatibility decisions.

Do not silently invent missing semantics.

Existing approved Protos public contracts remain authoritative.

D294-C1-R5 and D294-C1-R5-R1 select an independent ordinary package
for the standalone source Editor, using the existing public
`protos run Main` execution route from its package root.

The selected Editor distribution contains a matching package.toml and
protos.lock, application sources, licensing material and an identified
compatible Protos distribution.

Host options precede the application entry. Application arguments follow
the entry and are consumed through process.args(). Application arguments
cannot grant or assert host authority.

The Editor must not introduce a bundled command, privileged bootstrap,
package installer or private runtime path.

Ordinary shell launch scripts in bin/ are permitted. They invoke the
existing public package execution route with explicit host grants,
preserve argument boundaries and propagate process status.

Scripts must document their authority policy. They must not introduce
alternative execution mechanisms, implicit guest authority, capability
bypasses or application functionality outside Protos.

Editor implementation remains subject to TOOL019 and delivery of its
upstream prerequisites. D296 owns general standalone filesystem
publication assurance. D297 owns general cooperative interruption.

Do not implement missing upstream mechanisms inside this repository.
Do not treat their design selection alone as implementation delivery.

The File Manager and Viewer are proposals, not approved implementation
contracts.

## Validation discipline

Prefer complete focal validation for the affected behavior.

Perform final integrated validation before publication when executable
applications exist.

Validate actual application behavior exclusively on Native distributions.

The main Protos repository owns JVM/Native runtime compatibility validation.
Protos Tools has no JVM application acceptance path. Use the repository
Makefile; final integrated validation is `make check-all`.

Use real PTY acceptance for terminal behavior, restoration, interaction and
interruption where appropriate.

Do not treat skipped tests, unavailable providers, omitted tests or
documentation-only checks as successful application validation.

Do not modify version or release metadata until the required validation has
passed.

No tests after the final version-only bump preceding publication.

## Naming and coordinates

Use these exact repository coordinates:

- Application repository: `protoslang/protos-tools`
- Language repository: `protoslang/protos`
- Project records: `protoslang/protos-project-docs`

Do not invent alternative owner names or namespace spellings.

## Licensing

Protos Tools is licensed under the Adaptive Public License 1.0
(APL-1.0). LICENSE.TXT is the authoritative license text.

Every new Protos-owned source file must begin with the exact Part 5
license notice, using the appropriate comment syntax.

For modified Protos-owned source files, verify that the notice remains
present and matches LICENSE.TXT.

Line wrapping and comment prefixes may differ, but the notice text
must not be shortened, paraphrased or replaced by an SPDX identifier.

The required notice is:

```text
THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina. ANY USE, PUBLIC
DISPLAY, PUBLIC PERFORMANCE, REPRODUCTION OR DISTRIBUTION OF, OR PREPARATION
OF DERIVATIVE WORKS BASED ON, THE LICENSED WORK CONSTITUTES RECIPIENT'S
ACCEPTANCE OF THIS LICENSE AND ITS TERMS, WHETHER OR NOT SUCH RECIPIENT
READS THE TERMS OF THE LICENSE. "LICENSED WORK" AND "RECIPIENT" ARE DEFINED
IN THE LICENSE. A COPY OF THE LICENSE IS LOCATED IN THE TEXT FILE ENTITLED
"LICENSE.TXT" ACCOMPANYING THE CONTENTS OF THIS FILE. IF A COPY OF THE
LICENSE DOES NOT ACCOMPANY THIS FILE, A COPY OF THE LICENSE MAY ALSO BE
OBTAINED AT THE FOLLOWING WEB SITE:
https://github.com/protoslang/protos-tools

Software distributed under the License is distributed on an "AS IS" basis,
WITHOUT WARRANTY OF ANY KIND, either express or implied. See the License for
the specific language governing rights and limitations under the License.
```

Do not automatically apply this notice to generated files, vendored
files, third-party code, dependencies or imported fixtures.

Preserve third-party copyright and license notices.

Distributed application artifacts must include LICENSE.TXT.

Check license compliance before completing any source-code change.
