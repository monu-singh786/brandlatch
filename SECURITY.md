# Security and privacy

Render trusted, local image and font files in a dedicated work folder using a maintained Python environment. Treat all third-party media, fonts and CSV data as untrusted inputs. Keep original requests, snapshots, proofs and receipts private. A comparison includes the earlier image and can expose content removed from the final version.

New artwork generation uses the assistant's online GPT Image tool. Share only the necessary creative idea and explicitly approved references. Do not send private logos, customer data, keys or entire designs by default. Keep the prompt, original image and receipts in a private project folder. Inspect generated imagery before use. The declared origin of an asset is not proof of authorship.

The local MCP companion runs on stdio for a single trusted project. Use a dedicated, non-shared folder in a patched environment, start read-only and enable the creation of output folders only when requested. It does not expose arbitrary commands or paths. A client can see IDs, relative review locations and summary counts. Tool annotations do not enforce host permissions. Avoid concurrent writers, synced locations and untrusted writable folders. Never expose this process through a network bridge.

The renderer has no telemetry, cloud connector or publish action. Local file links, unexpected fields and missing assets stop the job. File IDs support comparison with a separately saved reference. They cannot establish a person's authority to change a brand. Keep IDs separate from the files being checked. Read the [limits and trust model](skills/brandlatch/references/limits.md).

The flat revision folder contains both images, a scaled comparison, a mask, pixel counts and a replay record. Never upload that whole folder instead of the selected final image. Review the requested region on the original, especially when lettering touches a logo or an object. Pixel checks do not recognize words or authorize the selected area. A protected master preserves a copy and detects changes against its ID. It does not change file permissions on the user's original.

For a suspected security issue, use the repository's private vulnerability reporting channel if enabled. If no private channel is listed, request one publicly without disclosing details. Never attach private artwork, customer records, login details, licensed fonts or local paths. A useful report includes the release version, runtime versions, affected command and a synthetic reproduction shared privately.
