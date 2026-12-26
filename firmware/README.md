# Jupiter Garden ESPHome 802.11s Mesh Packages

Composable `ESPHome 2026.12+` (`esp-idf`) packages for `jup-garden-node-s3`.

## Consume from a site repository

Copy `partitions.csv` and `secrets.yaml.example` (as gitignored `secrets.yaml`) into your site firmware directory, then import `github://belikh/garden` packages directly:

```yaml
packages:
  garden:
    url: https://github.com/belikh/garden
    ref: main
    files:
      - firmware/packages/board_jup_garden_node_s3.yaml
      - firmware/packages/mesh_80211s.yaml
      - firmware/packages/valves_and_hydraulics.yaml
      - firmware/packages/soil_dual_tdt.yaml
      - firmware/packages/wled_and_locator.yaml
      - firmware/packages/mmwave_cap_radar.yaml
      - firmware/packages/expansion_gpio.yaml
```

## Validate local examples

```sh
cp secrets.yaml.example secrets.yaml
uvx esphome config pump-root-example.yaml
uvx esphome config pit-node-example.yaml
```
