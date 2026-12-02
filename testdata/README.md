# Test data generator

Generates synthetic oBDS data and converts it with obds2fhir into FHIR
bundles, so explorers and other components can be developed and tested against
realistic FHIR data without real patients.

```sh
docker run --rm -v ./testdata:/out ghcr.io/samply/obds2fhir-testdata:main dktk --seed 1 --out /out
```

This writes the bundles to `bundles/` and the answers queries on them must give
to `expected.json`. Blaze must run with `ENFORCE_REFERENTIAL_INTEGRITY=false`,
as in the bridgehead, because the bundles reference each other. Reruns with the
same image and arguments are cached.

## Development

The image builds obds2fhir from this repository, so build it from the root:

```sh
docker build -f testdata/Dockerfile -t obds2fhir-testdata .
```
