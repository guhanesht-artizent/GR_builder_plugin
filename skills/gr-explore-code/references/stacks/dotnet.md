# Stack: dotnet

Use with `inventories/<repo>.dotnet.json` (and `*.iac.json` / `*.ci.json` when present).

## What the adapter counts

| Field | Meaning |
|---|---|
| `counts.projects` | `*.csproj` files |
| `counts.targetFrameworks` | map of TFM → project count |
| `counts.controllers` / `httpActions` | controller classes and `[Http*]` actions |
| `counts.apiEndpointEnums` | `TceApiEndpoints`-style `[Description("path")]` members |
| `counts.cdkResourceAdds` | API Gateway `resources.Add(...)` entries |
| `counts.packageVersions` | central `Directory.Packages.props` versions |

## How to verify claims

- **Endpoint exists / method allowed** → match `endpoints.controllers[].routes` + `actions`, or
  `endpoints.enum[].description`, or `endpoints.cdkResources[].apiPath` + `methods`.
- **Project / TFM** → `projects[].targetFramework` and `counts.targetFrameworks`.
- **Package in use** → `packagesCentral` or per-project `packageReferences`.
- Prefer citing the inventory entry's `file` and `line` with the pinned commit SHA.

## Do not

- Infer runtime behaviour (auth DB rows, environment Parameter Store values).
- Treat a controller without a CDK `resources.Add` as gateway-reachable — note `partly` if only one layer is present.
