# HDRpush Community security

Committers and reviewers: Andrea Vivoda (GitHub user: vivo1970).

Approvers: Andrea Vivoda (GitHub user: vivo1970).

## Report a security concern

Email [info@andreavivoda.com](mailto:info@andreavivoda.com) with the subject **[Security] HDRpush Community**. Please keep reports about suspected vulnerabilities, unintended catalog access or exposed credentials out of public GitHub Issues.

Include the affected version, operating system, Lightroom Classic version, impact, a short description of what you observed and a safe way to reproduce the symptom using test data. Indicate whether the bridge was already installed. Redact all credentials, session identifiers and identifying paths. If sensitive material is necessary, ask for a suitable transfer method before sending it. Do not send live catalogs, private photos or executable attachments.

Reports are reviewed on a best-effort basis. Please coordinate public disclosure with the maintainer. Routine errors belong in [Support](SUPPORT.md).

## Trust boundaries

HDRpush runs with the permissions of your user account. Its companion plug-in can read information from the active Lightroom catalog and execute Lua instructions inside Lightroom. Treat access to the bridge as privileged access to your editing environment. The controls in the HDRpush window are not a security boundary for other software that can use the bridge.

- The application installs the bundled plug-in if absent. For a compatible existing installation it may add `LrForceInitPlugin = true` to `Info.lua` so the plug-in initializes on startup. A shared installation may affect other tools.
- HDRpush starts its own bridge worker or reuses a local server. An independently managed server can remain active after HDRpush closes. The enabled plug-in can initialize whenever Lightroom starts.
- The application accepts loopback bridge host settings only. The default is `127.0.0.1:8765`. Local HTTP is not TLS-encrypted. The bridge uses a shared token for commands and session information for plug-in communication. A successful health check alone does not establish that the plug-in is connected.
- The default profile file is `%USERPROFILE%\.lightroom\profiles\default\bridge.json`. A custom lightroom-py home or profile can change the location. The file contains a readable secret. Treat plug-in preferences, diagnostic URLs and logs as potentially sensitive as well.
- Use only trusted software under the same Windows account. Do not share the profile, forward the port, expose it on a network or grant public inbound access. On managed systems, ask the administrator about local loopback policy.
- Temporary TIFFs can contain recognizable images. CSV files can identify projects or clients. Store exports in trusted folders and inspect them before sharing. See [Privacy](PRIVACY.md).

## Verify the Windows download

**Version 1.1**

Use Get-FileHash -Algorithm SHA256 on the downloaded ZIP or portable EXE and compare
the result with the matching entry in SHA256SUMS.txt on the [1.1 release](https://github.com/vivo1970/hdrpush-community/releases/tag/v1.1).
Stop if the digest differs. The following older digest applies only to 1.0.

**Version 1.0 · Windows**

Download from the [official release](https://github.com/vivo1970/hdrpush-community/releases/tag/v1.0). In PowerShell, from the download directory, run

~~~powershell
Get-FileHash -Algorithm SHA256 .\HDRpush-Community-1.0.exe
~~~

For the **Windows EXE built on 20 December 2026** ([build and attestation](https://github.com/vivo1970/hdrpush-community/actions/runs/50690934693)), the SHA-256 is

~~~text
2970f035466af949f5f9257fdcb4ab00e8ec865db64dac219df2360f1572b790
~~~

A different build, archive or source download has a different hash. A match checks file integrity against that release. It does not certify publisher identity. If the hash differs or the origin is uncertain, do not run the file. Respect operating system warnings and organizational security policies.

## If you suspect unauthorized access

Stop using HDRpush. If a normal batch is running and it is safe to wait, use **Stop** and let the current file finish. Close HDRpush, disable the plug-in in Lightroom and check whether another application manages a bridge. Contact your administrator if appropriate. Treat exposed tokens as compromised and coordinate replacement with all tools sharing that profile. Review catalog changes and backups before resuming work. Preserve only redacted evidence for the report.
