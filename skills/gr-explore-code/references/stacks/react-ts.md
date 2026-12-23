# Stack: react-ts

Use with `inventories/<repo>.react-ts.json`.

## What the adapter counts

| Field | Meaning |
|---|---|
| `counts.destinations` | route registry entries (`*Routes.ts`) with a `path` |
| `counts.reactPages` | `lazy(` page registrations in `*Pages.ts` |
| `counts.uiComponents` / `widgets` / `pageComponents` | non-test files under `src/components`, `widgets`, `pages` |
| `counts.apiClientModules` / `apiCalls` | modules under `src/api/client` and `api.request(...)` calls |

## How to verify claims

- **Route / destination** → `destinations[]` (`path`, `target` react|blazor, optional `blazorPath`).
- **Converted vs Blazor-backed** → `target` field; a `blazor` target means React does not serve the page.
- **API call** → `apiCalls[]` path + method; cite `module` and `line`.
- **UI component exists** → `components[]` by `file` / `area`.

## Do not

- Count test files (adapter already skips `*.test.*`).
- Treat destination count as equal to converted-page count — filter `target: 'react'`.
- Invent generated-proto field presence; that is outside this adapter unless an inventory entry shows it.
