# Pushing updates to GitHub automatically (optional)

`bash tools/update/publish_from_mac.sh --push "what changed"` (on the MacBook) builds the update on the Dell, fetches and checks the files, and then
commits and pushes them to the public update repo for you, in the safe order: the APK first, then `manifest.json` + `manifest.sig`, then the removal of
older APKs (the newest two stay). Without `--push` it only prepares the files in `~/Downloads/clock-update`, as before.

## One-time setup on the Mac
1. **A token that can only touch the update repo.** GitHub -> Settings -> Developer settings -> Personal access tokens -> *Fine-grained tokens* -> Generate new token.
   Repository access: *Only select repositories* -> `spotify-lonovo`. Permissions -> Repository permissions -> **Contents: Read and write** (nothing else). Pick an expiry
   (1 year is fine; when it expires the push asks for a new one). Copy the token once.
2. **A clone of the update repo** (the default place the script looks):
   ```
   git clone https://github.com/chrispayneseo/spotify-lonovo.git ~/lenovo-spotify-updates
   ```
3. **Let git remember the token.** The first time `--push` pushes, git asks for a username (`chrispayneseo`) and a password: paste the token as the password. macOS keeps it in
   the Keychain (Apple's git uses the `osxkeychain` helper by default; check with `git config --global credential.helper`), so later pushes need nothing.

## Why this is safe
- The token is limited to that one repo, and the repo is public anyway.
- The clock only installs an update if `manifest.json` carries a valid signature made with the key that lives **on the Dell** (`update_key.pem`), and the APK's SHA-256 matches. Someone
  who got hold of the token could break or delay updates (delete files), but could not make the clock install anything of theirs.

## Settings
`UPD_CLONE` (default `~/lenovo-spotify-updates`), `DELL` (default `chris@alfred`), `OUT` (default `~/Downloads/clock-update`).
