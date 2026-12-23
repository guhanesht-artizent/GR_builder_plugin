# Stack: blazor

Use with `inventories/<repo>.blazor.json`.

## What the adapter counts

| Field | Meaning |
|---|---|
| `counts.pagesDir` | `.razor` files under `Pages/` |
| `counts.sharedDir` | `.razor` files under `Shared/` |
| `counts.routableFiles` / `pageDirectives` | files with `@page` and total `@page` directives |
| `counts.sharedRoutable` | Shared components that also declare `@page` |
| `counts.components` | non-routable `.razor` files |

## How to verify claims

- **Page / route exists** → `pages[].routes` (exact `@page "..."` strings).
- **Role gate** → `pages[].authorize` when `[Authorize(...)]` was present.
- **Component (non-page)** → `components[]` by path; absence of `@page` is expected for Shared widgets.
- Cite `file` + inventory `sha256`; line numbers are not always present for directives — cite the file.

## Do not

- Equate `Pages/` file count with routable count (some Pages lack `@page`).
- Invent service or model counts from Blazor inventories (those are out of this adapter).
