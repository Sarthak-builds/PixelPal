# Deploying the landing site on Vercel

The site is a static Vite build plus one function, `api/waitlist.ts`. No download is offered yet.

1. In Vercel, import the GitHub repository. Set **Root Directory** to `site`. The settings in `vercel.json` do the rest (build `npm run build`, output `dist`).
2. Add the **Upstash for Redis** integration (Marketplace > Storage). It adds `KV_REST_API_URL` and `KV_REST_API_TOKEN` to the project.
3. Add `WAITLIST_SALT` (a long random text) in Settings > Environment Variables. See `.env.example`.
4. Deploy. Open `/waitlist/`, join with a test address, and check the key `waitlist:email:<address>` in the Upstash data browser.

## The list
- One key per address: `waitlist:email:<address>` holds `{ "joined_at": "...", "consent": true }`.
- `waitlist:emails` is a set of all addresses (Upstash console: `SMEMBERS waitlist:emails`).
- To remove someone: `DEL waitlist:email:<address>` and `SREM waitlist:emails <address>`.
- The visitor's IP address is never stored. A salted hash counts sign-ups per hour (5 per hour) and expires.

## Checks
- `npm run build` (types and build).
- `node --test api/waitlist.test.ts` (waitlist rules and store).
- Not verified yet: the function's `.ts` imports on Vercel's builder. The first preview deploy shows it. If it fails, drop the `.ts` endings in `api/` and keep the tests on a copy.
