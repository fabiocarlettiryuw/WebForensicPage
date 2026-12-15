<p align="center">
  <img src="assets/banner.png" alt="WebForensicPage" width="860">
</p>

<p align="center">
  <a href="https://github.com/fabiocarlettiryuw/WebForensicPage/actions/workflows/tests.yml"><img src="https://github.com/fabiocarlettiryuw/WebForensicPage/actions/workflows/tests.yml/badge.svg" alt="test"></a>
  <a href="https://github.com/fabiocarlettiryuw/WebForensicPage/actions/workflows/build-windows.yml"><img src="https://github.com/fabiocarlettiryuw/WebForensicPage/actions/workflows/build-windows.yml/badge.svg" alt="build windows"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="python">
  <img src="https://img.shields.io/badge/licence-MIT-green" alt="licence">
  <img src="https://img.shields.io/badge/RFC-3161-orange" alt="rfc3161">
</p>

# WebForensicPage

**A free, cross-platform tool for the forensic capture of web pages and chats,
built to support the party-appointed technical expert.**

*Designed and developed by **Fabio Carletti** aka **Ryuw**.*

*Leggi questa pagina in [italiano](README.md).*

## Digital forensics and volatile evidence

Digital forensics is about identifying, collecting, preserving, analysing and
presenting digital data so that it holds up in proceedings. One principle
governs it: whoever examines the evidence after you must be able to repeat your
steps and reach the same result. If it is not repeatable, it is not evidence —
it is an assertion.

Today, most of the conduct that ends up before a court leaves no trace on a
seized disk, but on a page. Defamation in a post or a comment, fake reviews,
harassment in a group, threats in a chat, content that breaches privacy,
publications an individual has the right to have removed: it all happens on
blogs, social networks, forums, marketplaces and messaging services. And on
those platforms, all of it can vanish in seconds. A post is deleted, a profile
is made private, a message is retracted for everyone, a page is updated and the
disputed version no longer exists.

This is the practical problem facing anyone assisting the injured party: **the
evidence is volatile and belongs to a third party**. The screenshot a client
brings to the office proves only that someone produced that image; it says
nothing about which server the content came from, nothing about when it was
collected, and anyone can alter it without leaving a trace. A photograph of a
screen can be challenged with a simple denial — under Italian law, pursuant to
Article 2712 of the Civil Code.

## What WebForensicPage does

It fixes the content *before* it disappears, in a package a third party can
verify independently, even years later and without trusting whoever produced
it: the full content, the data proving where it came from, a cryptographic
fingerprint that makes any alteration detectable, and a timestamp that
establishes the date.

It was built for the work of the party-appointed expert, and for the areas
where the speed of capture decides the outcome:

| Area | What has to be fixed |
| --- | --- |
| **Online defamation** | the post, the comment, the review and the profile that published them, before deletion |
| **Right to be forgotten** | the state of the page and of the search results at the time of the delisting request, and proof that it persisted after the formal notice |
| **Online reputation** | fake or serial reviews, smear campaigns, content republished across several domains |
| **Stalking and harassment** | messages, group chats, profiles created to harass, in their chronological sequence |
| **Trademark and copyright infringement** | copied content, clone sites, unlawful use of distinctive signs |
| **Unfair competition** | price lists, advertising claims, contractual terms published and later amended |
| **Breaches documented online** | terms of sale, availability, prices at the time of the order |
| **Unlawful data processing** | publication of personal data, active cookies and trackers, privacy notices actually displayed |

The tool is **free, open source (MIT) and cross-platform**: it runs on
GNU/Linux, macOS and Windows 11, from the command line, from a graphical
interface, or as a standalone executable that needs no installation.

It does not replace the expert and passes no judgement: it hands over a
defensible exhibit and a technical report documenting how that exhibit was
formed, leaving the assessment to the professional.

## Why a screenshot is not enough

An image of a page proves only that someone produced that image. It does not
say which IP address the content came from, it does not say when it was
created, and anyone can alter it without leaving a trace. The evidentiary
weight of a web capture rests on four elements, and WebForensicPage produces
all of them in a single pass:

| Element | What it proves | Where it lands in the package |
| --- | --- | --- |
| **Full content** | what was really there, not only what was visible | `raw/`, `rendered/`, `archive.warc.gz` |
| **Provenance** | that the content came from that server | `context.json` (DNS, IP, TLS, WHOIS) |
| **Integrity** | that nothing was touched after the capture | `manifest.json` (hashes + Merkle root) |
| **Established date** | that the package already existed at that date | `timestamps/*.tsr` (RFC 3161) |

## What a package contains

