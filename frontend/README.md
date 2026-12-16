# Family Finance Manager: frontend

Next.js (App Router), TypeScript, Tailwind CSS v4, shadcn/ui-style components,
TanStack Query, React Hook Form and Zod. See the root README for how to run
the whole stack.

* `/api/*` is forwarded to Django (see `next.config.ts`), so the browser talks
  to one address and the refresh cookie stays first-party.
* `src/lib/api.ts` keeps the access token in memory only and refreshes it
  through the HttpOnly cookie when it expires.
* UI components live in `src/components/ui`. More shadcn components can be
  added with `npx shadcn@latest add <name>` (config in `components.json`).

```bash
npm install
npm run dev        # http://localhost:3000 (expects the API on localhost:8000)
npm run lint
npm run typecheck
npm run build
```
