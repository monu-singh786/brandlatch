# Contributing to BrandLatch

Start with a real workflow and a small fictional example. Describe what the user wanted to change, what should remain locked, what happened and what evidence would distinguish success from failure. Use original or properly licensed fixtures. Do not include real private campaigns or screenshots.

1. Prepare the environment using the README. Keep example outputs in a temporary folder.
2. Reproduce the behavior through the command-line entry point. Add a test that fails on the old behavior. Include both the desired edit and a nearby forbidden edit whenever possible.
3. Run the full suite and, for picker changes, the browser test. Inspect the final output, the review page and a smaller preview. Use a fresh folder to test the packaged ZIP.
4. Explain compatibility for existing locks and receipts. A change to rendering, interpretation or the approval record requires a version and migration decision. Never silently rewrite an old snapshot.
5. Keep dependencies minimal and runtime offline. Changes to the distribution file list require review of the packaging allowlist and third-party licenses.

For the skill run `python -B -m unittest discover -s skills/brandlatch/tests -v`. For the companion run `python -B -m unittest discover -s mcp -v` and check the [official client exercise](mcp/README.md#developer-checks). Keep user approvals and GPT Image generation outside the server. Never substitute a developer fixture for a campaign visual.

## Before a release

Update the version in the renderer, skill metadata and release notes together. Check the CI matrix on the intended revision, run a clean installation and repeat the six-product example and a one-field correction. Review the file inventory and history for private content, secrets, rights and current contact information. Build a new archive and attach its SHA-256 checksum only after release approval. Keep personal setups, credentials, working campaigns, local proofs and virtual environments outside the source tree.