```
20261215T173000Z_example.com/
├── manifest.json              hashes of every file + Merkle root  <- this is what gets timestamped
├── manifest.sealed.json       references to the timestamps obtained
├── chain-of-custody.json      chain of custody, every event hash-chained to the previous one
├── context.json               DNS, IP, TLS certificate, WHOIS, NTP clock offset
├── raw/
│   ├── response.body          HTTP response as served, byte for byte
│   └── http.json              headers, redirect chain, status code
├── rendered/
│   ├── dom.html               DOM after JavaScript execution
│   ├── text.txt               visible text only
│   ├── screenshot.png         full-page screenshot
│   ├── page.pdf               PDF print of the page
│   ├── traffic.har            the session's entire network traffic
│   ├── archive.warc.gz        WARC 1.1 archive, replayable with replayweb.page
│   └── resources/             every downloaded resource, with its own hash
├── timestamps/
│   ├── digicert.tsr           RFC 3161 token
│   ├── sectigo.tsr            a second authority, independent of the first
│   └── manifest.json.ots      Bitcoin anchoring (optional)
├── relazione-tecnica.md
└── relazione-tecnica.pdf      technical report, readable by a lawyer or a judge
```

### How the seal works

1. every file gets three independent fingerprints: **SHA-256**, **SHA3-512**, **BLAKE2b**;
2. the fingerprints feed a **Merkle tree** with domain separation prefixes
   (RFC 6962), whose root summarises the entire package;
3. the root goes into `manifest.json`, serialised canonically (sorted keys, no
   whitespace): its fingerprint is reproducible bit for bit;
4. that fingerprint — and nothing else — is sent to the **TSAs**: the captured
   content never leaves the operator's machine.

Change one byte of one file and the Merkle root changes, so the manifest's
fingerprint changes, so the timestamp no longer matches. Tampering becomes
provable, not merely suspected.

## Installation

### Ubuntu LTS — block ready to paste over SSH

```bash
git clone https://github.com/fabiocarlettiryuw/WebForensicPage.git
cd WebForensicPage
bash scripts/setup-ubuntu.sh
source .venv/bin/activate
webforensicpage --version && webforensicpage tsa-list
```

The script installs the system packages, creates the virtual environment,
downloads Chromium, installs the OpenTimestamps client if available and runs
lint and tests. The command also has the short form `wfp`.

### Windows 11 — executable, no installation

