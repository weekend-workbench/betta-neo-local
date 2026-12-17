# Model, samples and evidence

- `schema.json`: **OBSERVED** 35-entry SDK schema, original names/property metadata, product ID and live transport flags. User/device identifiers and current values are excluded. The source was the logged-in app's post-reload SDK object, not a captured parsed cloud response.
- `observations.json`: **OBSERVED** selected Smart-time scalar readings and associated mode/state observations. These are historical values, not a live API and not a complete time series. Interpretations remain UNKNOWN.
- `samples/*.jsonl`: **synthetic** captures for tool examples and tests. Times, schedule windows and values are examples, not your configuration. Never use them to restore a live timer.
- `device.example.json`: placeholders only. Copy to the git-ignored `private/device.json` for your own unit, fill its details privately, and chmod 0600.
- `migration.json`: hashes and baseline of the copied component, with validation results. This is not a schema source or device capability claim.

Your own schema snapshots, filtered control/schedule watches, SDK screenshots and validation artifacts belong under the git-ignored `private/` directory. Even filtered records can contain personal settings or identifiers. Do not commit, paste, attach to issues, or package private evidence. The project can compile, test and explore the declared model without that directory; it is only needed for live work and access to your own original observations.

Schema shape:

```text
format_version, product_id, app_package, app_version,
confidence, source, source_kind, transports,
schema: [ { id, code, name, mode, type, property: { type, ... } }, ... ]
```

The top-level schema wrapper type and property type differ; use `property.type` to validate DP values. `mode` is the app's declared ro/rw permission, not proof of a supported or appropriate write. Numeric scaling is decimal; string length bounds do not establish firmware schedule capacity. The schema is not a list of supported generic vacuum features: DPs 2/3/5 are marked invalid and have no demonstrated skimmer behavior.

Capture formats and tool commands are in [EXPLORATION.md](../docs/EXPLORATION.md). Field evidence and interpretations are in [SCHEMA.md](../SCHEMA.md). The original reverse-engineering workspace is optional historical provenance, not needed to use these files.
