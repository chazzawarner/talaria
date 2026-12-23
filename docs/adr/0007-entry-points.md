# 7. Entry points are the plugin system for now

**Accepted, 2026-12-23.**

Guidance registers under the `talaria.guidance` entry-point group and is constructed from the
scenario's `config` block. This is enough to swap algorithms without editing a vehicle or the lab,
and tests do so.

Manifests, typed ports and a graph compiler wait until a third kind of module (navigation or
allocation) is interchangeable too. Only locally installed, trusted packages are loaded.
