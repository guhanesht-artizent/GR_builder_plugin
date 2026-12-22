# {{golden-repo-name}} ({{golden-repo-id}})

Governed repository of controlled artifacts. Start at `repo-manifest.yaml`.

| Folder | Contents |
| --- | --- |
| `global/` | Company-wide baseline (00 control plane … 10 reference archive) |
| `shared/` | Controlled vocabularies, schemas, templates |
| `products/<slug>/` | Product context: strategy, domain, architecture, data, integrations, operations, evidence |
| `projects/<slug>/` | Project artifacts 00-governance … 09-archive |

Everything generated is `status: draft` until approved by the roles in each file's `approver_roles`.
