# usefulscripts

Small, standalone scripts for everyday fleet and admin jobs. Each script
has as few dependencies as possible and explains what it does as it
runs.

| Script | What it does | Needs |
|---|---|---|
| [mender/set_device_name_from_attribute.sh](mender/set_device_name_from_attribute.sh) | Sets each Mender device's name from an attribute of your choice, such as its serial number or MAC address. Prints every API call as a curl command you can copy. | bash, curl, jq |
| [mender/mender-term-extract.py](mender/mender-term-extract.py) | Turns a Mender remote terminal session, downloaded from the audit log as `terminalsession.html`, into plain text with a timestamp on each line. Handles colours, line editing and both export formats. | python3 (standard library only) |
| [mender/lmdb-dump.py](mender/lmdb-dump.py) | Prints the contents of a single-file LMDB database, such as Mender's `mender-store`. Reads stores written by 32-bit devices, which the standard `mdb_dump` rejects as `MDB_INVALID` on a 64-bit machine. | python3 (standard library only) |
| [mender/lmdb-dump.sh](mender/lmdb-dump.sh) | The same LMDB reader in bash, for machines without python3 -- e.g. run it on the device itself over ssh. | bash, od/xxd/hexdump, dd |
| [mender/mender-check.sh](mender/mender-check.sh) | Checks a device's Mender client install: data store location and symlinks, `mender-store`, `device_type`, configuration and tenant token, inventory scripts and items, mender-connect / mender-configure / mender-monitor, A/B partitions, bootloader environment, services, authentication and server reachability. Runs on the device or against a mounted image. | POSIX sh (busybox is fine) |
| [mender/mender-configure-artifact.sh](mender/mender-configure-artifact.sh) | Builds a signed Mender Configure Artifact, the same as the one the server generates when you apply a configuration from the UI. Needed for devices that only accept signed Artifacts, which reject the server's unsigned one. Can also build it unsigned. | sh, jq, mender-artifact |

See [mender/README.md](mender/README.md) for usage.

## Tests

The tests run the scripts against a fake `curl`, so they need no
network or credentials:

```bash
pip install -r requirements-dev.txt
pytest tests/
```

They also run on every push and pull request (see
[.github/workflows/test.yml](.github/workflows/test.yml)).

## Related

The same device-name tool, plus a Python SDK for the Mender API, is in
[tactmaster/pymenderai](https://github.com/tactmaster/pymenderai).

## License

[Apache License 2.0](LICENSE)
