# Deploying the embedded chat assistant

The Chat assistant tab embeds a separately deployed
[Open WebUI](https://github.com/open-webui/open-webui) instance in an iframe.
Open WebUI is a full server application; it is not part of this repository and
is not bundled with the static site.

Files here: `docker-compose.yml`, `.env.example`, `nginx/kybele.conf`.

## Topology

| Host | Serves |
| --- | --- |
| `example.org` | the static KYBELE UI (this repository) |
| `chat.example.org` | Open WebUI, reverse-proxied to `127.0.0.1:3000` |

A **subdomain of the main site** is required, not an unrelated host and not a
subpath:

- Open WebUI does not serve reliably under a subpath such as `/chat/` —
  generated URLs drop the prefix. Do not try it.
- `example.org` and `chat.example.org` are cross-origin but *same-site*, so the
  Open WebUI session cookie is not treated as third-party inside the iframe.
  A genuinely cross-site host breaks the session in Safari and Chrome.

## Run it locally

`docker-compose.local.yml` and `nginx/local.conf` mirror the production
topology on one machine — same proxy, same identity seam, no TLS:

| URL | Serves |
| --- | --- |
| `http://localhost:8080` | the static KYBELE UI (this repo, bind-mounted) |
| `http://localhost:8081` | Open WebUI |

Both are `localhost`, which is same-site for free: cookies ignore the port, and
storage partitioning keys on the site rather than the origin. `app.js` points
`CHAT_EMBED_URL` at `http://localhost:8081/` automatically when the page is
served from localhost, so no edit is needed for local work.

1. **Start the model backend.** The default is the `kybele-middle` stack
   (`llama-server`, service name `llm`):

   ```bash
   docker compose -f ../kybele-middle/compose.mac.yaml up -d
   ```

   Open WebUI joins that project's Docker network and reaches it as
   `http://llm:8000/v1` — container to container, so it does not depend on the
   host loopback or on the published port. The network is declared `external`
   in `docker-compose.local.yml`, so **kybele-middle must be running first** or
   the stack will not start. Copy its `VLLM_API_KEY` into `OPENAI_API_KEY` in
   `deploy/.env`; `llama-server` rejects unauthenticated requests.

   To use host Ollama instead, set `ENABLE_OLLAMA_API=true` and
   `ENABLE_OPENAI_API=false` in `deploy/.env` and start it on all interfaces —
   a container cannot reach the host's loopback:

   ```bash
   OLLAMA_HOST=0.0.0.0:11434 ollama serve
   ```

   That exposes Ollama to your local network for as long as it runs; stop it or
   firewall port 11434 when you are done.

2. **Create `deploy/.env`** from `.env.example`. Generate the key with
   `openssl rand -hex 32`. Start in phase 1:

   ```ini
   ENABLE_SIGNUP=true
   TRUSTED_EMAIL_HEADER=
   TRUSTED_NAME_HEADER=
   ```

3. **Bring the stack up and claim the admin account.** The first account created
   becomes the admin, so do this before anything anonymous can reach it:

   ```bash
   docker compose -f deploy/docker-compose.local.yml --env-file deploy/.env up -d
   curl -X POST http://localhost:8081/api/v1/auths/signup \
     -H 'Content-Type: application/json' \
     -d '{"name":"KYBELE admin","email":"admin@kybele.local","password":"CHANGE_ME"}'
   ```

   First boot takes a minute or two: Open WebUI downloads its embedding model
   before it starts serving, and the proxy returns 502 until it does.

4. **Switch to anonymous mode** — in `deploy/.env`:

   ```ini
   ENABLE_SIGNUP=false
   TRUSTED_EMAIL_HEADER=X-User-Email
   TRUSTED_NAME_HEADER=X-User-Name
   ```

   then `docker compose -f deploy/docker-compose.local.yml --env-file deploy/.env up -d`.

5. **Open `http://localhost:8080`**, go to Chat assistant → Open WebUI. You
   should land in a chat with no login screen. A second browser profile gets a
   different `kyb_anon` cookie and therefore a different, empty chat list.

Stop the stack with
`docker compose -f deploy/docker-compose.local.yml down`; add `-v` to discard
the accounts and chat history as well.

### Changing settings that Open WebUI has already stored

Most configuration is *PersistentConfig*: Open WebUI writes it to its database
on first launch, and from then on the stored value wins and the environment
variable is **silently ignored**. Change a backend URL in `deploy/.env`, restart,
and nothing happens — the model list stays exactly as it was.

Both compose files therefore set `ENABLE_PERSISTENT_CONFIG=false`, which keeps
the environment authoritative and makes `deploy/.env` the single source of
truth. If you would rather manage settings through the admin UI, remove that
line — but then treat the env block as first-boot seed values only.

Plain environment variables such as `BYPASS_MODEL_ACCESS_CONTROL` and
`WEBUI_AUTH_TRUSTED_EMAIL_HEADER` are not affected; they are read on every boot.

### Reaching the admin account once trusted headers are on

Trusted-header mode replaces password login entirely — `/api/v1/auths/signin`
rejects any request that does not carry the header, so the admin password is
unusable while the mode is active. Admin access means presenting the admin's
address in the header, which only something inside the trust boundary may do:

```bash
docker exec kybele-open-webui curl -s -X POST http://localhost:8080/api/v1/auths/signin \
  -H 'Content-Type: application/json' -H 'X-User-Email: admin@kybele.local' \
  -d '{"email":"x","password":"x"}'
```

In production, do the equivalent over an SSH tunnel to the loopback port. This
is also the clearest demonstration of why that port must never be exposed: the
header is the whole of the authentication.

Related: do **not** set `ENABLE_PASSWORD_AUTH=false` to "harden" a
trusted-header deployment. The signin endpoint checks it first and returns 403
before it ever reads the header, which locks everyone out, guests included.

## Deploy on a private network by IP

`docker-compose.lan.yml` and `nginx/lan.conf.template` run the whole site on one
VM addressed by IP, with no domain and no TLS — currently `10.54.71.153`:

| URL | Serves |
| --- | --- |
| `http://10.54.71.153` | the static KYBELE UI (this repo, bind-mounted) |
| `http://10.54.71.153:8081` | Open WebUI |

Same IP means same site, so the iframe session works as on localhost. nginx
refuses `/.git`, `/deploy/` and `/tools/` because the repository is served
whole. `app.js` maps the IP to its Open WebUI origin in `CHAT_EMBED_HOSTS`; add
an entry there if the VM's address changes.

### SIBiLS model in Open WebUI

The bare model served by vLLM (`qwen8b`) in Open WebUI answers from its training
alone; it has no access to SIBiLS or the web. `openwebui/kybele_sibils_pipe.py`
is an Open WebUI pipe function that adds a **KYBELE · SIBiLS literature** entry
to the model picker. The steps run in a fixed order in code, not through model
tool-calling (vLLM runs without `--enable-auto-tool-choice`). For each question
it:

1. takes the user's question as the query. A question mostly in a non-Latin
   script (e.g. Greek) is first translated to English by the local model, and
   the query sent is shown. No instructions, role labels or history are added;
2. runs, in parallel, SIBiLS `POST /qa` in **extractive** mode (exact spans
   with `answer_score`, `depth: fast`) and a web search: Wikipedia's API
   queried directly for each scientific name, plus the internal SearXNG with
   the scientific name as the query. The top pages are fetched and cut down to
   the sentences that mention the name;
3. shows SIBiLS spans with confidence and links (SIBiLS `/fetch`, PubMed, PMC)
   and `notes[].message` verbatim, then the web results, each as Open WebUI
   citations. Spans below `MIN_SPAN_SCORE` are not shown, but their documents
   are listed and their passages are still used;
4. has the local model cross-check both, in English, one bullet per part of
   the question, each labelled SIBiLS / web / both / conflict. Code then
   resets every label from the source tags the bullet cites, flags tags that
   match no source, replaces a "body size" that has no measurement, and lists
   capitalised terms and measurements that appear in no source ("Not found in
   any source above");
5. if the question was not in English, adds a collapsed machine translation of
   that summary. With the 8B model it is noticeably less accurate than the
   English text (it has rendered "Distribution" as "diet"), so it is labelled
   as such.

SIBiLS is the primary, curated source; web text is labelled uncurated. A failed
SIBiLS request, or an empty `collection_results` with `error` set, is shown as an
error; the summary is then headed "web sources only". Background tasks (chat
titles, tags) go to the local model without any search. The local model's URL
and key come from the container's `OPENAI_API_BASE_URL` / `OPENAI_API_KEY`, and
the model name from its `/models` list unless the `LLM_MODEL` valve is set, so
no secret is stored in the function. Everything else (mode, thresholds, budgets,
engines, Wikipedia editions, blocklist) is a valve under Admin → Functions.

The context is 16,384 tokens: `EVIDENCE_CHARS` (30,000) is split 60/40 between
SIBiLS and web text, which leaves room for `SUMMARY_TOKENS` (900).

**SearXNG** (`searxng` service, `searxng/settings.yml`) has no published port;
only containers on the compose network reach it. From this network most engines
fail: Google, Bing, Qwant, Yahoo and Mwmbl time out, refuse or return nothing;
Brave returns unusable `/go/v1` links; DuckDuckGo works until it starts asking for
CAPTCHAs under repeated queries. The pipe therefore asks for `duckduckgo web`,
`wikipedia`, `wikispecies` and `duckduckgo`, and does not depend on SearXNG for
Wikipedia. Wikimedia engines need `general.contact_url`, set to the project's
public site. `SEARXNG_SECRET` in `deploy/.env` signs its sessions.

Install or update it after editing:

```bash
sudo docker cp deploy/openwebui/kybele_sibils_pipe.py kybele-open-webui:/tmp/
sudo docker cp deploy/openwebui/install_pipe.py kybele-open-webui:/tmp/
sudo docker exec kybele-open-webui python3 /tmp/install_pipe.py admin@kybele.local
```

The function lives in Open WebUI's database (the `open-webui` volume), so it
survives container recreation but not `down -v`.

### Public access through a Cloudflare Tunnel

The VM has no working public address, so it is published through a Cloudflare
named tunnel: `cloudflared` runs on the VM as a systemd service (`sudo systemctl
status cloudflared`) and holds an outbound connection to Cloudflare. Nothing
listens publicly and no inbound firewall rule is needed. The `kybele-ai.eu`
zone is on Cloudflare; the tunnel's public hostnames are set in the Zero Trust
dashboard (Networks → Tunnels → `kybele-ui`):

| Hostname | Service |
| --- | --- |
| `kybele-ai.eu`, `www.kybele-ai.eu` | `http://localhost:80` (nginx, static UI) |
| `chat.kybele-ai.eu` | `http://localhost:8081` (nginx, Open WebUI seam) |

The service type must be HTTP: nginx speaks plain HTTP and Cloudflare
terminates TLS, so HTTPS here gives a 502. Point the chat hostname at nginx on
8081, never at the Open WebUI container, so the trusted header is always set by
nginx. `app.js` maps both UI hostnames to `https://chat.kybele-ai.eu/` in
`CHAT_EMBED_HOSTS`. In `deploy/.env`, `UI_ORIGIN` lists every origin allowed to
frame the chat (space-separated), and `WEBUI_URL` / `CORS_ALLOW_ORIGIN` override
the LAN defaults with the public chat origin (`CORS_ALLOW_ORIGIN` separates
origins with `;`). The tunnel token lives only in the systemd unit; rotate it
from the dashboard if it leaks.

The model backend is kybele-middle's NVIDIA `compose.yaml` (vLLM) on the GPU VM
`10.53.23.122`, reached over the network rather than a Docker network. On that
machine, in kybele-middle's `.env`:

```ini
BIND_ADDRESS=0.0.0.0          # default 127.0.0.1 is unreachable from here
VLLM_API_KEY=<the OPENAI_API_KEY value from this VM's deploy/.env>
```

then `docker compose up -d --build`. That vLLM runs without
`--enable-auto-tool-choice`, so it rejects any request that carries tools
(`"auto" tool choice requires --enable-auto-tool-choice ...`). Open WebUI
defaults to native function calling and sends its built-in tools with every
chat, so the compose file sets `DEFAULT_MODEL_PARAMS` to
`{"function_calling":"legacy"}`. Remove it only once vLLM is started with
`--enable-auto-tool-choice --tool-call-parser hermes`. Restrict port 8000 on the GPU VM to this
VM's address if the network is shared. Open WebUI lists the model as soon as
`http://10.53.23.122:8000/v1/models` answers; nothing here needs restarting.

`deploy/.env` holds `PUBLIC_HOST`, `UI_PORT`, `CHAT_PORT`, `UI_ORIGIN`,
optionally `WEBUI_URL` and `CORS_ALLOW_ORIGIN` (see the tunnel section above),
`WEBUI_SECRET_KEY`, `OPENAI_API_BASE_URL` and `OPENAI_API_KEY`, plus the same
`ENABLE_SIGNUP` / `TRUSTED_*_HEADER` phase switch as the local stack (see "Run it
locally", steps 2–4: register the admin, then turn on trusted headers). Docker
needs `sudo` on this VM:

```bash
sudo docker compose -f deploy/docker-compose.lan.yml --env-file deploy/.env up -d
```

The admin password is in `deploy/.admin-credentials` (git-ignored); reach the
admin account as described under "Reaching the admin account" above.

## First run in production, in this order

The order matters: **the first account Open WebUI creates becomes the admin.**
Bring the service up with trusted-header auth switched off, claim the admin
account yourself, then switch it on.

1. **Prepare the environment.**

   ```bash
   cp deploy/.env.example deploy/.env
   # set WEBUI_URL, and generate a key:  openssl rand -hex 32
   ```

2. **Start with header auth disabled** — comment out both
   `WEBUI_AUTH_TRUSTED_*` lines and set `ENABLE_SIGNUP: "true"` in
   `docker-compose.yml`, then:

   ```bash
   docker compose -f deploy/docker-compose.yml up -d
   ```

   Open `https://chat.example.org` directly and register. That account is the
   admin. Configure the model backend now, while you can still reach the
   settings as a normal logged-in user.

3. **Switch on the anonymous identity seam** — restore both
   `WEBUI_AUTH_TRUSTED_*` lines and set `ENABLE_SIGNUP: "false"`, then
   `docker compose -f deploy/docker-compose.yml up -d`.

4. **Install the proxy config**, adjusting hostnames and certificate paths:

   ```bash
   sudo cp deploy/nginx/kybele.conf /etc/nginx/sites-available/kybele.conf
   sudo ln -s /etc/nginx/sites-available/kybele.conf /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   ```

5. **Point the frontend at it.** In `app.js`, add the site's hostname and its
   chat address to `CHAT_EMBED_HOSTS`:

   ```js
   'example.org':'https://chat.example.org/',
   ```

   At an address that is not listed, the chat view shows a button that opens
   `CHAT_PUBLIC_URL` (`https://chat.kybele-ai.eu/`) in a new tab instead of a
   blank or blocked frame. The iframe is only mounted the first time a visitor opens the
   chat view, so the service is not hit by every page view.

## How anonymous access works

`WEBUI_AUTH=False` is **not** used, and must not be. It is single-user mode:
every visitor shares one account and sees everyone else's conversations, and it
only applies to a database with no existing users.

Instead, nginx issues a random `kyb_anon` cookie per browser and derives an
address from it — `anon-<id>@anon.kybele.invalid` — which it sends as
`X-User-Email`. Open WebUI auto-creates one account per distinct address, so:

- no login screen for guests;
- each browser gets its own private chat history;
- nobody can read anybody else's conversations.

One more setting follows from this: `BYPASS_MODEL_ACCESS_CONTROL=true`. Models
discovered from the backend are admin-only until explicitly granted, and with
every visitor a guest there is nobody to grant them to — without it the chat
loads correctly but the model picker is empty and nothing can be sent. Turn it
off only once real users and tiered model access exist.

Two consequences to keep in mind:

- **The proxy is the entire security boundary.** Anything able to reach
  port 3000 directly can present any `X-User-Email` and become any user. Keep
  the container bound to `127.0.0.1` and never forward a client-supplied
  `X-User-*` header.
- **The user table grows by one row per browser.** Prune stale guests
  periodically — accounts matching `anon-%@anon.kybele.invalid` that have not
  been seen for, say, 90 days. Do this from the admin panel or against the
  database volume, with the service stopped.

## Stage 2: real users after login

When KYBELE gains its own login, delete the two `$anon_*` maps in
`nginx/kybele.conf` and set `X-User-Email` from the authenticated session
(`auth_request`, an OIDC id-token claim, or whatever the app exposes). The
container config and the frontend do not change — the header is the only seam.

Open WebUI keys accounts by email address, so a guest's earlier conversations do
**not** follow them into their real account. That is expected. If it matters,
tell users before they sign in.

## Verifying

```bash
curl -sI https://chat.example.org | grep -iE 'x-frame-options|content-security-policy|set-cookie'
```

Expect a `frame-ancestors` policy naming the KYBELE origin, a `kyb_anon`
cookie, and **no** `X-Frame-Options`. Then, in two different browser profiles:
each should land straight in a chat with no login screen, send a message,
survive a reload with its own history intact — and neither should see the
other's conversations.

If the frame stays blank, check the browser console for a framing refusal
(CSP/X-Frame-Options), and confirm the WebSocket upgrade headers are in place —
without them the chat loads but never streams a reply.
