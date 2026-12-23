# T4.6 TCE inventory counts vs prior analysis

Inventories written by `adapters/run.py` on 2026-12-23. Prior analysis =
`tce-csharp/AGENTS.md`, `pwa/AGENTS.md`, and `tce-react/docs/pwa-sync.md` scan notes
(not a separate frozen artifact).

## tce-csharp (`dotnet` + `ci` + `iac`)

| Metric | Adapter | Prior |
| --- | --- | --- |
| projects | **99** | AGENTS: ~78 net10 + ~2 net8 (approx.; all `.csproj`) |
| targetFrameworks | **net10.0: 97, net8.0: 2** | AGENTS: ~78 net10.0, **~2 net8.0** (net8 match) |
| controllers | **316** | file glob `*Controller*.cs` ≈ 316 |
| httpActions | **645** | `[Http*]` ≈ 648 |
| apiEndpointEnums | **263** | `TceApiEndpoints` Descriptions ≈ 263 |
| cdkResourceAdds | **373** | `resources.Add` ≈ 382 |
| packageVersions | **126** | `Directory.Packages.props` ≈ 126 |
| CDK stacks | **16** (9 nested) | `*Stack.cs` ≈ 16 |
| CI jobs / tiers | 33 jobs across 9 pipeline files; **1005** UnitTest/ContainerTest/IntegrationTest mentions | AGENTS: UnitTest / ContainerTest / IntegrationTest |

## pwa (`blazor` + `ci` + `iac`)

| Metric | Adapter | Prior |
| --- | --- | --- |
| pagesDir (`.razor` under Pages/) | **383** | AGENTS: ~309 (stale); pwa-sync scans: **376–383** |
| sharedDir | **455** | explore Shared `.razor` ≈ 455 |
| routableFiles / pageDirectives | **384** / **398** | pwa-sync: ~371–377 routable, ~385–391 templates |
| razorFiles | **840** | Pages+Shared+other |
| CDK stacks | **0** | no `*Stack : Stack` classes in tree (Feature-branch infra lives elsewhere) |

## tce-react (`react-ts` + `ci` + `iac`)

| Metric | Adapter | Prior |
| --- | --- | --- |
| destinations | **330** | `*Routes.ts` entries ≈ 339 |
| reactPages (`lazy(`) | **313** | ≈ 313 |
| pageComponents | **193** | `*Page.tsx` ≈ 192 |
| uiComponents | **177** | `src/components` non-test ≈ 178 |
| apiClientModules / apiCalls | **134** / **336** | client modules ≈ 136 |
| CDK stacks | **1** (`TceReactStack`) | `infra/*Stack.ts` = 1 |

## Verdict

Adapter counts **match** the live trees and recent scan docs. AGENTS.md page/project
ballparks that pre-date 2026-10 scans are lower than today's tree; TFM net8.0=2,
endpoint enum 263, Blazor Shared 455, and React Stack=1 are exact hits.