Download from the [Releases](https://github.com/fabiocarlettiryuw/WebForensicPage/releases) page:

| File | Use |
| --- | --- |
| `webforensicpage.exe` | command line, for scripting and batch captures |
| `webforensicpage-gui.exe` | a window: paste the URL, pick the folder, press Capture |
| `SHA256SUMS.txt` | fingerprints of both executables, to verify before use |

```powershell
# verify the downloaded executable
Get-FileHash .\webforensicpage.exe -Algorithm SHA256

# capture
.\webforensicpage.exe capture https://example.com/page.php -o C:\Captures
```

On Windows 11 the executable uses the Chromium engine of **Edge** by default,
already present on the system: nothing is downloaded on first run. For a more
controlled environment (known version, no user profile, no extensions), switch
to Playwright's isolated Chromium with `--browser-channel ""`.

To build the executable yourself: [`packaging/README.md`](packaging/README.md).

## Usage

```bash
# full capture with two independent authorities and Bitcoin anchoring
webforensicpage capture https://example.com -o ./captures \
  --operator "Fabio Carletti" --case "CTP 114/2026" \
  --tsa digicert --tsa sectigo --ots

# qualified timestamp from your own QTSP
webforensicpage capture https://example.com \
  --tsa https://tsa.qtsp.example/rfc3161 --tsa-user USER --tsa-password SECRET

# HTTP response only, no browser: useful on headless servers or API endpoints
webforensicpage capture https://example.com/api/status --no-render

# capture with session video and traceroute to the host
webforensicpage capture https://example.com --video --traceroute

# chat or restricted area, using an authenticated profile created earlier
webforensicpage capture https://web.whatsapp.com --profilo client-rossi \
  -o ~/captures --case "CTP 114/2026"

# watching a page that may be altered or removed
webforensicpage monitor https://example.com/disputed-post \
  -o ./watch --interval 1h --stamp variazioni --case "CTP 114/2026"

# status of the watch, without interrupting it
webforensicpage monitor https://example.com -o ./watch --status

# verification, on another machine and years later
webforensicpage verify ./captures/20261215T173000Z_example.com --ca-file tsa-root.pem

# inspection of a single token
webforensicpage inspect ./captures/.../timestamps/digicert.tsr --digest <fingerprint>
```

### Verification with system tools alone

The package does not depend on WebForensicPage to be verified: anyone with
`openssl` and `sha256sum` reaches the same result.

```bash
cd 20261215T173000Z_example.com
sha256sum manifest.json                      # manifest fingerprint
openssl ts -verify -in timestamps/digicert.tsr -token_in \
  -digest $(sha256sum manifest.json | cut -d' ' -f1) \
  -CAfile tsa-root.pem
```

This is the property that matters in expert work: verification does not require
trusting the tool that performed the capture.

## Capturing chats and restricted areas

Chats and private boards are web pages like any other, but they sit behind
authentication: a freshly started headless browser would see only the login
screen. So the login is done once, by hand, and the session is kept in a
reusable profile:

```bash
# one-off: the browser opens, you log in, you press ENTER in the terminal
webforensicpage login https://web.whatsapp.com --profilo client-rossi

# from here on, captures run headless with that session
webforensicpage capture https://web.whatsapp.com --profilo client-rossi \
  -o ~/captures --operator "Name Surname" --case "CTP 114/2026"

webforensicpage profili                       # list the saved profiles
webforensicpage profili --elimina client-rossi
```

The `login` command needs a graphical environment: over SSH use X11 forwarding
(`ssh -X user@host`), or run it from the machine's own graphical session. Later
captures do not need one.

It works with any web-based service: WhatsApp Web, Telegram Web, Messenger, the
message areas of social networks and marketplaces, webmail, restricted portals.
It does not reach the local databases of apps installed on a phone: mobile
device extraction is a different activity, with different tools and different
precautions.

### Precautions, which here matter as much as the code

- **The profile contains the session cookies** of the account used. Treat it as
  confidential material, store it encrypted and delete it when the engagement
  ends, with `profili --elimina`.
- **Access must be lawful.** The defensible practice is for the client to log
  into their own account, in the presence of the expert, and for this to be
  recorded in the report of operations. Using someone else's credentials, even
  when supplied by the client, may amount to unauthorised access to a computer
  system (Article 615-ter of the Italian Criminal Code).
- **The manifest records that the capture was made with an authenticated
  session**, and the report states it: it is a fact to be declared, because that
  content was visible to that account and not necessarily to the public.
- **A chat documents the conversation as it appears at that end of the
  exchange.** It does not prove who physically typed at the other end: that is a
  further finding, normally reached through the provider's own records.

## Watching a page over time

When the disputed content may be altered or removed, `monitor` re-captures the
page at regular intervals and documents **when** it changed:

```
watch/
├── monitor.json              state: interval, checks performed, changes found
├── monitor-log.jsonl         one line per check, with the content fingerprints
├── variazioni/
│   └── 20261216T0930Z_....diff   textual differences between consecutive captures
└── 2026...Z_example.com/     a complete sealed package for every check
```

The comparison does not use the Merkle root, which changes at every capture
because of times, cookies and session identifiers: it uses a fingerprint
computed over the substantive artefacts alone (visible text, DOM, response
body). The screenshot is hashed but kept out of the comparison, because
animations and adverts change it on every load without the content having
changed.

With `--stamp variazioni` the timestamp is requested only for the first check
and for those where the content changed: useful when timestamps are metered at
a QTSP. No capture ever overwrites a previous one, not even when two checks fall
in the same second.

## Timestamps: what the operator chooses

| Option | Cost | Value |
| --- | --- | --- |
| Public TSAs (`digicert`, `sectigo`, `certum`, `apple`…) | free | technically sound RFC 3161 timestamp, **not** eIDAS qualified |
| QTSP (Aruba, Actalis, InfoCert, Namirial, Certum…) | metered | **qualified** timestamp: legal presumption of date and time under Article 41 of EU Regulation 910/2014 |
| OpenTimestamps | free | Bitcoin anchoring, dependent on no authority, verifiable indefinitely |

The combination recommended for a capture destined for court: **one qualified
timestamp** from a QTSP, **one public** as redundancy, and **OpenTimestamps** as
an anchor that survives the demise of any authority.

`webforensicpage tsa-list` lists the preconfigured endpoints.

## Methodology

The methodology, the standards applied and the declared limits are documented in
[`docs/metodologia.md`](docs/metodologia.md): ISO/IEC 27037, 27041, 27042 and
27043, ISO 28500 (WARC), RFC 3161, RFC 6962, EU Regulation 910/2014 (eIDAS) and
Italian Law 48/2008 ratifying the Budapest Convention.

## Declared limits

A serious forensic tool declares what it does **not** prove:

- the capture photographs the resource **as served to that client, from that
  network, at that moment**: content personalised by geography, session or
  profiling may differ for other users;
- the timestamp attests the date the package existed, **not the truthfulness of
  the page's content**;
- without an eIDAS qualified timestamp the date is technically sound but does
  not enjoy the legal presumption reserved for qualified providers;
- the clock of the capturing machine is documented with its measured offset
  against NTP, but **carries no authority**: only the TSA's time does;
- capturing a chat documents **the conversation as it appears at that end of the
  exchange**, not the identity of whoever was writing at the other end.

## Lawful use

The tool captures content that is **publicly accessible** or that the operator
has the right to access. Capturing restricted areas requires a title to do so:
instruction from the account holder, a defence mandate, an order from the
authorities. Using the tool confers no right of access.

## Contributing

Reports and proposals are welcome through
[issues](https://github.com/fabiocarlettiryuw/WebForensicPage/issues). Before a
pull request: `ruff check webforensicpage tests && pytest -v`.

## Author

Created by **Fabio Carletti** aka *Ryuw* — [github.com/fabiocarlettiryuw](https://github.com/fabiocarlettiryuw)

## Licence

[MIT](LICENSE).
