# Publishing a Marrow version

Use a clean Linux checkout, Python 3.10 or newer, Clang with LLD, curl and Bash. The build pins the Marrow CLI, SDK and Blood archives by SHA-256. Run it in a fresh shell with a temporary directory outside the checkout.

1. Update the mod version, then review the identity, permissions, content counts, upstream credits and player notes in [metadata.json](metadata.json). Keep compatible releases on the same ID.
2. Run the gameplay checks for this version. Save unedited PNG captures from a disposable game in `docs/media`. Use a name matching each shot ID and include its caption in the metadata. Check for chat, identities and unrelated overlays.
3. Prepare candidate files and review the resulting checksums.

```bash
scratch="$(mktemp -d)"
source release/toolchain.sh "$scratch/tools"
python3 release/build.py "$scratch/candidate" --refresh
git diff -- release
```

4. Test the local clot in `$scratch/candidate` on a compatible Linux host. It was fused using only the extracted release layers, with content export disabled. Verify the controls, saves and visible results against the proposed listing. Test relevant client and dedicated server combinations. Rerun the build without `--refresh` into a fresh output directory to confirm the reviewed bytes.
5. Commit the reviewed files and tag the exact commit with a new `vX.Y.Z` tag matching the manifest. Push the tag. Run **Marrow release** from GitHub Actions on the default branch and enter the tag. The workflow validates the game data, tests, layer digests, tag and screenshots before creating a release. It leaves existing releases intact. For a local publication, run the same build with `--tag vX.Y.Z` on that tagged checkout and upload just the generated `files/` using the generated title and notes.
6. Recheck public downloads against `SHA256SUMS` and the source layer BLAKE3 values in `release.json`. Use the [Marrow registry instructions](https://github.com/MarrowMC/registry#readme) for a new entry or append a version to the existing entry. Keep prior downloads intact. Only the code layer and any assets ZIP belong in the submission. Use the pinned images and captions for the listing. Registry CI produces native downloads after acceptance.

First listings require maintainer review. Future updates can qualify for automatic review under the [current rules](https://github.com/MarrowMC/registry#review-rules). Preserve exported content and declare all capabilities even when that requires manual review.
