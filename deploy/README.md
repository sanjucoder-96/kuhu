# Putting Kuhu on https

A phone's browser gives a page the microphone only over https (or on `localhost`), so a phone cannot use
`http://192.168.x.x:8000`. There are two ways, one for an afternoon of trying and one for a server that stays.

## A. Try it on a phone in five minutes

Kuhu runs on your own computer and Cloudflare lends it an https address. No account and no domain are needed.

1. Install [`cloudflared`](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/).
2. Put `KUHU_BEHIND_PROXY=1` in `.env` and start Kuhu: `python -m app`
3. In a second window: `cloudflared tunnel --url http://localhost:8000`
4. It prints an address that ends in `trycloudflare.com`. Open it on the phone, first with `/check/` at the end.
   That page tests the phone's microphone and says what the browser does to the sound.

Know before you share the address:

- **Anyone who has it can open your Kuhu.** Stop the tunnel (Ctrl+C) when you are done; the address dies with it.
- The sound passes through Cloudflare's servers, encrypted on both legs but not from Cloudflare itself. Use your own voice,
  not a patient's.
- Cloudflare calls these tunnels a testing tool, without a promise that they stay up, and allows 200 requests at a time
  ([their page](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/)).
  Do not hand one to judges as the permanent link.

## B. A server that stays

You need a Linux machine with Docker, a domain that points at it, and ports 80 and 443 open.

```
cp .env.example .env          # fill in SARVAM_API_KEY, KUHU_THERAPIST_CODE and KUHU_DOMAIN
docker compose --env-file .env -f deploy/compose.yaml up -d --build
python deploy/check.py https://your.domain
```

`check.py` needs nothing but Python and looks at the running site from outside, as a visitor would: certificate, redirect from
http, security headers, cookie flags, whether a made-up sender address is believed, whether private paths answer. It must end
with every line fine.

What is in place: Caddy fetches and renews the certificate. Kuhu runs without root rights, on a read-only disk, with
every extra right removed, and cannot be reached except through Caddy. Records live in the volume `records`.

### Looking after it

From the project folder, with `C="docker compose --env-file .env -f deploy/compose.yaml"`:

| To | Do |
|---|---|
| see if it is well | `$C ps` (healthy means that the records can be written) |
| update | `$C up -d --build` |
| save a copy while it runs | `$C exec -T kuhu python -m app.records backup - > kuhu-backup.db` |
| put a copy back | `$C stop kuhu`, then `$C run --rm -T --no-deps kuhu sh -c "cat > /tmp/c && python -m app.records restore /tmp/c" < kuhu-backup.db`, then `$C start kuhu` |

A backup is health data. Keep it encrypted (`age` or `gpg`), and delete it after a fixed time: someone who erases their
account stays in the backups made before that day.

### What was tested, and what was not

Tested on 25 December 2026 with these very containers and a certificate made by Caddy itself: every line of `check.py`;
killing Kuhu in the middle of a visit (back in under a second, still signed in); backup while running, restore, and refusal of
a broken backup.

Not tested: a certificate from a public authority (it needs a real domain), and real phones over this address.
